import pytest
from samples import NOW, REPO, issue, post, pull

from worthapr import checks
from worthapr.checks import ASK, NOTE, OK, STOP


def levels(**parts):
    return [f.level for f in checks.taken(issue(**parts), REPO, "me", NOW)]


@pytest.mark.parametrize("text", [
    "Could you please assign this issue to me?",
    "I would like to work on this",
    "I'd love to take it on.",
    "I\u2019m working on this",
    "I have a fix with tests and will open a pull request.",
    "@zulipbot claim",
    "/assign",
])
def test_claims(text):
    assert checks.is_claim(text)


@pytest.mark.parametrize("text", [
    "Is anyone working on this?",
    "Are you still working on this?",
    "I'm not working on this anymore",
    "Same problem here on Windows",
    "> I'd like to work on this\nThanks for the report",
])
def test_not_claims(text):
    assert not checks.is_claim(text)


def test_nobody():
    assert levels() == [OK]


def test_assigned():
    assert levels(assignees=["sara"]) == [STOP]
    assert levels(assignees=["Me"]) == [OK]


def test_open_pr():
    assert levels(closers=[pull()]) == [STOP]
    assert levels(closers=[pull(who="me")]) == [OK]
    assert levels(mentions=[pull()]) == [ASK]


def test_pr_in_another_repo_does_not_count():
    assert levels(mentions=[pull(repo="fork/project")]) == [OK]


def test_old_tries():
    assert levels(closers=[pull(state="MERGED")]) == [ASK]
    assert levels(closers=[pull(1, state="MERGED"), pull(2, state="MERGED")]) == [OK, NOTE]
    assert levels(closers=[pull(state="CLOSED")]) == [OK, NOTE]
    assert levels(mentions=[pull(state="MERGED")]) == [ASK]
    assert levels(mentions=[pull(1, state="MERGED"), pull(2, state="MERGED")]) == [OK, NOTE]


def test_comments():
    claim = "I'd like to work on this"
    assert levels(comments=[post(claim)]) == [ASK]
    assert levels(body="I have a fix ready") == [ASK]
    assert levels(comments=[post(claim, who="me")]) == [OK]
    assert levels(comments=[post(claim)], assignees=["me"]) == [OK]
    assert levels(comments=[post(claim, days=45)]) == [OK]
    assert levels(comments=[post(claim, role="MEMBER")]) == [OK]
    assert levels(comments=[post(claim, kind="Bot")]) == [OK]
