import ssl
import urllib.error
import urllib.request

import pytest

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


class Context:
    def __init__(self, count):
        self.count = count
        self.loaded = []

    def cert_store_stats(self):
        return {"x509_ca": self.count}

    def load_verify_locations(self, cafile):
        self.loaded.append(cafile)


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    path = tmp_path / "cert.pem"
    path.write_text("")
    monkeypatch.setattr(github, "BUNDLES", (str(tmp_path / "missing.pem"), str(path)))
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)
    return str(path)


def contexts(monkeypatch, count):
    context = Context(count)
    monkeypatch.setattr(ssl, "create_default_context", lambda: context)
    return context


def test_python_without_certificates_uses_the_system_ones(bundle, monkeypatch):
    context = contexts(monkeypatch, 0)
    assert github._context() is context
    assert context.loaded == [bundle]


def test_python_with_certificates_is_left_alone(bundle, monkeypatch):
    context = contexts(monkeypatch, 120)
    github._context()
    assert context.loaded == []


@pytest.mark.parametrize("name", ["SSL_CERT_FILE", "SSL_CERT_DIR"])
def test_chosen_certificates_are_respected(bundle, monkeypatch, name):
    context = contexts(monkeypatch, 0)
    monkeypatch.setenv(name, "/somewhere")
    github._context()
    assert context.loaded == []


def test_certificates_are_always_checked():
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
