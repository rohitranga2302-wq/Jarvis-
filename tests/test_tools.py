import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.base import (
    Tool,
    ToolRegistry,
    Permission,
    ToolResult,
    tool,
)
from tools import registry


class TestToolBase:
    def test_tool_registry(self):
        reg = ToolRegistry()

        class TestTool(Tool):
            name = "test"
            description = "Test tool"
            permission = Permission.GUEST
            parameters = []

            def execute(self, **kwargs):
                return ToolResult(success=True, result="ok")

        reg.register(TestTool())
        assert reg.get("test") is not None
        assert reg.get("nonexistent") is None

    def test_permission_check(self):
        reg = ToolRegistry()

        class OwnerTool(Tool):
            name = "owner_tool"
            permission = Permission.OWNER

            def execute(self, **kwargs):
                return ToolResult(success=True)

        reg.register(OwnerTool())

        # Guest should be denied
        result = reg.execute("owner_tool", Permission.GUEST)
        assert result.success is False
        assert "Permission denied" in result.error

        # Owner should be allowed
        result = reg.execute("owner_tool", Permission.OWNER)
        assert result.success is True

    def test_function_tool(self):
        @tool(name="add", permission=Permission.GUEST)
        def add(a: int, b: int) -> int:
            return a + b

        result = add.execute(a=2, b=3)
        assert result.success is True
        assert result.result == 5

    def test_function_tool_validation(self):
        @tool(name="greet", permission=Permission.GUEST)
        def greet(name: str) -> str:
            return f"Hello {name}"

        # Missing required param
        result = greet.execute()
        assert result.success is False
        assert "Missing required parameter" in result.error

        # Valid
        result = greet.execute(name="World")
        assert result.success is True
        assert result.result == "Hello World"


class TestBuiltInTools:
    def test_registry_has_tools(self):
        tools = registry.list_tools()
        assert len(tools) > 0
        tool_names = [t.name for t in tools]
        assert "get_time" in tool_names
        assert "get_date" in tool_names

    def test_get_time_tool(self):
        tool_obj = registry.get("get_time")
        assert tool_obj is not None
        result = registry.execute("get_time", Permission.GUEST)
        assert result.success is True
        assert ":" in str(result.result)  # Time format HH:MM AM/PM

    def test_get_date_tool(self):
        tool_obj = registry.get("get_date")
        assert tool_obj is not None
        result = registry.execute("get_date", Permission.GUEST)
        assert result.success is True
        assert "," in str(result.result)  # Date format

    def test_owner_tools_blocked_for_guest(self):
        owner_tools = [
            "open_app",
            "send_notification",
            "vibrate",
            "run_shell_command",
            "macrodroid_trigger",
            "macrodroid_list",
            "macrodroid_set_state",
        ]
        for tool_name in owner_tools:
            result = registry.execute(tool_name, Permission.GUEST)
            assert result.success is False
            assert "Permission denied" in result.error

    def test_macrodroid_tools_registered(self):
        tool_names = [t.name for t in registry.list_tools()]
        assert "macrodroid_trigger" in tool_names
        assert "macrodroid_list" in tool_names
        assert "macrodroid_get_state" in tool_names
        assert "macrodroid_set_state" in tool_names

    def test_macrodroid_get_state_guest_access(self):
        tool_obj = registry.get("macrodroid_get_state")
        assert tool_obj is not None
        # Changed to OWNER for security - MacroDroid state could leak info
        assert tool_obj.permission == Permission.OWNER

    def test_run_shell_command_disabled_by_default(self):
        """Test run_shell_command is disabled by default."""
        from config import DEFAULT_CONFIG

        assert getattr(DEFAULT_CONFIG, "run_shell_enabled", False) is False

        tool_obj = registry.get("run_shell_command")
        assert tool_obj is not None

        # Execute as owner but without enable flag
        result = registry.execute(
            "run_shell_command", Permission.OWNER, command="echo test", confirm=True
        )
        assert result.success is False
        assert "disabled" in result.error.lower()

    def test_run_shell_command_requires_confirmation(self):
        """Test run_shell_command requires confirm=true."""
        from config import DEFAULT_CONFIG

        # Enable shell execution for this test
        DEFAULT_CONFIG.run_shell_enabled = True
        try:
            tool_obj = registry.get("run_shell_command")
            assert tool_obj is not None

            # Execute without confirm - should fail
            result = registry.execute(
                "run_shell_command", Permission.OWNER, command="echo test"
            )
            assert result.success is False
            assert "confirm" in result.error.lower()

            # Execute with confirm - should work (if command is safe)
            result = registry.execute(
                "run_shell_command", Permission.OWNER, command="echo test", confirm=True
            )
            # May succeed or fail depending on command safety, but not due to missing confirm
            assert "confirm" not in result.error.lower() if not result.success else True
        finally:
            DEFAULT_CONFIG.run_shell_enabled = False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
