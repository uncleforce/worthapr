import pytest
from samples import NOW, REPO, closed, issue, post, pull

from worthapr import checks
from worthapr.checks import ASK, NOTE, OK, STOP, UNKNOWN, Finding


def rule(text, complete=True, mine=False):
    return checks.assignment([("url", text)], complete, mine).level


@pytest.mark.parametrize("text", [
    "Every PR must be linked to an issue that is assigned to the PR author.",
    "- [ ] ✅ The linked issue is assigned to the author of this PR",
    "2. Ask in the issue comments to be assigned to it, and wait for a maintainer to assign you.",
    "<!-- Every PR must be linked to an issue\nthat is assigned to the PR author. -->",
    "Comment on the issue and we'll assign it to you.",
    "Don't start until you've been assigned.",
    "- [ ] I have been assigned to work on this feature/issue.",
    "If you aren't vouched, any pull requests you open will be\nautomatically closed.",
])
def test_assignment_needed(text):
    assert rule(text) == ASK


@pytest.mark.parametrize("text", [
    "- [ ] I have assigned the correct reviewers to this PR",
    "Reviewers are typically assigned within a week of filing a request.",
    "You don't need to ask for an issue to be assigned to you.",
    "Run the tests before you push.",
])
def test_assignment_not_needed(text):
    assert rule(text) == OK


def test_assignment_is_mine():
    text = "Every PR must be linked to an issue that is assigned to the PR author."
    assert rule(text, mine=True) == OK


def test_talk_first():
    text = ("When contributing to this repository, please first discuss the change you wish\n"
            "to make via issue, email, or any other method before making a change.")
    docs = [("url", text)]
    assert checks.assignment(docs, True, False, has_issue=True).level == NOTE
    assert checks.assignment(docs, True, False, has_issue=False).level == ASK


@pytest.mark.parametrize("text, level", [
    ("Please open an issue before you start working on a big change.", ASK),
    ("Before submitting a pull request, please open an issue to talk about it.", ASK),
    ("For new features, open an issue first.", ASK),
    ("Before you open an issue, please search existing issues.", OK),
    ("If you create an issue, first check the docs.", OK),
    ("You don't need to open an issue first for typos.", OK),
])
def test_talk_first_wording(text, level):
    assert checks.assignment([("url", text)], True, False, has_issue=False).level == level


ACCEPTED = [
    "We close PRs with no linked, accepted issue, including typo fixes.",
    "We review an outside pull request only when it answers an issue labeled `accepted`.",
    "A pull request must link an issue that a maintainer has approved.",
    "Wait for a maintainer to approve the issue before you open a pull request.",
]


@pytest.mark.parametrize("text", ACCEPTED)
def test_issue_has_to_be_accepted(text):
    docs = [("url", text)]
    assert checks.assignment(docs, True, False).level == ASK
    assert checks.assignment(docs, True, False, labels=["bug"]).level == ASK
    assert checks.assignment(docs, True, False, labels=["pr-welcome"]).level == OK
    assert checks.assignment(docs, True, False, labels=["status: accepted"]).level == OK
    assert checks.assignment(docs, True, True).level == OK


@pytest.mark.parametrize("text", [
    "Issues labeled good first issue are a nice place to start.",
    "Once your pull request is approved a maintainer will merge it.",
    "Wait for the checks to be approved before we merge your pull request.",
    "The issue tracker is only for confirmed bugs.",
])
def test_issue_does_not_have_to_be_accepted(text):
    assert rule(text) == OK


def test_approval_for_big_changes_only():
    docs = [("url", "New features need an approved issue before you open a pull request.")]
    assert checks.assignment(docs, True, False).level == NOTE
    assert checks.assignment(docs, True, False, has_issue=False).level == ASK


@pytest.mark.parametrize("label, level", [
    ("done - not released yet", STOP),
    ("Status: Fixed", STOP),
    ("wontfix", STOP),
    ("duplicate", STOP),
    ("In Progress", ASK),
    ("status/wip", ASK),
    ("needs-decision", ASK),
    ("blocked", ASK),
])
def test_labels(label, level):
    assert [f.level for f in checks.marked([label], False)] == [level]


@pytest.mark.parametrize("label", [
    "bug", "help wanted", "good first issue", "not fixed", "unreleased", "needs-triage",
    "area: progress bar", "duplicate detection",
])
def test_labels_that_say_nothing(label):
    assert checks.marked([label], False) == []


def test_in_progress_is_fine_when_it_is_mine():
    assert checks.marked(["in progress"], True) == []


def test_failed_read_is_not_a_pass():
    assert rule("Run the tests.", complete=False) == UNKNOWN


def test_failed_ai_read_is_not_a_pass():
    assert checks.ai_policy([], complete=False).level == UNKNOWN


@pytest.mark.parametrize("text", [
    "We are **not accepting contributions** to [tldraw](https://x.y) at this time.",
    "Pull requests are turned off for this repository.",
    "We do not accept\npull requests from non-maintainers and do not allow code changes.",
])
def test_no_outsiders(text):
    assert checks.no_outsiders([("url", text)]).level == STOP


@pytest.mark.parametrize("text", [
    "We do not accept pull requests without tests.",
    "We don't accept AI-generated pull requests.",
    "We accept pull requests from everyone.",
])
def test_outsiders_welcome(text):
    assert checks.no_outsiders([("url", text)]) is None


@pytest.mark.parametrize("text, policy", [
    ("LocalSend disallows AI generated contributions unless:", "limited"),
    ("why you chose this in your own words (no AI please).", "limited"),
    ("- [ ] **If AI tools were used**, I have disclosed which ones", "disclose"),
    ("- [ ] I did **not** use AI to develop this pull request.", "disclose"),
    ("Feel free to use AI assistants to help you draft this!", "mentioned"),
    ("Please wait and maintain the domain.", "none found"),
    ("If you can't explain your changes\nwithout the aid of AI tools, do not contribute.",
     "mentioned"),
    ("Contributions must not include content generated by large language models.", "banned"),
    ("We don't accept AI-generated pull requests.", "banned"),
    ("We ask that all code submitted is written and understood by a human.", "banned"),
    ("We do not accept AI-generated code that you have not reviewed.", "limited"),
    ("I know that writing a PR, in whole or in part, using AI/LLM is prohibited.", "banned"),
    ("We DO NOT accept contributions that are generated by Large Language Models.", "banned"),
    ("Contributions from autonomous AI agents are not accepted.", "limited"),
    ("- [ ] By a user (no AI assistance)", "mentioned"),
    ("Do not credit an AI assistant as an author.", "mentioned"),
    ("AI-generated code requires the same tests as human-written code.", "mentioned"),
    ("LLM contributions are not banned, but we review them closely.", "mentioned"),
    ("Most packages need Node 20 and @knolo/ai-sdk needs 22.", "none found"),
    ("server/core/: the Go API server with search and the AI assistant.", "none found"),
    ("Thanks to @ai-babai for the streaming fixes.", "none found"),
])
def test_ai(text, policy):
    assert checks.ai_policy([("url", text)], True).data["policy"] == policy


def test_ai_quote_is_the_rule_and_not_the_heading():
    text = "## AI Usage\n\nPlease read and check any code an AI tool wrote for you."
    assert checks.ai_policy([("url", text)], True).quote.startswith("Please read")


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


@pytest.mark.parametrize("text", [
    "We're testing that now and working on a fix.",
    "I'll fix this in the next release.",
    "Thanks for letting us know. We're on it!",
    "We have a fix pending for the next release.",
    "We should update and it's planned, but it will take a bit of time.",
    "Thanks! Out now in 3.1.0, could you update?",
    "I released the fix in v0.3.9.",
])
def test_the_team_is_on_it(text):
    assert levels(comments=[post(text, role="MEMBER")]) == [ASK]
    assert levels(comments=[post(text, role="MEMBER", days=45)]) == [OK]
    assert levels(comments=[post(text, role="MEMBER")], assignees=["me"]) == [OK]


@pytest.mark.parametrize("text", [
    "I'd be happy to accept a patch that fixes this.",
    "Nobody on the team is working on this, a PR is welcome.",
    "This is not planned for the near future.",
    "Are you still working on this?",
    "It isn't fixed in 2.0.",
    "If you send a PR we'll fix the docs with it.",
])
def test_the_team_is_not_on_it(text):
    assert levels(comments=[post(text, role="MEMBER")]) == [OK]


def test_open_pr_that_only_says_it_in_text():
    assert levels(mentions=[pull(body="Resolves: silent failures in #1.")]) == [STOP]
    assert levels(mentions=[pull(title="Correct the sampling (#1)")]) == [STOP]
    assert levels(mentions=[pull(body="Resolves: part of #1")]) == [ASK]
    assert levels(mentions=[pull(body="Fixes #12, seen while reading #1")]) == [ASK]
    assert levels(mentions=[pull(body="This does not fix #1")]) == [ASK]


def test_open_pr_for_one_part_of_a_list():
    part = pull(body="Fixes the second box in #1")
    boxes = "- [x] one\n- [ ] two\n- [ ] three"
    assert levels(body=boxes, mentions=[part]) == [ASK]


def rate(prs):
    return checks.merge_rate(prs, 0, NOW)


def test_rate():
    result = rate([closed(True)] * 8 + [closed(False)] * 2)
    assert (result.level, result.data["rate"], result.data["median_days"]) == (OK, 0.8, 2)
    assert rate([closed(True)] * 4 + [closed(False)] * 6).level == NOTE
    assert rate([closed(True)] * 2 + [closed(False)] * 8).level == ASK
    assert rate([closed(False)] * 12).level == ASK


def test_rate_only_counts_outsiders():
    outside = [closed(True)] * 10
    team = [closed(True, who="dev", role="MEMBER"), closed(True, who="boss")]
    assert rate(outside + team).data["decided"] == 10


def test_rate_skips_withdrawn_and_old():
    prs = [closed(True)] * 10 + [closed(False, closed_by="x")] * 5 + [closed(False, days=400)]
    assert rate(prs).data["decided"] == 10
    assert rate(prs).data["withdrawn"] == 5


def test_small_sample_is_not_judged():
    assert rate([closed(True)] * 3).level == NOTE
    assert rate([closed(False)] * 3).level == UNKNOWN
    assert rate([]).level == UNKNOWN


@pytest.mark.parametrize("found, word", [
    ([], "go"),
    ([("ai", NOTE)], "go"),
    ([("rules", UNKNOWN)], "not sure"),
    ([("merges", ASK)], "risky"),
    ([("merges", ASK), ("rules", ASK)], "ask first"),
    ([("rules", UNKNOWN), ("taken", ASK)], "ask first"),
    ([("rules", ASK), ("taken", STOP)], "skip"),
])
def test_verdict(found, word):
    assert checks.verdict([Finding(c, level, "x") for c, level in found])[0] == word


def test_verdict_tells_you_about_an_ai_ban():
    ban = checks.ai_policy([("url", "We don't accept AI-generated pull requests.")], True)
    assert checks.verdict([ban]) == ("go", "but they don't take AI-written work")


def test_verdict_gives_the_real_reason():
    locked = [Finding("issue", ASK, "the issue is locked"), rate([closed(True)] * 10)]
    assert checks.verdict(locked) == ("ask first", "the issue is locked")
    low = [rate([closed(True)] * 4 + [closed(False)] * 6)]
    assert checks.verdict(low) == ("go", "but they only merged 40% of outside PRs")
