"""
Tests for code execution tool.
"""

import pytest
from tools.code_exec import (
    CodeExecutionTool,
    code_exec_func,
    CodeExecutionError,
    SandboxedExecutor,
)
from tools.base import ToolResult, Permission


class TestSandboxedExecutor:
    """Tests for the sandboxed executor."""

    def test_basic_execution(self):
        """Test basic code execution."""
        executor = SandboxedExecutor()
        result = executor.execute("x = 2 + 2\nprint(x)")
        assert result["success"] is True
        assert "4" in result["stdout"]

    def test_variable_capture(self):
        """Test that variables are captured."""
        executor = SandboxedExecutor()
        result = executor.execute("x = 10\ny = 20\nz = x + y")
        assert result["success"] is True
        assert result["variables"]["x"] == 10
        assert result["variables"]["y"] == 20
        assert result["variables"]["z"] == 30

    def test_allowed_imports(self):
        """Test allowed module imports."""
        executor = SandboxedExecutor()
        result = executor.execute("import math\nprint(math.sqrt(16))")
        assert result["success"] is True
        assert "4.0" in result["stdout"]

    def test_disallowed_imports(self):
        """Test that disallowed imports are blocked."""
        executor = SandboxedExecutor()
        result = executor.execute("import os\nprint(os.listdir())")
        assert result["success"] is False
        assert "Import not allowed" in result["error"]

    def test_syntax_error(self):
        """Test syntax error handling."""
        executor = SandboxedExecutor()
        result = executor.execute("x = ")
        assert result["success"] is False
        assert "SyntaxError" in result["error"]

    def test_runtime_error(self):
        """Test runtime error handling."""
        executor = SandboxedExecutor()
        result = executor.execute("x = 1 / 0")
        assert result["success"] is False
        assert "ZeroDivisionError" in result["error"]

    def test_stdout_capture(self):
        """Test stdout capture."""
        executor = SandboxedExecutor()
        result = executor.execute("print('hello')\nprint('world')")
        assert result["success"] is True
        assert "hello" in result["stdout"]
        assert "world" in result["stdout"]

    def test_stderr_capture(self):
        """Test stderr capture."""
        executor = SandboxedExecutor()
        import sys

        result = executor.execute("import sys\nprint('error', file=sys.stderr)")
        assert result["success"] is True
        assert "error" in result["stderr"]


class TestCodeExecutionTool:
    """Tests for CodeExecutionTool class."""

    def test_code_exec_tool_initialization(self):
        """Test tool initializes correctly."""
        tool = CodeExecutionTool()
        assert tool.name == "code_exec"
        assert tool.permission == Permission.OWNER
        assert len(tool.parameters) == 3

    def test_execute_missing_code(self):
        """Test execute fails with missing required code."""
        tool = CodeExecutionTool()
        result = tool.execute(timeout=5)
        assert result.success is False
        assert "Missing required parameter: code" in result.error

    def test_execute_simple_code(self):
        """Test executing simple code."""
        tool = CodeExecutionTool()
        result = tool.execute(code="result = 2 * 3")
        assert result.success is True
        assert result.result["variables"]["result"] == 6

    def test_execute_with_print(self):
        """Test executing code with print."""
        tool = CodeExecutionTool()
        result = tool.execute(code="print('Hello from sandbox')")
        assert result.success is True
        assert "Hello from sandbox" in result.result["stdout"]

    def test_execute_with_error(self):
        """Test executing code that raises an error."""
        tool = CodeExecutionTool()
        result = tool.execute(code="raise ValueError('test error')")
        assert result.success is False
        assert "ValueError" in result.error

    def test_execute_timeout_parameter(self):
        """Test timeout parameter is respected."""
        tool = CodeExecutionTool()
        result = tool.execute(code="x = 1", timeout=10)
        assert result.success is True

    def test_execute_max_timeout_enforced(self):
        """Test max timeout of 30 seconds is enforced."""
        tool = CodeExecutionTool()
        result = tool.execute(code="x = 1", timeout=100)
        # Should not fail, just use max timeout internally
        assert result.success is True


class TestCodeExecFunction:
    """Tests for the function-based code execution."""

    def test_code_exec_func_via_registry(self):
        """Test function tool works via registry (owner permission)."""
        from tools import registry
        from tools.base import Permission

        tool = registry.get("code_exec")
        assert tool is not None
        assert tool.permission == Permission.OWNER

        # Execute as owner (permission checked by registry.execute)
        result = tool.execute(code="x = 42")
        assert result.success is True
        assert result.result["variables"]["x"] == 42

    def test_code_exec_func_blocked_for_guest(self):
        """Test function tool is blocked for guest."""
        from tools import registry
        from tools.base import Permission

        tool = registry.get("code_exec")
        assert tool is not None

        # Execute as guest - should fail due to permission check in registry
        result = registry.execute("code_exec", Permission.GUEST, code="x = 42")
        assert result.success is False
        assert "Permission denied" in result.error


class TestCodeExecutionIntegration:
    """Integration tests for code execution."""

    def test_math_operations(self):
        """Test various math operations."""
        executor = SandboxedExecutor()
        result = executor.execute("""
import math
import random
import statistics

data = [random.randint(1, 100) for _ in range(10)]
mean_val = statistics.mean(data)
sqrt_val = math.sqrt(16)
print(f"Mean: {mean_val}, Sqrt: {sqrt_val}")
""")
        assert result["success"] is True
        assert "Mean:" in result["stdout"]
        assert "Sqrt:" in result["stdout"]
        assert result["variables"]["sqrt_val"] == 4.0

    def test_json_processing(self):
        """Test JSON processing."""
        executor = SandboxedExecutor()
        result = executor.execute("""
import json
data = {"name": "Jarvis", "version": 1.0, "features": ["voice", "tools", "memory"]}
json_str = json.dumps(data)
parsed = json.loads(json_str)
print(json_str)
""")
        assert result["success"] is True
        assert "Jarvis" in result["stdout"]
        assert result["variables"]["parsed"]["name"] == "Jarvis"

    def test_datetime_operations(self):
        """Test datetime operations."""
        executor = SandboxedExecutor()
        result = executor.execute("""
from datetime import datetime, timedelta
now = datetime.now()
future = now + timedelta(days=7)
print(f"Now: {now}, Future: {future}")
""")
        assert result["success"] is True
        assert "Now:" in result["stdout"]
        assert "Future:" in result["stdout"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
