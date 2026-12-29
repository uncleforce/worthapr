from datetime import datetime, timedelta, timezone

NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)
REPO = "someone/project"


def ago(days):
    return (NOW - timedelta(days)).isoformat().replace("+00:00", "Z")


def pull(number=5, who="sara", state="OPEN", repo=REPO, title="a fix", body=""):
    return {"__typename": "PullRequest", "number": number, "title": title, "state": state,
            "body": body,
            "url": f"https://github.com/{repo}/pull/{number}", "createdAt": ago(1),
            "author": {"login": who}, "repository": {"nameWithOwner": repo}}


def post(body, who="sara", days=1, role="NONE", kind="User"):
    return {"body": body, "createdAt": ago(days), "authorAssociation": role,
            "author": {"login": who, "__typename": kind}}


def issue(body="it breaks", assignees=(), comments=(), closers=(), mentions=(),
          labels=()):
    return {
        "number": 1, "title": "bug", "state": "OPEN", "url": "https://github.com/x/y/issues/1",
        "body": body, "createdAt": ago(2), "author": {"login": "reporter"},
        "assignees": {"nodes": [{"login": a} for a in assignees]},
        "labels": {"nodes": [{"name": name} for name in labels]},
        "comments": {"totalCount": len(comments), "nodes": list(comments)},
        "closers": {"nodes": list(closers)},
        "timelineItems": {"nodes": [{"willCloseTarget": False, "source": m} for m in mentions]},
    }


def closed(merged, who="x", days=5, took=2, role="NONE", merged_by=None, closed_by="boss"):
    return {"merged": merged, "createdAt": ago(days + took), "closedAt": ago(days),
            "authorAssociation": role, "author": {"login": who, "__typename": "User"},
            "mergedBy": {"login": merged_by or "boss"} if merged else None,
            "closedBy": None if merged else closed_by}
