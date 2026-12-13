"""
Code execution tool with sandboxed Python environment.
"""

import sys
import io
import contextlib
import traceback
import signal
import multiprocessing
from typing import Dict, Any, Optional
from .base import Tool, ToolResult, ToolParameter, Permission, tool
from config import DEFAULT_CONFIG


class CodeExecutionError(Exception):
    """Exception raised when code execution fails."""

    pass


# Builtins allowed in sandbox
ALLOWED_BUILTINS = {
    "abs",
    "all",
    "any",
    "ascii",
    "bin",
    "bool",
    "bytearray",
    "bytes",
    "chr",
    "complex",
    "dict",
    "divmod",
    "enumerate",
    "filter",
    "float",
    "format",
    "frozenset",
    "hash",
    "hex",
    "int",
    "isinstance",
    "issubclass",
    "iter",
    "len",
    "list",
    "map",
    "max",
    "min",
    "oct",
    "ord",
    "pow",
    "print",
    "range",
    "repr",
    "reversed",
    "round",
    "set",
    "slice",
    "sorted",
    "str",
    "sum",
    "tuple",
    "type",
    "zip",
}

# Modules allowed for import
ALLOWED_MODULES = {
    "math",
    "random",
    "datetime",
    "decimal",
    "fractions",
    "statistics",
    "itertools",
    "functools",
    "collections",
    "string",
    "textwrap",
    "json",
    "re",
    "hashlib",
    "base64",
    "urllib.parse",
    "html",
}


class SandboxedExecutor:
    """Execute Python code in a restricted environment."""

    def __init__(self, timeout: int = 5, max_output_size: int = 10000):
        self.timeout = timeout
        self.max_output_size = max_output_size

    def _create_safe_globals(self) -> Dict[str, Any]:
        """Create a restricted globals dictionary."""
        # In Python 3.14+, __builtins__ is a dict, not a module
        builtins_dict = (
            __builtins__ if isinstance(__builtins__, dict) else __builtins__.__dict__
        )
        safe_builtins = {
            name: builtins_dict[name]
            for name in ALLOWED_BUILTINS
            if name in builtins_dict
        }
        safe_builtins["__import__"] = self._restricted_import

        return {
            "__builtins__": safe_builtins,
            "__name__": "__sandbox__",
            "__doc__": None,
        }

    def _restricted_import(self, name: str, *args, **kwargs):
        """Restricted import function."""
        if name in ALLOWED_MODULES:
            return __import__(name, *args, **kwargs)
        # Allow submodules of allowed modules
        for allowed in ALLOWED_MODULES:
            if name.startswith(allowed + "."):
                return __import__(name, *args, **kwargs)
        raise ImportError(f"Import not allowed: {name}")

    def execute(self, code: str) -> Dict[str, Any]:
        """Execute code and return result."""
        # Capture stdout/stderr
        stdout_capture = io.StringIO()
        stderr_capture = io.StringIO()

        safe_globals = self._create_safe_globals()
        local_vars = {}

        try:
            with (
                contextlib.redirect_stdout(stdout_capture),
                contextlib.redirect_stderr(stderr_capture),
            ):
                exec(code, safe_globals, local_vars)

            stdout = stdout_capture.getvalue()
            stderr = stderr_capture.getvalue()

            # Truncate output if too large
            if len(stdout) > self.max_output_size:
                stdout = stdout[: self.max_output_size] + "\n... (output truncated)"
            if len(stderr) > self.max_output_size:
                stderr = stderr[: self.max_output_size] + "\n... (output truncated)"

            return {
                "success": True,
                "stdout": stdout,
                "stderr": stderr,
                "variables": {
                    k: v
                    for k, v in local_vars.items()
                    if not k.startswith("_") and not callable(v)
                },
            }

        except Exception as e:
            return {
                "success": False,
                "stdout": stdout_capture.getvalue(),
                "stderr": stderr_capture.getvalue(),
                "error": f"{type(e).__name__}: {e!s}",
                "traceback": traceback.format_exc(),
            }


# For CPU-intensive tasks, use process-based isolation
def _execute_in_process(code: str, timeout: int, result_queue: multiprocessing.Queue):
    """Execute code in a separate process."""
    executor = SandboxedExecutor(timeout=timeout)
    result = executor.execute(code)
    result_queue.put(result)


class CodeExecutionTool(Tool):
    """Execute Python code in a sandboxed environment."""

    name = "code_exec"
    description = "Execute Python code in a sandboxed environment with restricted imports and builtins."
    permission = Permission.OWNER  # Require owner permission for code execution

    def __init__(self):
        self.executor = SandboxedExecutor()
        self.parameters = [
            ToolParameter(
                name="code",
                type=str,
                description="Python code to execute",
                required=True,
            ),
            ToolParameter(
                name="timeout",
                type=int,
                description="Execution timeout in seconds (default: 5, max: 30)",
                required=False,
                default=5,
            ),
            ToolParameter(
                name="use_process",
                type=bool,
                description="Run in separate process for isolation (default: false)",
                required=False,
                default=False,
            ),
        ]

    def execute(self, **kwargs) -> ToolResult:
        try:
            error = self.validate_params(kwargs)
            if error:
                return ToolResult(success=False, error=error)

            # Check if code execution is enabled
            if not getattr(DEFAULT_CONFIG, "code_exec_enabled", False):
                return ToolResult(
                    success=False,
                    error="Code execution is disabled. Enable with code_exec_enabled=true in config.",
                )

            code = kwargs["code"]
            timeout = min(kwargs.get("timeout", 5), 30)
            use_process = kwargs.get("use_process", False)

            if use_process:
                result = self._execute_in_process(code, timeout)
            else:
                result = self.executor.execute(code)

            if result["success"]:
                return ToolResult(success=True, result=result)
            else:
                return ToolResult(
                    success=False,
                    error=result.get("error", "Execution failed"),
                    result={
                        "stdout": result.get("stdout", ""),
                        "stderr": result.get("stderr", ""),
                        "traceback": result.get("traceback", ""),
                    },
                )

        except Exception as e:
            return ToolResult(success=False, error=f"Code execution failed: {e!s}")

    def _execute_in_process(self, code: str, timeout: int) -> Dict[str, Any]:
        """Execute code in a separate process with timeout."""
        result_queue: multiprocessing.Queue = multiprocessing.Queue()
        process = multiprocessing.Process(
            target=_execute_in_process,
            args=(code, timeout, result_queue),
        )

        process.start()
        process.join(timeout=timeout + 1)

        if process.is_alive():
            process.terminate()
            process.join(timeout=2)
            return {
                "success": False,
                "stdout": "",
                "stderr": "",
                "error": f"Execution timed out after {timeout} seconds",
                "traceback": "",
            }

        try:
            return result_queue.get_nowait()
        except Exception:
            return {
                "success": False,
                "stdout": "",
                "stderr": "",
                "error": "Failed to retrieve result from subprocess",
                "traceback": "",
            }


@tool(
    name="code_exec",
    description="Execute Python code in a sandboxed environment with restricted imports and builtins (disabled by default).",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter(
            name="code", type=str, description="Python code to execute", required=True
        ),
        ToolParameter(
            name="timeout",
            type=int,
            description="Timeout in seconds (default: 5, max: 30)",
            required=False,
            default=5,
        ),
        ToolParameter(
            name="use_process",
            type=bool,
            description="Run in separate process for isolation (default: false)",
            required=False,
            default=False,
        ),
    ],
)
def code_exec_func(
    code: str, timeout: int = 5, use_process: bool = False
) -> Dict[str, Any]:
    """Function-based code execution for decorator registration."""
    tool_instance = CodeExecutionTool()
    result = tool_instance.execute(code=code, timeout=timeout, use_process=use_process)
    if result.success:
        return result.result
    raise CodeExecutionError(result.error)


__all__ = [
    "CodeExecutionError",
    "CodeExecutionTool",
    "code_exec_func",
    "SandboxedExecutor",
]
