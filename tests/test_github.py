import pytest

from worthapr.github import WorthError, parse_target


@pytest.mark.parametrize("text, expected", [
    ("vacanza/holidays#5001", ("vacanza", "holidays", 5001)),
    ("https://github.com/vacanza/holidays/issues/5001", ("vacanza", "holidays", 5001)),
    ("github.com/a/b.c/issues/7?x=1#issuecomment-2", ("a", "b.c", 7)),
    ("https://github.com/a/b.git", ("a", "b", None)),
    ("a/b", ("a", "b", None)),
])
def test_target(text, expected):
    assert parse_target(text) == expected


@pytest.mark.parametrize("text", ["", "holidays", "https://gitlab.com/a/b", "a/b/c", "a/b#x"])
def test_bad_target(text):
    with pytest.raises(WorthError):
        parse_target(text)
