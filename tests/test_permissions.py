import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from security.permissions import check_permission, ROLES, GUEST_PERMISSIONS


class TestPermissions:
    def test_owner_has_all_permissions(self):
        assert check_permission(ROLES["OWNER"], "chat") is True
        assert check_permission(ROLES["OWNER"], "remember") is True
        assert check_permission(ROLES["OWNER"], "memory") is True
        assert check_permission(ROLES["OWNER"], "shutdown") is True
        assert check_permission(ROLES["OWNER"], "any_action") is True

    def test_guest_has_limited_permissions(self):
        for perm in GUEST_PERMISSIONS:
            assert check_permission(ROLES["GUEST"], perm) is True

        # Guests can access memory (their own category)
        assert check_permission(ROLES["GUEST"], "memory") is True
        assert check_permission(ROLES["GUEST"], "shutdown") is False
        assert check_permission(ROLES["GUEST"], "delete") is False

    def test_case_insensitive(self):
        assert check_permission("owner", "CHAT") is True
        assert check_permission("OWNER", "chat") is True
        assert check_permission("guest", "REMEMBER") is True
        assert check_permission("GUEST", "remember") is True
        assert check_permission("guest", "MEMORY") is True
        assert check_permission("GUEST", "memory") is True

    def test_unknown_role_denied(self):
        assert check_permission("unknown", "chat") is False
        assert check_permission("", "chat") is False

    def test_guest_permissions_set(self):
        expected = {
            "chat",
            "time",
            "status",
            "help",
            "remember",
            "memory",
            "tool",
            "tools",
        }
        assert GUEST_PERMISSIONS == expected


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
