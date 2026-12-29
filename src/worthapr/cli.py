from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import textwrap
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from worthapr import __version__, checks, github
from worthapr.checks import ASK, NOTE, OK, STOP, UNKNOWN, Finding
from worthapr.github import WorthError

EXIT = {"go": 0, "ask first": 1, "risky": 1, "not sure": 1, "skip": 2}
MARK = {OK: ("✓", "32"), NOTE: ("•", "2"), UNKNOWN: ("?", "33"),
        ASK: ("!", "33"), STOP: ("✗", "31")}
WORD = {"go": "32", "ask first": "33", "risky": "33", "not sure": "33", "skip": "31"}
PLAIN = str.maketrans({"✓": "+", "✗": "x", "•": "-", "…": "...", "●": "*", "○": "o",
                       "│": "|", "├": "|", "─": "-", "╮": "\\", "╯": "/", "━": "#", "╌": "."})
BAR = 24
PAGES = 3


def _closed_prs(client: github.Client, owner: str, name: str, now: datetime) -> list[dict]:
    prs: list[dict] = []
    after = None
    for _ in range(PAGES):
        data = client.query(github.CLOSED_PRS, owner=owner, name=name, after=after)
        page = data["repository"]["pullRequests"]
        prs += page["nodes"]
        old = page["nodes"] and now - datetime.fromisoformat(
            page["nodes"][-1]["updatedAt"].replace("Z", "+00:00")
        ) > timedelta(checks.WINDOW_DAYS)
        if old or not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]

    ids = [p["id"] for p in checks.outsiders(prs, now) if not p["merged"]]
    batches = [ids[i:i + 40] for i in range(0, len(ids), 40)]
    closers = {}
    with ThreadPoolExecutor(4) as pool:
        for data in pool.map(lambda b: client.query(github.CLOSED_BY, ids=b), batches):
            for node in filter(None, data["nodes"]):
                events = node["timelineItems"]["nodes"]
                actor = (events[-1] or {}).get("actor") if events else None
                closers[node["id"]] = (actor or {}).get("login")
    for pr in prs:
        pr["closedBy"] = closers.get(pr["id"])
    return prs


def inspect(client: github.Client, owner: str, name: str, number: int | None,
            now: datetime) -> dict:
    where = {"owner": owner, "name": name}
    with ThreadPoolExecutor(4) as pool:
        repo_job = pool.submit(client.query, github.REPO, **where)
        templates_job = pool.submit(client.query, github.TEMPLATES, **where)
        prs_job = pool.submit(_closed_prs, client, owner, name, now)
        issue_job = number and pool.submit(client.query, github.ISSUE, number=number, **where)

    data = repo_job.result()
    me, repo = data["viewer"]["login"], data["repository"]
    issue = issue_job.result()["repository"]["issueOrPullRequest"] if issue_job else None
    if issue and issue["__typename"] != "Issue":
        raise WorthError(f"#{number} is a pull request, give me the issue")

    guide = repo["contributingGuidelines"]
    base = f"https://github.com/{repo['nameWithOwner']}"
    docs = [(guide["url"], guide["body"])] if guide and guide["body"] else []
    for key, path in (("policy", "AI_POLICY.md"), ("githubPolicy", ".github/AI_POLICY.md")):
        if repo[key] and repo[key].get("text"):
            docs.append((f"{base}/blob/HEAD/{path}", repo[key]["text"]))
    try:
        templates = templates_job.result()["repository"]["pullRequestTemplates"] or []
        complete = True
    except WorthError:
        templates, complete = [], False
    docs += [(base, t["body"]) for t in templates if t["body"]]

    findings: list[Finding] = []
    if repo["isArchived"]:
        findings.append(Finding("repo", STOP, "the project is archived"))
    if closed := checks.no_outsiders(docs):
        findings.append(closed)
    mine, labels = False, []
    if issue:
        labels = [label["name"] for label in issue["labels"]["nodes"]]
        mine = any(a["login"].casefold() == me.casefold()
                   for a in issue["assignees"]["nodes"])
        if issue["state"] == "CLOSED":
            findings.append(Finding("issue", STOP, "the issue is closed"))
        if issue["locked"]:
            findings.append(Finding("issue", ASK, "the issue is locked"))
        findings += checks.marked(labels, mine)
        findings += checks.taken(issue, repo["nameWithOwner"], me, now)
    if not closed:
        findings.append(checks.assignment(docs, complete, mine, bool(issue), labels))
    try:
        findings.append(checks.merge_rate(
            prs_job.result(), repo["pullRequests"]["totalCount"], now))
    except WorthError as error:
        findings.append(Finding("merges", UNKNOWN, f"couldn't read their PRs, {error}"))
    findings.append(checks.ai_policy(docs, complete))

    word, why = checks.verdict(findings)
    target = repo["nameWithOwner"] + (f"#{number}" if number else "")
    return {"target": target, "title": issue["title"] if issue else "",
            "verdict": word, "why": why, "findings": findings}


def clean(text: str) -> str:
    return "".join(
        c for c in " ".join(text.split())
        if unicodedata.category(c) not in ("Cc", "Cf", "Cs")
    )


def _next(result: dict) -> str:
    word, why = result["verdict"], result["why"]
    if word == "skip":
        return "find another one"
    if word == "ask first":
        asks = {f.check for f in result["findings"] if f.level == ASK}
        if "issue" in asks:
            return why
        if "#" not in result["target"]:
            return "open an issue and wait for their OK"
        return ("ask on the issue and wait for their OK" if "rules" in asks
                else "ask on the issue if you can take it")
    return why


def render(result: dict, color: bool, width: int) -> str:
    def paint(text: str, code: str) -> str:
        return f"\033[{code}m{text}\033[0m" if color else text

    def short(text: str, room: int) -> str:
        return textwrap.shorten(clean(text), max(room, 20), placeholder="…")

    word = result["verdict"]
    main = paint("│", "2")
    rail = f"  {main} {paint('│', WORD[word])}"

    lines = ["", f"  {paint('●', '2')} {paint(result['target'], '1')}"]
    if result["title"]:
        lines.append(f"  {main} {paint(short(result['title'], width - 4), '2')}")
    lines += [f"  {main}", f"  {paint('├', '2')}{paint('─╮', WORD[word])}"]
    blocks = []
    for f in result["findings"]:
        mark, code = MARK[f.level]
        text = textwrap.wrap(clean(f.text), max(width - 7, 20)) or [""]
        block = [f"  {main} {paint(mark, code)}  {text[0]}"]
        block += [f"{rail}  {more}" for more in text[1:]]
        if "rate" in f.data:
            full = round(f.data["rate"] * BAR)
            block.append(f"{rail}  {paint('━' * full, code)}{paint('╌' * (BAR - full), '2')}")
        block += [f"{rail}  {paint(more, '2')}"
                  for more in textwrap.wrap(clean(f.detail), max(width - 7, 20))]
        if f.quote:
            quote = textwrap.wrap(f'"{clean(f.quote)}"', max(width - 7, 20),
                                  max_lines=2, placeholder='…"')
            block += [f"{rail}  {paint(more, '2')}" for more in quote]
        if f.url and f.level != OK:
            block.append(f"{rail}  {paint(clean(f.url), '2')}")
        if blocks and len(blocks[-1]) + len(block) > 2:
            lines.append(rail)
        lines += block
        blocks.append(block)
    lines.append(rail)

    answer = f"{paint(word.upper(), '1;' + WORD[word])}  {clean(_next(result))}"
    if word == "go":
        lines += [f"  {paint('├', '2')}{paint('─╯', WORD[word])}",
                  f"  {paint('●', WORD[word])} {answer}"]
    else:
        end = "✗" if word == "skip" else "○"
        lines.append(f"  {main} {paint(end, WORD[word])}  {answer}")
    return "\n".join([*lines, ""])


def _show(text: str) -> None:
    encoding = sys.stdout.encoding or "utf-8"
    try:
        text.encode(encoding)
    except UnicodeEncodeError:
        text = text.translate(PLAIN).encode(encoding, "replace").decode(encoding)
    print(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="worthapr",
        description="Check if a GitHub issue is worth your time before you write any code.",
        epilog="exit codes: 0 go, 1 look first, 2 skip, 3 something went wrong",
    )
    parser.add_argument("target", help="issue link, owner/repo#123, or owner/repo")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument("--version", action="version", version=f"worthapr {__version__}")
    args = parser.parse_args(argv)
    try:
        owner, name, number = github.parse_target(args.target)
        client = github.Client(github.find_token())
        waiting = sys.stderr.isatty() and not args.json
        if waiting:
            print(f"reading {owner}/{name}...", end="", file=sys.stderr, flush=True)
        try:
            result = inspect(client, owner, name, number, datetime.now(timezone.utc))
        finally:
            if waiting:
                print("\r" + " " * (len(owner + name) + 12) + "\r", end="",
                      file=sys.stderr, flush=True)
    except WorthError as error:
        print(f"worthapr: {error}", file=sys.stderr)
        return 3
    if args.json:
        out = dict(result, findings=[vars(f) for f in result["findings"]])
        print(json.dumps(out, indent=2))
    else:
        color = sys.stdout.isatty() and "NO_COLOR" not in os.environ
        if color and os.name == "nt":
            os.system("")
        _show(render(result, color, min(shutil.get_terminal_size((88, 24)).columns, 100)))
    return EXIT[result["verdict"]]
