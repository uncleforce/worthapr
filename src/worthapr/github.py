from __future__ import annotations

import json
import os
import re
import ssl
import subprocess
import urllib.error
import urllib.request

API = "https://api.github.com/graphql"
BUNDLES = (
    "/etc/ssl/cert.pem",
    "/etc/ssl/certs/ca-certificates.crt",
    "/etc/pki/tls/certs/ca-bundle.crt",
)


class WorthError(Exception):
    pass


def find_token() -> str:
    for name in ("GITHUB_TOKEN", "GH_TOKEN"):
        if token := os.environ.get(name, "").strip():
            return token
    try:
        found = subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.TimeoutExpired):
        found = None
    if found and found.returncode == 0 and found.stdout.strip():
        return found.stdout.strip()
    raise WorthError("no GitHub token, run `gh auth login` or set GITHUB_TOKEN")


def parse_target(text: str) -> tuple[str, str, int | None]:
    text = text.strip()
    name = r"([A-Za-z0-9][A-Za-z0-9-]*)/([A-Za-z0-9._-]+?)"
    patterns = (
        rf"(?:https?://)?(?:www\.)?github\.com/{name}(?:\.git)?"
        r"(?:/issues/(\d+))?/?(?:[?#].*)?",
        rf"{name}(?:#(\d+))?",
    )
    for pattern in patterns:
        if match := re.fullmatch(pattern, text):
            owner, repo, number = match.groups()
            return owner, repo, int(number) if number else None
    raise WorthError(f"can't read {text!r}, try owner/repo#123 or an issue link")


def _context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    chosen = os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR")
    if not chosen and not context.cert_store_stats()["x509_ca"]:
        if bundle := next((path for path in BUNDLES if os.path.isfile(path)), None):
            context.load_verify_locations(bundle)
    return context


class Client:
    def __init__(self, token: str):
        self._token = token
        self._context = _context()

    def query(self, query: str, **variables) -> dict:
        request = urllib.request.Request(
            API,
            data=json.dumps({"query": query, "variables": variables}).encode(),
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
                "User-Agent": "worthapr",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30, context=self._context) as response:
                body = json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise WorthError("GitHub rejected the token") from None
            if error.code in (403, 429):
                raise WorthError("GitHub rate limit reached, try again later") from None
            raise WorthError(f"GitHub answered with HTTP {error.code}") from None
        except (OSError, ValueError) as error:
            if isinstance(getattr(error, "reason", error), ssl.SSLCertVerificationError):
                raise WorthError("can't verify GitHub's certificate, "
                                 "try another Python or set SSL_CERT_FILE") from None
            raise WorthError("can't reach GitHub, check your connection") from None

        errors = body.get("errors") or []
        if errors:
            if any(error.get("type") == "NOT_FOUND" for error in errors):
                raise WorthError("not found on GitHub (or it's private)")
            raise WorthError(str(errors[0].get("message", "GitHub query failed"))[:120])
        return body["data"]


_PR = """number title state url createdAt author { login }
         repository { nameWithOwner }"""

REPO = """
query($owner: String!, $name: String!) {
  viewer { login }
  repository(owner: $owner, name: $name) {
    nameWithOwner isArchived hasIssuesEnabled
    pullRequests(states: OPEN) { totalCount }
    contributingGuidelines { url body }
    policy: object(expression: "HEAD:AI_POLICY.md") { ... on Blob { text } }
    githubPolicy: object(expression: "HEAD:.github/AI_POLICY.md") { ... on Blob { text } }
  }
}"""

TEMPLATES = """
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    pullRequestTemplates { filename body }
  }
}"""

ISSUE = (
    """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    issueOrPullRequest(number: $number) {
      __typename
      ... on Issue {
        number title state url body createdAt locked
        author { login }
        assignees(first: 20) { nodes { login } }
        comments(last: 100) {
          totalCount
          nodes { body createdAt authorAssociation author { login __typename } }
        }
        closers: closedByPullRequestsReferences(first: 20, includeClosedPrs: true) {
          nodes { %(pr)s }
        }
        timelineItems(last: 100, itemTypes: [CROSS_REFERENCED_EVENT]) {
          nodes {
            ... on CrossReferencedEvent {
              willCloseTarget
              source { __typename ... on PullRequest { %(pr)s } }
            }
          }
        }
      }
    }
  }
}"""
    % {"pr": _PR}
)

CLOSED_PRS = """
query($owner: String!, $name: String!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(first: 100, after: $after, states: [MERGED, CLOSED],
                 orderBy: {field: UPDATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        id merged createdAt closedAt updatedAt authorAssociation
        author { login __typename }
        mergedBy { login }
      }
    }
  }
}"""

CLOSED_BY = """
query($ids: [ID!]!) {
  nodes(ids: $ids) {
    ... on PullRequest {
      id
      timelineItems(last: 1, itemTypes: [CLOSED_EVENT]) {
        nodes { ... on ClosedEvent { actor { login } } }
      }
    }
  }
}"""
