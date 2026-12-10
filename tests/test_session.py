import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from security.session import SecuritySession


class TestSecuritySession:
    def test_initial_role_is_guest(self):
        session = SecuritySession()
        assert session.get_role() == "guest"

    def test_authenticate_success(self, monkeypatch):
        session = SecuritySession()

        def mock_verify(phrase):
            return phrase == "correct phrase"

        monkeypatch.setattr("security.auth.verify_passphrase", mock_verify)

        result = session.authenticate("correct phrase")
        assert result is True
        assert session.get_role() == "owner"

    def test_authenticate_failure(self, monkeypatch):
        session = SecuritySession()

        def mock_verify(phrase):
            return False

        monkeypatch.setattr("security.auth.verify_passphrase", mock_verify)

        result = session.authenticate("wrong phrase")
        assert result is False
        assert session.get_role() == "guest"

    def test_logout_resets_to_guest(self, monkeypatch):
        session = SecuritySession()

        def mock_verify(phrase):
            return True

        monkeypatch.setattr("security.auth.verify_passphrase", mock_verify)

        session.authenticate("correct phrase")
        assert session.get_role() == "owner"

        session.logout()
        assert session.get_role() == "guest"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
