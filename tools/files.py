"""
File operations tool with sandboxed directory access.
"""

import os
import shutil
from pathlib import Path
from typing import List, Dict
from .base import Tool, ToolResult, ToolParameter, Permission, tool
from config import DEFAULT_CONFIG


class FileOperationsError(Exception):
    """Exception raised when file operation fails."""

    pass


class FileOperationsTool(Tool):
    """Sandboxed file operations within a designated directory."""

    name = "file_ops"
    description = "Perform file operations (read, write, list, delete) within a sandboxed directory."
    permission = Permission.OWNER

    def __init__(self):
        # Use configured sandbox directory or default to ~/.jarvis/files
        sandbox_path = getattr(DEFAULT_CONFIG, "file_sandbox_path", None)
        if sandbox_path:
            self.sandbox_root = Path(sandbox_path).expanduser().resolve()
        else:
            self.sandbox_root = Path.home() / ".jarvis" / "files"
        self.sandbox_root.mkdir(parents=True, exist_ok=True)

        self.parameters = [
            ToolParameter(
                name="operation",
                type=str,
                description="Operation to perform: read, write, list, delete, exists, copy, move, mkdir",
                required=True,
            ),
            ToolParameter(
                name="path",
                type=str,
                description="Relative path within sandbox",
                required=True,
            ),
            ToolParameter(
                name="content",
                type=str,
                description="Content for write operation",
                required=False,
                default="",
            ),
            ToolParameter(
                name="destination",
                type=str,
                description="Destination path for copy/move operations",
                required=False,
                default="",
            ),
            ToolParameter(
                name="recursive",
                type=bool,
                description="Recursive operation for directories",
                required=False,
                default=False,
            ),
        ]

    def _resolve_path(self, path: str) -> Path:
        """Resolve path within sandbox, preventing directory traversal."""
        # Normalize path to remove . and .. components before resolution
        normalized = os.path.normpath(path)
        # Block absolute paths and paths starting with ..
        if os.path.isabs(normalized) or normalized.startswith(".."):
            raise FileOperationsError(f"Path traversal attempt blocked: {path}")

        target = (self.sandbox_root / normalized).resolve()
        sandbox_resolved = self.sandbox_root.resolve()

        # Ensure target is within sandbox using commonpath for safety
        try:
            if os.path.commonpath([str(target), str(sandbox_resolved)]) != str(
                sandbox_resolved
            ):
                raise FileOperationsError(f"Path traversal attempt blocked: {path}")
        except ValueError:
            # Different drives on Windows
            raise FileOperationsError(f"Path traversal attempt blocked: {path}")

        return target

    def execute(self, **kwargs) -> ToolResult:
        try:
            error = self.validate_params(kwargs)
            if error:
                return ToolResult(success=False, error=error)

            operation = kwargs["operation"].lower()
            path = kwargs["path"]
            content = kwargs.get("content", "")
            destination = kwargs.get("destination", "")
            recursive = kwargs.get("recursive", False)

            target = self._resolve_path(path)

            if operation == "read":
                return self._read_file(target)
            elif operation == "write":
                return self._write_file(target, content)
            elif operation == "list":
                return self._list_dir(target, recursive)
            elif operation == "delete":
                return self._delete_path(target, recursive)
            elif operation == "exists":
                return self._check_exists(target)
            elif operation == "copy":
                dest = self._resolve_path(destination)
                return self._copy_path(target, dest, recursive)
            elif operation == "move":
                dest = self._resolve_path(destination)
                return self._move_path(target, dest)
            elif operation == "mkdir":
                return self._make_dir(target, recursive)
            else:
                return ToolResult(
                    success=False,
                    error=f"Unknown operation: {operation}. Valid: read, write, list, delete, exists, copy, move, mkdir",
                )

        except FileOperationsError as e:
            return ToolResult(success=False, error=str(e))
        except OSError as e:
            return ToolResult(success=False, error=f"File operation failed: {e!s}")
        except (ValueError, KeyError) as e:
            return ToolResult(success=False, error=f"Invalid parameters: {e!s}")

    def _read_file(self, path: Path) -> ToolResult:
        if not path.exists():
            return ToolResult(
                success=False,
                error=f"File not found: {path.relative_to(self.sandbox_root)}",
            )
        if path.is_dir():
            return ToolResult(
                success=False, error="Path is a directory, use 'list' operation"
            )
        try:
            content = path.read_text(encoding="utf-8")
            return ToolResult(
                success=True,
                result={
                    "path": str(path.relative_to(self.sandbox_root)),
                    "content": content,
                    "size": path.stat().st_size,
                },
            )
        except UnicodeDecodeError:
            return ToolResult(success=False, error="File is not valid UTF-8 text")

    def _write_file(self, path: Path, content: str) -> ToolResult:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return ToolResult(
            success=True,
            result={
                "path": str(path.relative_to(self.sandbox_root)),
                "size": path.stat().st_size,
                "message": "File written successfully",
            },
        )

    def _list_dir(self, path: Path, recursive: bool) -> ToolResult:
        if not path.exists():
            return ToolResult(
                success=False,
                error=f"Path not found: {path.relative_to(self.sandbox_root)}",
            )
        if not path.is_dir():
            return ToolResult(success=False, error="Path is not a directory")

        items = []
        if recursive:
            for item in path.rglob("*"):
                rel = item.relative_to(self.sandbox_root)
                items.append(
                    {
                        "path": str(rel),
                        "type": "directory" if item.is_dir() else "file",
                        "size": item.stat().st_size if item.is_file() else 0,
                    }
                )
        else:
            for item in path.iterdir():
                rel = item.relative_to(self.sandbox_root)
                items.append(
                    {
                        "path": str(rel),
                        "type": "directory" if item.is_dir() else "file",
                        "size": item.stat().st_size if item.is_file() else 0,
                    }
                )

        return ToolResult(
            success=True,
            result={
                "path": str(path.relative_to(self.sandbox_root)),
                "items": sorted(items, key=lambda x: (x["type"], x["path"])),
                "count": len(items),
            },
        )

    def _delete_path(self, path: Path, recursive: bool) -> ToolResult:
        if not path.exists():
            return ToolResult(
                success=False,
                error=f"Path not found: {path.relative_to(self.sandbox_root)}",
            )

        if path.is_dir():
            if recursive:
                shutil.rmtree(path)
            else:
                try:
                    path.rmdir()
                except OSError:
                    return ToolResult(
                        success=False, error="Directory not empty. Use recursive=true"
                    )
        else:
            path.unlink()

        return ToolResult(
            success=True,
            result={
                "path": str(path.relative_to(self.sandbox_root)),
                "message": "Deleted successfully",
            },
        )

    def _check_exists(self, path: Path) -> ToolResult:
        return ToolResult(
            success=True,
            result={
                "path": str(path.relative_to(self.sandbox_root)),
                "exists": path.exists(),
                "type": "directory"
                if path.is_dir()
                else "file"
                if path.is_file()
                else "other",
            },
        )

    def _copy_path(self, src: Path, dst: Path, recursive: bool) -> ToolResult:
        if not src.exists():
            return ToolResult(
                success=False,
                error=f"Source not found: {src.relative_to(self.sandbox_root)}",
            )

        if src.is_dir():
            if recursive:
                shutil.copytree(src, dst)
            else:
                return ToolResult(
                    success=False, error="Source is a directory. Use recursive=true"
                )
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

        return ToolResult(
            success=True,
            result={
                "source": str(src.relative_to(self.sandbox_root)),
                "destination": str(dst.relative_to(self.sandbox_root)),
                "message": "Copied successfully",
            },
        )

    def _move_path(self, src: Path, dst: Path) -> ToolResult:
        if not src.exists():
            return ToolResult(
                success=False,
                error=f"Source not found: {src.relative_to(self.sandbox_root)}",
            )

        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))

        return ToolResult(
            success=True,
            result={
                "source": str(src.relative_to(self.sandbox_root)),
                "destination": str(dst.relative_to(self.sandbox_root)),
                "message": "Moved successfully",
            },
        )

    def _make_dir(self, path: Path, recursive: bool) -> ToolResult:
        if path.exists():
            return ToolResult(
                success=False,
                error=f"Path already exists: {path.relative_to(self.sandbox_root)}",
            )

        if recursive:
            path.mkdir(parents=True, exist_ok=True)
        else:
            path.mkdir(parents=False, exist_ok=False)

        return ToolResult(
            success=True,
            result={
                "path": str(path.relative_to(self.sandbox_root)),
                "message": "Directory created",
            },
        )


@tool(
    name="file_ops",
    description="Perform file operations (read, write, list, delete, exists, copy, move, mkdir) within a sandboxed directory.",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter(
            name="operation",
            type=str,
            description="Operation: read, write, list, delete, exists, copy, move, mkdir",
            required=True,
        ),
        ToolParameter(
            name="path",
            type=str,
            description="Relative path within sandbox",
            required=True,
        ),
        ToolParameter(
            name="content",
            type=str,
            description="Content for write",
            required=False,
            default="",
        ),
        ToolParameter(
            name="destination",
            type=str,
            description="Destination for copy/move",
            required=False,
            default="",
        ),
        ToolParameter(
            name="recursive",
            type=bool,
            description="Recursive for directories",
            required=False,
            default=False,
        ),
    ],
)
def file_ops_func(
    operation: str,
    path: str,
    content: str = "",
    destination: str = "",
    recursive: bool = False,
) -> dict:
    """Function-based file operations for decorator registration."""
    tool_instance = FileOperationsTool()
    result = tool_instance.execute(
        operation=operation,
        path=path,
        content=content,
        destination=destination,
        recursive=recursive,
    )
    if result.success:
        return result.result
    raise FileOperationsError(result.error)


__all__ = ["FileOperationsError", "FileOperationsTool", "file_ops_func"]
