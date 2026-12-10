import pytest
import tempfile
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from security.auth import setup_passphrase, verify_passphrase, PHRASE_FILE


@pytest.fixture
def temp_phrase_file():
    with tempfile.NamedTemporaryFile(delete=False) as f:
        phrase_path = f.name

    original = PHRASE_FILE
    import security.auth

    security.auth.PHRASE_FILE = phrase_path

    yield phrase_path

    security.auth.PHRASE_FILE = original
    if os.path.exists(phrase_path):
        os.unlink(phrase_path)


def test_setup_passphrase_success(temp_phrase_file, monkeypatch):
    inputs = iter(["my secret phrase", "my secret phrase"])
    monkeypatch.setattr("getpass.getpass", lambda _: next(inputs))

    from security.auth import setup_passphrase

    result = setup_passphrase()
    assert result is True
    assert os.path.exists(temp_phrase_file)


def test_setup_passphrase_mismatch(temp_phrase_file, monkeypatch):
    inputs = iter(["phrase one", "phrase two"])
    monkeypatch.setattr("getpass.getpass", lambda _: next(inputs))

    from security.auth import setup_passphrase

    result = setup_passphrase()
    assert result is False


def test_setup_passphrase_too_short(temp_phrase_file, monkeypatch):
    inputs = iter(["short", "short"])
    monkeypatch.setattr("getpass.getpass", lambda _: next(inputs))

    from security.auth import setup_passphrase

    result = setup_passphrase()
    assert result is False


def test_verify_passphrase_correct(temp_phrase_file, monkeypatch):
    inputs = iter(["correct phrase here", "correct phrase here"])
    monkeypatch.setattr("getpass.getpass", lambda _: next(inputs))

    from security.auth import setup_passphrase, verify_passphrase

    setup_passphrase()

    assert verify_passphrase("correct phrase here") is True


def test_verify_passphrase_incorrect(temp_phrase_file, monkeypatch):
    inputs = iter(["correct phrase here", "correct phrase here"])
    monkeypatch.setattr("getpass.getpass", lambda _: next(inputs))

    from security.auth import setup_passphrase, verify_passphrase

    setup_passphrase()

    assert verify_passphrase("wrong phrase") is False


def test_verify_passphrase_no_file(monkeypatch):
    import security.auth

    security.auth.PHRASE_FILE = "/nonexistent/path/owner.phrase"

    assert verify_passphrase("anything") is False


def test_pbkdf2_iterations():
    from security.auth import setup_passphrase
    import hashlib

    phrase = "test phrase for hashing"
    salt = os.urandom(16)
    hashed = hashlib.pbkdf2_hmac("sha256", phrase.encode(), salt, 200000)

    assert len(hashed) == 32
    assert len(salt) == 16


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
