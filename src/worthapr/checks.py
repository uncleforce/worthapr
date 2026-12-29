from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta

OK, NOTE, UNKNOWN, ASK, STOP = "ok", "note", "unknown", "ask", "stop"

INSIDERS = {"OWNER", "MEMBER", "COLLABORATOR"}
CLAIM_DAYS = 30
WINDOW_DAYS = 180
MIN_SAMPLE = 10
LOW_RATE = 0.30
FAIR_RATE = 0.50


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


def sentences(markdown: str) -> list[str]:
    text = re.sub(r"```.*?```|~~~.*?~~~", "\n\n", markdown, flags=re.S)
    text = re.sub(r"<!--|-->", "\n\n", text)
    text = re.sub(r"!?\[([^\]]*)\](?:\([^)]*\)|\[[^\]]*\])", r"\1", text)
    blocks: list[str] = []
    fresh = True
    for raw in text.splitlines():
        line = re.sub(r"^[\s>]+", "", raw).rstrip()
        starts = re.match(r"(#{1,6}\s|[-*+]\s|\d+[.)]\s|\|)", line)
        if not line or re.fullmatch(r"[=\-~^*_]{3,}", line):
            fresh = True
            continue
        if starts:
            line = re.sub(r"^(#{1,6}|[-*+]|\d+[.)])\s+(\[[ xX]\]\s*)?", "", line)
        if fresh or starts:
            blocks.append(line)
        else:
            blocks[-1] += " " + line
        fresh = bool(starts and raw.lstrip().startswith("#"))
    found = []
    for block in blocks:
        block = re.sub(r"[*`]+|(?<!\w)_+|_+(?!\w)", "", block)
        block = re.sub(r"\s+", " ", block).strip()
        block = re.sub(r"^[^\w\"'(@.]+", "", block)
        found += [s for s in re.split(r"(?<=[.!?:])\s+(?=[\"'(A-Z0-9])", block) if s]
    return found


_NO_OUTSIDERS = re.compile(
    r"\b(?:not|no longer|don't|doesn't|do not|does not|cannot|can't)\b[^.]{0,30}"
    r"\b(?:accept|accepting|take|taking)\b[^.]{0,25}"
    r"\b(?:contributions|pull requests|PRs)\b(?![^.]*\b(?:unless|without|that|which|"
    r"if|until|with|for|generated)\b)"
    r"|\bpull requests are (?:turned off|disabled|closed)\b"
    r"|\b(?:accept|accepting)\b[^.]{0,20}\bfrom non-maintainers\b",
    re.I,
)
_ASSIGNED = re.compile(
    r"\bissues?\b.*\bassigned to (?:you|yourself|the (?:PR |pull request )?author|"
    r"the author)\b"
    r"|\b(?:ask|wait|request|comment)\b.*\b(?:to be assigned|to assign (?:you|it to you))"
    r"|\b(?:must|need to|should|have to) (?:first )?be assigned (?:to )?(?:the |an |this )?issue"
    r"|\bI(?:'ve| have) been assigned\b.*\b(?:issue|work)\b"
    r"|\bassign (?:it|the issue|an issue|issues) to you\b"
    r"|\buntil (?:you've been|you have been|you are|you're|it is|it's) assigned\b"
    r"|\bclaim (?:an|the|a) .{0,20}issue\b.{0,60}\bcomment"
    r"|\b(?:aren't|not) vouched\b.*\bpull requests\b",
    re.I,
)
_WORK = (r"(?:start\w*|work\w*|writ\w+|cod(?:e|ing)|implement\w*|submit\w*|mak(?:e|ing)|"
         r"contribut\w*|invest\w*|spend\w*|(?:open|creat|send|fil)\w* (?:a |an |your )?"
         r"(?:pr|pull request)s?)\b")
_DISCUSS = re.compile(
    r"\bfirst discuss\b"
    r"|\bdiscuss\b.{0,80}\b(?:first\b|before (?:you |we )?" + _WORK + ")"
    r"|\b(?:open|create|file) an issue\b.{0,60}\bbefore (?:you )?" + _WORK +
    r"|\b(?:open|create|file) an issue first\b"
    r"|\bbefore (?:you )?" + _WORK + r".{0,80}\b(?:open|create|file) an issue\b",
    re.I,
)
_NOT_NEEDED = re.compile(
    r"\b(?:no need|not need|don't need|not necessary|not required|needn't|"
    r"do not assign|don't assign|without being assigned)\b",
    re.I,
)
_ISSUE_OK = r"(?:accept|approv|green-?lit|greenlight|confirm|triage)\w*"
_ACCEPTED = re.compile(
    rf"\b(?:no|without|link\w*|need\w*|require\w*|must|only)\b.{{0,60}}\b{_ISSUE_OK} issues?\b"
    r"|\bonly\b.{0,60}\bissues? (?:that (?:is|are) |already )?(?:label+ed|marked|tagged)\b"
    rf"|\bmust\b.{{0,60}}\bissues?\b.{{0,40}}\b{_ISSUE_OK}\b"
    rf"|\bwait (?:for|until)\b.{{0,40}}\b(?:maintainers?|us|team|we)\b.{{0,30}}\b{_ISSUE_OK}\b"
    rf"(?=.*\b(?:before|issue|proposal)\b)"
    rf"|\bissues?\b.{{0,40}}\b{_ISSUE_OK}\b.{{0,40}}\bbefore (?:you )?{_WORK}",
    re.I,
)
_LATER = re.compile(r"\b(?:merg(?:e|ed|ing)|checks|workflows?|CI)\b", re.I)
_BIG = re.compile(
    r"\b(?:features?|large|larger|big|bigger|major|significant|substantial|architectur\w+|"
    r"breaking|non-trivial|refactor\w*|enhancements?)\b",
    re.I,
)
_AI = re.compile(
    r"(?<![\w@/.-])(?:AI|A\.I\.|(?i:ai[- ](?:generated|assisted|written|tools?|agents?)|"
    r"LLMs?|artificial intelligence|language models?|copilot|chatgpt))(?!\w|/(?!AI|LLM))"
)
_AI_TOPIC = re.compile(
    r"\b(?:contribut\w*|pull[- ]requests?|PRs?|commits?|patch(?:es)?|generated|assisted|"
    r"written|write|writing|wrote|use|used|usage|using|tools?|disclos\w*|polic(?:y|ies)|"
    r"guidelines?|review\w*|submi\w+|assistance|authors?|co-authors?)\b",
    re.I,
)
_AI_BAN = re.compile(
    r"(?<!not )(?<!not be )\b(?:disallows?|forbid(?:s|den)?|prohibit(?:s|ed)?|bans?|banned)\b"
    r"|\b(?:not|don't|won't|cannot|can't) (?:be )?(?:accept|allow|permit|merge)"
    r"|\bnot (?:be )?(?:accepted|allowed|permitted|welcome)\b"
    r"|\b(?:must|may|should|can) ?not (?:include|contain)\b"
    r"|\bno AI please\b|\bno (?:AI|LLM)[- ](?:generated|written|assisted)\b",
    re.I,
)
_AI_PARTLY = re.compile(
    r"\b(?:unless|without|if|until|low[- ]\w+|un\w+ed|fully|purely|entirely|solely|mostly|"
    r"autonomous\w*|own words|(?:that|which) (?:you|ha(?:s|ve)|(?:is|are|do|does) not|\w+n't))\b",
    re.I,
)
_BY_HUMANS = re.compile(
    r"\b(?:must|only|ask|asking|require\w*|expect|needs?|has to|have to)\b.{0,60}"
    r"\b(?:written\b.{0,25}\bby (?:a |an )?humans?|(?<!as )(?<!than )(?<!like )human[- ]written)\b",
    re.I,
)
_AI_TELL = re.compile(r"\bdisclos\w*|\bdid not use AI\b|\bused AI\b", re.I)


def no_outsiders(docs: list[tuple[str, str]]) -> Finding | None:
    for url, body in docs:
        for sentence in sentences(body):
            if _NO_OUTSIDERS.search(sentence) and not _AI.search(sentence):
                return Finding(
                    "outsiders", STOP, "they don't take outside pull requests",
                    sentence, url,
                )
    return None


_PREFIX = re.compile(r"^(?:\W+|(?:status|state|resolution|stage)\b\W*)+", re.I)
_DONE_LABEL = re.compile(
    r"(?:done|fixed|resolved|completed|shipped|fix(?:ed)?[- ](?:pending|committed|merged|ready)|"
    r"pending[- ]release|awaiting[- ]release)\b",
    re.I,
)
_NO_LABEL = re.compile(
    r"(?:won'?t[- ]?(?:fix|do)|invalid|duplicate|declined|rejected|not[- ]planned|not a bug|"
    r"(?:maintainers?|team|staff|core team|internal)[- ]only)\W*$",
    re.I,
)
_BUSY_LABEL = re.compile(
    r"(?:(?:work )?in[- ]?(?:progress|development|review)|wip|claimed|taken|"
    r"(?:has|open)[- ](?:a )?(?:pr|pull request)|pr[- ](?:open|submitted|pending))\W*$",
    re.I,
)
_WAIT_LABEL = re.compile(
    r"(?:blocked|on[- ]hold|needs?[- ](?:more[- ])?(?:decision|design|discussion|info\w*|"
    r"repro\w*|approval|spec|rfc)|(?:waiting|awaiting)[- ].*)\W*$",
    re.I,
)
_WELCOME_LABEL = re.compile(
    r"\b(?:help[- ]wanted|good[- ]first|accepted|approved|(?:prs?|contributions?)[- ]welcome|"
    r"up[- ]for[- ]grabs|contributor[- ]friendly|ready for (?:dev|work|pr|impl|contrib)\w*)\b",
    re.I,
)


def marked(labels: list[str], mine: bool) -> list[Finding]:
    found = []
    for label in labels:
        name = _PREFIX.sub("", label)
        if _DONE_LABEL.match(name) or _NO_LABEL.match(name):
            found.append(Finding("issue", STOP, f'they marked it "{label}"'))
        elif not mine and (_BUSY_LABEL.match(name) or _WAIT_LABEL.match(name)):
            found.append(Finding("issue", ASK, f'they marked it "{label}"'))
    return found


def _accepted_only(docs: list[tuple[str, str]], mine: bool, has_issue: bool,
                   labels: list[str]) -> Finding | None:
    big = None
    for url, body in docs:
        for sentence in sentences(body):
            if (not _ACCEPTED.search(sentence) or _NOT_NEEDED.search(sentence)
                    or _LATER.search(sentence)):
                continue
            if has_issue and _BIG.search(sentence):
                big = big or Finding("rules", NOTE, "big changes need their OK first",
                                     sentence, url)
                continue
            if mine or any(_WELCOME_LABEL.search(label) for label in labels):
                return Finding("rules", OK, "they want an accepted issue, and this one is",
                               sentence, url)
            return Finding("rules", ASK, "they only take PRs for issues they accepted",
                           sentence, url)
    return big


def assignment(docs: list[tuple[str, str]], complete: bool, mine: bool,
               has_issue: bool = True, labels: list[str] | None = None) -> Finding:
    for url, body in docs:
        for sentence in sentences(body):
            if _ASSIGNED.search(sentence) and not _NOT_NEEDED.search(sentence):
                if mine:
                    return Finding("rules", OK, "assignment needed, and it's yours",
                                   sentence, url)
                return Finding("rules", ASK, "you need an OK from them before a PR",
                               sentence, url)
    accepted = _accepted_only(docs, mine, has_issue, labels or [])
    if accepted and accepted.level == ASK:
        return accepted
    if not complete:
        return Finding("rules", UNKNOWN, "couldn't read all their contributing rules")
    if accepted:
        return accepted
    for url, body in docs:
        for sentence in sentences(body):
            if _DISCUSS.search(sentence) and not _NOT_NEEDED.search(sentence):
                return Finding("rules", NOTE if has_issue else ASK,
                               "they want to talk about changes first", sentence, url)
    if not docs:
        return Finding("rules", NOTE, "no contributing guide found")
    return Finding("rules", OK, "no assignment rule found")


def ai_policy(docs: list[tuple[str, str]], complete: bool) -> Finding:
    never = ban = tell = seen = None
    for url, body in docs:
        for sentence in sentences(body):
            if not never and _BY_HUMANS.search(sentence):
                never = (sentence, url)
            if not _AI.search(sentence) or not (_AI_TOPIC.search(sentence)
                                                   or _AI_BAN.search(sentence)):
                continue
            if not seen or len(seen[0].split()) < 6 <= len(sentence.split()):
                seen = (sentence, url)
            if _AI_BAN.search(sentence):
                if not _AI_PARTLY.search(sentence):
                    never = never or (sentence, url)
                ban = ban or (sentence, url)
            if not tell and _AI_TELL.search(sentence):
                tell = (sentence, url)
    if never:
        return Finding("ai", NOTE, "they don't take AI-written work", *never,
                       data={"policy": "banned"})
    if ban and tell:
        return Finding("ai", NOTE, "they limit AI use and ask you to disclose it", *ban,
                       data={"policy": "limited"})
    if ban:
        return Finding("ai", NOTE, "they limit AI use, read the rule", *ban,
                       data={"policy": "limited"})
    if tell:
        return Finding("ai", NOTE, "they ask you to say if you used AI", *tell,
                       data={"policy": "disclose"})
    if seen:
        return Finding("ai", NOTE, "they mention AI, read the rule", *seen,
                       data={"policy": "mentioned"})
    if not complete:
        return Finding("ai", UNKNOWN, "couldn't read all their AI rules")
    return Finding("ai", OK, "no AI rule found", data={"policy": "none found"})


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


_TEAM_FIX = re.compile(
    r"\b(?:we|I)(?:'re| are|'m| am)\b.{0,40}\b(?:working on\b|on it\b)"
    r"|\b(?:we|I)(?:'ll| will)\b.{0,20}\b(?:fix|implement|handle|take care of)\b"
    r"|\bhave a fix\b|\bfix (?:is )?(?:pending|ready|on the way|in progress)\b"
    r"|\b(?:it's|it is|this is|already) planned\b"
    r"|\b(?:I|we)(?:'ve| have)? (?:just |already )?(?:released|shipped|pushed|merged) .{0,20}"
    r"\bfix\b"
    r"|\b(?:out|available) now in\b|\b(?:is|was|been) fixed (?:in|on|by)\b",
    re.I,
)
_NOT_TEAM_FIX = re.compile(r"\b(?:not|nobody|no one|if|unless|once|when)\b|n't\b"
                           r"|\b(?:working on|fix|planned)\b.*\?", re.I)


def _team_fix(text: str) -> str:
    text = re.sub(r"```.*?```", "", text.replace("\u2019", "'"), flags=re.S)
    text = re.sub(r"^\s*>.*$", "", text, flags=re.M)
    for part in re.split(r"(?<=[.!?])\s+|\n", text):
        if _TEAM_FIX.search(part) and not _NOT_TEAM_FIX.search(part):
            return part.strip()
    return ""


def _resolves(pr: dict, number: int) -> bool:
    here = rf"(?:(?<![\w/])#|/issues/){number}\b"
    if re.search(here, pr["title"]):
        return True
    return any(
        re.search(rf"\b(?:fix|clos|resolv|address)\w*\b[^#]{{0,80}}{here}", line, re.I)
        and not re.search(r"\b(?:part(?:s|ly|ially)? of|partially|partly|not)\b|n't\b", line, re.I)
        for line in (pr.get("body") or "").splitlines()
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
    many = len(seen) > 1 or len(re.findall(r"^\s*[-*+] \[[ xX]\]", issue["body"] or "", re.M)) > 2
    for pr in [] if many else [p for p in open_mentions if _resolves(p, issue["number"])]:
        found.append(Finding("taken", STOP, f"{_login(pr)} has an open PR for it, "
                             f"#{pr['number']}", pr["title"], pr["url"]))
        open_mentions.remove(pr)
    if len(open_mentions) == 1:
        pr = open_mentions[0]
        found.append(Finding("taken", ASK, f"open PR #{pr['number']} mentions it",
                             pr["title"], pr["url"]))
    elif open_mentions:
        found.append(Finding("taken", ASK, f"{len(open_mentions)} open PRs mention it",
                             url=issue["url"]))

    for post in reversed(issue["comments"]["nodes"]):
        recent = now - _time(post["createdAt"]) <= timedelta(CLAIM_DAYS)
        if mine or not recent or post["authorAssociation"] not in INSIDERS:
            continue
        if not _same(_login(post), me) and (quote := _team_fix(post["body"] or "")):
            found.append(Finding("taken", ASK, f"{_login(post)} from the team may have it covered",
                                 quote, issue["url"]))
            break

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


def outsiders(prs: list[dict], now: datetime) -> list[dict]:
    team = {p["mergedBy"]["login"].casefold() for p in prs if p["mergedBy"]}
    return [
        p for p in prs
        if (p["author"] or {}).get("__typename") == "User"
        and p["authorAssociation"] not in INSIDERS
        and p["author"]["login"].casefold() not in team
        and now - _time(p["closedAt"]) <= timedelta(WINDOW_DAYS)
    ]


def _withdrawn(pr: dict) -> bool:
    return not pr["merged"] and _same(pr.get("closedBy") or "", _login(pr))


def merge_rate(prs: list[dict], open_count: int, now: datetime) -> Finding:
    people = outsiders(prs, now)
    decided = [p for p in people if not _withdrawn(p)]
    merged = [p for p in decided if p["merged"]]
    data = {"merged": len(merged), "decided": len(decided),
            "withdrawn": len(people) - len(decided), "open": open_count}
    if len(decided) < MIN_SAMPLE:
        return Finding("merges", NOTE if merged else UNKNOWN,
                       f"too few outside PRs to judge ({len(merged)} of {len(decided)} merged"
                       f" in {WINDOW_DAYS // 30} months)", data=data)
    rate = len(merged) / len(decided)
    data["rate"] = round(rate, 2)
    detail = f"{len(merged)} of {len(decided)}"
    if merged:
        days = statistics.median(
            (_time(p["closedAt"]) - _time(p["createdAt"])).total_seconds() / 86400
            for p in merged
        )
        data["median_days"] = round(days, 1)
        detail += ", usually " + ("within a day" if days <= 1 else f"in {round(days)} days"
                                if round(days) > 1 else "in a day or two")
    if open_count:
        detail += f", {open_count} open now"
    level = ASK if rate < LOW_RATE else NOTE if rate < FAIR_RATE else OK
    return Finding("merges", level, f"they merged {rate:.0%} of outside PRs",
                   detail=detail, data=data)


def verdict(findings: list[Finding]) -> tuple[str, str]:
    stops = [f for f in findings if f.level == STOP]
    if stops:
        return "skip", stops[0].text
    asks = [f for f in findings if f.level == ASK]
    first = [f for f in asks if f.check != "merges"]
    if first:
        rule = next((f for f in first if f.check == "rules"), None)
        return "ask first", (rule or first[0]).text
    if asks:
        return "risky", "they turn down most outside PRs"
    if unknown := [f for f in findings if f.level == UNKNOWN]:
        return "not sure", unknown[0].text
    if any(f.data.get("policy") == "banned" for f in findings):
        return "go", "but they don't take AI-written work"
    slow = next((f for f in findings if f.check == "merges" and f.level == NOTE), None)
    if slow and "rate" in slow.data:
        return "go", f"but they only merged {slow.data['rate']:.0%} of outside PRs"
    return "go", "nothing in your way"
