from datetime import datetime, timedelta, timezone

NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)
REPO = "someone/project"


def ago(days):
    return (NOW - timedelta(days)).isoformat().replace("+00:00", "Z")


def pull(number=5, who="sara", state="OPEN", repo=REPO):
    return {"__typename": "PullRequest", "number": number, "title": "a fix", "state": state,
            "url": f"https://github.com/{repo}/pull/{number}", "createdAt": ago(1),
            "author": {"login": who}, "repository": {"nameWithOwner": repo}}


def post(body, who="sara", days=1, role="NONE", kind="User"):
    return {"body": body, "createdAt": ago(days), "authorAssociation": role,
            "author": {"login": who, "__typename": kind}}


def issue(body="it breaks", assignees=(), comments=(), closers=(), mentions=()):
    return {
        "number": 1, "title": "bug", "state": "OPEN", "url": "https://github.com/x/y/issues/1",
        "body": body, "createdAt": ago(2), "author": {"login": "reporter"},
        "assignees": {"nodes": [{"login": a} for a in assignees]},
        "comments": {"totalCount": len(comments), "nodes": list(comments)},
        "closers": {"nodes": list(closers)},
        "timelineItems": {"nodes": [{"willCloseTarget": False, "source": m} for m in mentions]},
    }
