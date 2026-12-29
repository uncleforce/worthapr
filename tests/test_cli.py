import io

import pytest
from samples import NOW, REPO, ago, closed, issue

from worthapr import checks, github
from worthapr.checks import ASK, NOTE, OK, STOP, UNKNOWN, Finding
from worthapr.cli import PLAIN, _show, clean, inspect, render
from worthapr.github import WorthError


class FakeClient:
    def __init__(self, broken=False, labels=(), rules="Run the tests."):
        self.broken = broken
        self.labels = labels
        self.rules = rules

    def query(self, query, **variables):
        if query is github.TEMPLATES:
            if self.broken:
                raise WorthError("GitHub query failed")
            return {"repository": {"pullRequestTemplates": []}}
        if query is github.CLOSED_PRS:
            nodes = [dict(closed(True), id=str(n), updatedAt=ago(5)) for n in range(12)]
            page = {"hasNextPage": False, "endCursor": None}
            return {"repository": {"pullRequests": {"nodes": nodes, "pageInfo": page}}}
        if query is github.ISSUE:
            node = dict(issue(labels=self.labels), __typename="Issue", locked=False)
            return {"repository": {"issueOrPullRequest": node}}
        return {"viewer": {"login": "me"}, "repository": {
            "nameWithOwner": REPO, "isArchived": False, "pullRequests": {"totalCount": 3},
            "contributingGuidelines": {"url": "url", "body": self.rules},
            "policy": None, "githubPolicy": None}}


def test_broken_query_never_ends_in_go():
    assert inspect(FakeClient(), "someone", "project", 1, NOW)["verdict"] == "go"
    assert inspect(FakeClient(broken=True), "someone", "project", 1, NOW)["verdict"] == "not sure"


def test_labels_count():
    def word(**parts):
        return inspect(FakeClient(**parts), "someone", "project", 1, NOW)["verdict"]

    rules = "We close PRs with no linked, accepted issue."
    assert word(labels=["done - not released yet"]) == "skip"
    assert word(rules=rules) == "ask first"
    assert word(rules=rules, labels=["accepted"]) == "go"


def test_output_is_safe():
    nasty = "hi\x1b]0;evil\x07 \u202ethere\n"
    assert clean(nasty) == "hi]0;evil there"
    page = {"target": "a/b", "title": nasty, "verdict": "go", "why": "ok",
            "findings": [Finding("taken", ASK, nasty, nasty, nasty)]}
    assert "\x1b" not in render(page, color=False, width=80)


def test_old_windows_console(monkeypatch):
    out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", newline="")
    monkeypatch.setattr("sys.stdout", out)
    _show("\u2713 done \u0645")
    out.flush()
    assert out.buffer.getvalue().split() == [b"+", b"done", b"?"]


def test_long_lines_wrap_on_words():
    page = {"target": "a/b", "title": "", "verdict": "go", "why": "ok",
            "findings": [Finding("merges", OK, "word " * 40)]}
    lines = render(page, color=False, width=60).splitlines()
    assert all(len(line) <= 60 for line in lines)
    assert sum(line.startswith("  │ │  word") for line in lines) > 1


@pytest.mark.parametrize("word, back", [("go", True), ("ask first", False), ("skip", False)])
def test_branch_only_merges_on_go(word, back):
    page = {"target": "a/b#1", "title": "t", "verdict": word, "why": "ok",
            "findings": [Finding("rules", ASK, "x")]}
    assert ("├─╯" in render(page, color=False, width=80)) is back


def test_every_mark_has_a_plain_one():
    page = {"target": "a/b", "title": "t…", "why": "ok",
            "findings": [Finding("x", level, "x") for level in (OK, NOTE, UNKNOWN, ASK, STOP)]
            + [checks.merge_rate([closed(True)] * 5 + [closed(False)] * 5, 0, NOW)]}
    for word in ("go", "ask first", "risky", "not sure", "skip"):
        drawn = render(dict(page, verdict=word), color=False, width=80)
        assert drawn.translate(PLAIN).isascii()
