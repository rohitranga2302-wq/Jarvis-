"""
Tests for file operations tool.
"""

import tempfile
import os
from pathlib import Path
from tools.files import FileOperationsTool, file_ops_func, FileOperationsError
from tools.base import ToolResult


class TestFileOperationsTool:
    """Tests for FileOperationsTool class."""

    def test_file_ops_tool_initialization(self):
        """Test tool initializes correctly."""
        tool = FileOperationsTool()
        assert tool.name == "file_ops"
        assert tool.permission.value == "guest"
        assert len(tool.parameters) == 5

    def test_file_ops_tool_parameters(self):
        """Test tool parameter definitions."""
        tool = FileOperationsTool()
        param_names = [p.name for p in tool.parameters]
        assert "operation" in param_names
        assert "path" in param_names
        assert "content" in param_names
        assert "destination" in param_names
        assert "recursive" in param_names

    def test_execute_missing_operation(self):
        """Test execute fails with missing required operation."""
        tool = FileOperationsTool()
        result = tool.execute(path="test.txt")
        assert result.success is False
        assert "Missing required parameter: operation" in result.error

    def test_execute_missing_path(self):
        """Test execute fails with missing required path."""
        tool = FileOperationsTool()
        result = tool.execute(operation="read")
        assert result.success is False
        assert "Missing required parameter: path" in result.error

    def test_execute_unknown_operation(self):
        """Test execute fails with unknown operation."""
        tool = FileOperationsTool()
        result = tool.execute(operation="invalid", path="test.txt")
        assert result.success is False
        assert "Unknown operation" in result.error

    def test_write_and_read_file(self):
        """Test writing and reading a file."""
        tool = FileOperationsTool()
        # Write
        result = tool.execute(operation="write", path="test.txt", content="Hello World")
        assert result.success is True
        assert result.result["path"] == "test.txt"

        # Read
        result = tool.execute(operation="read", path="test.txt")
        assert result.success is True
        assert result.result["content"] == "Hello World"

    def test_list_directory(self):
        """Test listing directory contents."""
        tool = FileOperationsTool()
        # Create some files
        tool.execute(operation="write", path="file1.txt", content="content1")
        tool.execute(operation="write", path="file2.txt", content="content2")
        tool.execute(operation="mkdir", path="subdir", recursive=True)
        tool.execute(operation="write", path="subdir/file3.txt", content="content3")

        # List root
        result = tool.execute(operation="list", path=".")
        assert result.success is True
        assert result.result["count"] >= 3

        # List subdir
        result = tool.execute(operation="list", path="subdir")
        assert result.success is True
        assert result.result["count"] == 1

    def test_delete_file(self):
        """Test deleting a file."""
        tool = FileOperationsTool()
        tool.execute(operation="write", path="todelete.txt", content="delete me")

        result = tool.execute(operation="delete", path="todelete.txt")
        assert result.success is True

        # Verify deleted
        result = tool.execute(operation="exists", path="todelete.txt")
        assert result.success is True
        assert result.result["exists"] is False

    def test_delete_directory_recursive(self):
        """Test deleting a directory recursively."""
        tool = FileOperationsTool()
        tool.execute(operation="mkdir", path="dir/subdir", recursive=True)
        tool.execute(operation="write", path="dir/file.txt", content="test")

        result = tool.execute(operation="delete", path="dir", recursive=True)
        assert result.success is True

    def test_copy_file(self):
        """Test copying a file."""
        tool = FileOperationsTool()
        tool.execute(operation="write", path="source.txt", content="copy me")

        result = tool.execute(
            operation="copy", path="source.txt", destination="dest.txt"
        )
        assert result.success is True

        # Verify copy
        result = tool.execute(operation="read", path="dest.txt")
        assert result.success is True
        assert result.result["content"] == "copy me"

    def test_move_file(self):
        """Test moving a file."""
        tool = FileOperationsTool()
        tool.execute(operation="write", path="tomove.txt", content="move me")

        result = tool.execute(
            operation="move", path="tomove.txt", destination="moved.txt"
        )
        assert result.success is True

        # Verify moved
        result = tool.execute(operation="exists", path="tomove.txt")
        assert result.result["exists"] is False
        result = tool.execute(operation="read", path="moved.txt")
        assert result.result["content"] == "move me"

    def test_path_traversal_blocked(self):
        """Test that path traversal is blocked."""
        tool = FileOperationsTool()
        result = tool.execute(operation="read", path="../../etc/passwd")
        assert result.success is False
        assert "Path traversal attempt blocked" in result.error


class TestFileOpsFunction:
    """Tests for the function-based file operations."""

    def test_file_ops_func_via_registry(self):
        """Test function tool works via registry."""
        from tools import registry

        tool = registry.get("file_ops")
        assert tool is not None

        # Write and read
        result = tool.execute(
            operation="write", path="func_test.txt", content="Function test"
        )
        assert result.success is True

        result = tool.execute(operation="read", path="func_test.txt")
        assert result.success is True
        assert result.result["content"] == "Function test"


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])
