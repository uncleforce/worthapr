from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

OK, NOTE, UNKNOWN, ASK, STOP = "ok", "note", "unknown", "ask", "stop"

INSIDERS = {"OWNER", "MEMBER", "COLLABORATOR"}
CLAIM_DAYS = 30


@dataclass
class Finding:
    check: str
    level: str
    text: str
    quote: str = ""
    url: str = ""
    detail: str = ""
    data: dict = field(default_factory=dict)


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _login(node: dict | None) -> str:
    return ((node or {}).get("author") or {}).get("login") or "ghost"


def _same(a: str, b: str) -> bool:
    return a.casefold() == b.casefold()


def _ago(moment: datetime, now: datetime) -> str:
    days = (now - moment).days
    if days < 1:
        return "today"
    return "yesterday" if days == 1 else f"{days} days ago"


_I = r"\bI(?:'d| would|'ll| will| am|'m| want| can| could| have|'ve)\b"
_CLAIM = re.compile(
    r"\bassign (?:this |it |the )?(?:issue )?(?:to )?me\b"
    r"|\bassign (?:this|it|the issue) to me\b|\bbe assigned\b"
    rf"|{_I}[^.?!\n]{{0,60}}\b(?:work(?:ing)? on|tak(?:e|ing)|tackl(?:e|ing)|"
    r"pick(?:ing)? (?:this|it)|give (?:this|it|that)|handle|implement(?:ing)?|contribute|"
    r"open (?:a|the) (?:PR|pull request)|submit (?:a|the) (?:PR|pull request)|"
    r"(?:a |the )?fix (?:ready|with|for)|be happy to (?:fix|send|open))\b"
    r"|\bworking on (?:this|it|a fix)\b(?!\s*\?)"
    r"|^\s*(?:/assign|\.take|/take|@\w+ claim)\b",
    re.I | re.M,
)
_NOT_CLAIM = re.compile(
    r"\b(?:not|n't|no longer|anyone|anybody|someone|are you|is he|is she|still) "
    r"(?:\w+ ){0,2}work(?:ing)? on\b",
    re.I,
)


def is_claim(text: str) -> bool:
    text = text.replace("\u2019", "'")
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"^\s*>.*$", "", text, flags=re.M)
    return any(
        _CLAIM.search(part) and not _NOT_CLAIM.search(part)
        for part in re.split(r"(?<=[.!?])\s+|\n", text)
    )


def _linked(issue: dict, repo: str) -> tuple[list[dict], list[dict]]:
    closing = {pr["number"]: pr for pr in issue["closers"]["nodes"] if pr}
    mention = {}
    for event in issue["timelineItems"]["nodes"]:
        pr = (event or {}).get("source") or {}
        if pr.get("__typename") != "PullRequest":
            continue
        (closing if event["willCloseTarget"] else mention)[pr["number"]] = pr

    def here(prs: dict) -> list[dict]:
        return [p for p in prs.values() if _same(p["repository"]["nameWithOwner"], repo)]

    return here(closing), [p for p in here(mention) if p["number"] not in closing]


def taken(issue: dict, repo: str, me: str, now: datetime) -> list[Finding]:
    found: list[Finding] = []
    assignees = [a["login"] for a in issue["assignees"]["nodes"]]
    mine = any(_same(a, me) for a in assignees)
    others = [a for a in assignees if not _same(a, me)]
    if mine:
        found.append(Finding("taken", OK, "assigned to you"))
    elif others:
        found.append(Finding("taken", STOP, "assigned to " + ", ".join(others)))

    closing, mention = _linked(issue, repo)
    for pr in closing:
        who, label = _login(pr), f"#{pr['number']}"
        if pr["state"] == "OPEN" and _same(who, me):
            found.append(Finding("taken", OK, f"you already opened {label}", url=pr["url"]))
        elif pr["state"] == "OPEN":
            found.append(Finding("taken", STOP, f"{who} has an open PR for it, {label}",
                                 pr["title"], pr["url"]))
    done = [p for p in closing if p["state"] == "MERGED"]
    if len(done) == 1:
        found.append(Finding("taken", ASK, f"#{done[0]['number']} was merged for it, may be "
                             "fixed", done[0]["title"], done[0]["url"]))
    elif done:
        found.append(Finding("taken", NOTE, f"{len(done)} PRs were merged for it already, "
                             "check what's left", url=issue["url"]))
    seen = [p for p in mention if p["state"] == "MERGED"]
    if len(seen) == 1:
        found.append(Finding("taken", ASK, f"#{seen[0]['number']} was merged and mentions it, "
                             "check what's left", seen[0]["title"], seen[0]["url"]))
    elif seen:
        found.append(Finding("taken", NOTE, f"{len(seen)} merged PRs mention it",
                             url=issue["url"]))
    failed = [p for p in closing + mention if p["state"] == "CLOSED"]
    open_mentions = [p for p in mention
                     if p["state"] == "OPEN" and not _same(_login(p), me)]
    if len(open_mentions) == 1:
        pr = open_mentions[0]
        found.append(Finding("taken", ASK, f"open PR #{pr['number']} mentions it",
                             pr["title"], pr["url"]))
    elif open_mentions:
        found.append(Finding("taken", ASK, f"{len(open_mentions)} open PRs mention it",
                             url=issue["url"]))

    posts = [dict(issue, authorAssociation="NONE")] + issue["comments"]["nodes"]
    claims: dict[str, datetime] = {}
    for post in posts:
        who, when = _login(post), _time(post["createdAt"])
        author = post.get("author") or {}
        if author.get("__typename") == "Bot" or _same(who, me) or who in others:
            continue
        if post["authorAssociation"] in INSIDERS or now - when > timedelta(CLAIM_DAYS):
            continue
        if not mine and is_claim(post["body"] or ""):
            claims[who] = when
    for who, when in claims.items():
        if not any(_same(who, _login(pr)) for pr in closing if pr["state"] == "OPEN"):
            found.append(Finding("taken", ASK, f"{who} asked for it {_ago(when, now)}",
                                 url=issue["url"]))
    if all(f.level == NOTE for f in found):
        found.insert(0, Finding("taken", OK, "nobody is on it"))
    if failed:
        numbers = ", ".join(f"#{p['number']}" for p in failed[-3:])
        found.append(Finding("taken", NOTE, f"earlier tries were closed: {numbers}"))
    if issue["comments"]["totalCount"] > len(issue["comments"]["nodes"]):
        found.append(Finding("taken", NOTE, "long thread, only the last 100 comments read"))
    return found
