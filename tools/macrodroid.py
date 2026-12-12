"""
MacroDroid integration tools for Android automation.
"""

import subprocess
from typing import Optional
from tools.base import tool, ToolResult, Permission, ToolParameter


@tool(
    name="macrodroid_trigger",
    description="Trigger a MacroDroid macro by name",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("macro_name", str, "Name of the macro to trigger"),
        ToolParameter(
            "variables",
            dict,
            "Optional variables to pass to the macro",
            required=False,
            default={},
        ),
    ],
)
def macrodroid_trigger(macro_name: str, variables: Optional[dict] = None) -> ToolResult:
    """Trigger a MacroDroid macro via intent."""
    if variables is None:
        variables = {}
    try:
        # Build intent extras
        extras = []
        for key, value in variables.items():
            extras.extend(["--es", key, str(value)])

        cmd = [
            "am",
            "broadcast",
            "-a",
            "com.arlosoft.macrodroid.action.TRIGGER_MACRO",
            "--es",
            "macro_name",
            macro_name,
            *extras,
        ]
        result = subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            return ToolResult(success=True, result=f"Triggered macro: {macro_name}")
        return ToolResult(success=False, error=result.stderr)
    except subprocess.TimeoutExpired:
        return ToolResult(success=False, error="Timeout triggering macro")
    except OSError as e:
        return ToolResult(success=False, error=str(e))


@tool(
    name="macrodroid_list",
    description="List available MacroDroid macros (requires MacroDroid to be running)",
    permission=Permission.OWNER,
)
def macrodroid_list() -> ToolResult:
    """List MacroDroid macros by querying the app."""
    try:
        # Query MacroDroid content provider for macros
        result = subprocess.run(
            [
                "content",
                "query",
                "--uri",
                "content://com.arlosoft.macrodroid.macros/macros",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            return ToolResult(success=True, result=result.stdout)
        return ToolResult(success=False, error=result.stderr)
    except OSError as e:
        return ToolResult(success=False, error=str(e))


@tool(
    name="macrodroid_get_state",
    description="Get the state (enabled/disabled) of a MacroDroid macro",
    permission=Permission.GUEST,
    parameters=[
        ToolParameter("macro_name", str, "Name of the macro to check"),
    ],
)
def macrodroid_get_state(macro_name: str) -> ToolResult:
    """Get macro state."""
    try:
        result = subprocess.run(
            [
                "content",
                "query",
                "--uri",
                "content://com.arlosoft.macrodroid.macros/macros",
                "--where",
                f"name='{macro_name}'",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0 and result.stdout.strip():
            return ToolResult(success=True, result=result.stdout.strip())
        return ToolResult(success=False, error="Macro not found or no output")
    except OSError as e:
        return ToolResult(success=False, error=str(e))


@tool(
    name="macrodroid_set_state",
    description="Enable or disable a MacroDroid macro",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("macro_name", str, "Name of the macro"),
        ToolParameter("enabled", bool, "True to enable, False to disable"),
    ],
)
def macrodroid_set_state(macro_name: str, enabled: bool) -> ToolResult:
    """Set macro enabled state."""
    try:
        result = subprocess.run(
            [
                "am",
                "broadcast",
                "-a",
                "com.arlosoft.macrodroid.action.SET_MACRO_ENABLED",
                "--es",
                "macro_name",
                macro_name,
                "--ez",
                "enabled",
                str(enabled).lower(),
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            return ToolResult(
                success=True,
                result=f"Macro '{macro_name}' {'enabled' if enabled else 'disabled'}",
            )
        return ToolResult(success=False, error=result.stderr)
    except OSError as e:
        return ToolResult(success=False, error=str(e))
