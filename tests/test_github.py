import ssl
import urllib.error
import urllib.request

import certifi
import pytest
import truststore

from worthapr import github
from worthapr.github import Client, WorthError, parse_target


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


@pytest.fixture
def no_choice(monkeypatch):
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)


def test_the_system_checks_certificates(no_choice):
    assert isinstance(github._context(), truststore.SSLContext)


def test_missing_system_certificates_have_a_backup(no_choice, monkeypatch):
    loaded = []
    monkeypatch.setattr(truststore.SSLContext, "load_verify_locations",
                        lambda self, cafile: loaded.append(cafile))
    github._context()
    assert loaded == [certifi.where()]


@pytest.mark.parametrize("name", ["SSL_CERT_FILE", "SSL_CERT_DIR"])
def test_chosen_certificates_are_respected(no_choice, monkeypatch, name):
    monkeypatch.setenv(name, "/somewhere")
    assert type(github._context()) is ssl.SSLContext


@pytest.mark.parametrize("chosen", [True, False])
def test_certificates_are_always_checked(no_choice, monkeypatch, chosen):
    if chosen:
        monkeypatch.setenv("SSL_CERT_FILE", "/somewhere")
    context = github._context()
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname


@pytest.mark.parametrize("reason, message", [
    (ssl.SSLCertVerificationError("unable to get local issuer certificate"), "certificate"),
    (OSError("no route to host"), "connection"),
])
def test_failed_connection_says_why(monkeypatch, reason, message):
    def fail(*args, **kwargs):
        raise urllib.error.URLError(reason)

    monkeypatch.setattr(urllib.request, "urlopen", fail)
    with pytest.raises(WorthError, match=message):
        Client("token").query("{ viewer { login } }")
