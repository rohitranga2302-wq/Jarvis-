"""
Android-specific tools using Termux:API.
"""

import subprocess
import json
from tools.base import tool, ToolResult, Permission, ToolParameter


@tool(
    name="open_app",
    description="Open an Android application by package name",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter(
            "package", str, "Package name of the app to open (e.g., com.android.chrome)"
        ),
    ],
)
def open_app(package: str) -> ToolResult:
    """Open an Android app using am start."""
    try:
        # Use am start to launch app by package name
        result = subprocess.run(
            ["am", "start", "-n", f"{package}/.MainActivity"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            return ToolResult(success=True, result=f"Opened {package}")
        # Try alternative: just the package name
        result = subprocess.run(
            ["am", "start", "-p", package],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            return ToolResult(success=True, result=f"Opened {package}")
        return ToolResult(success=False, error=result.stderr)
    except subprocess.TimeoutExpired:
        return ToolResult(success=False, error="Timeout opening app")
    except Exception as e:
        return ToolResult(success=False, error=str(e))


@tool(
    name="get_battery_level",
    description="Get current battery level and status",
    permission=Permission.GUEST,
)
def get_battery_level() -> ToolResult:
    """Get battery information."""
    try:
        result = subprocess.run(
            ["termux-battery-status"], capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            data = json.loads(result.stdout)
            return ToolResult(success=True, result=data)
        return ToolResult(success=False, error=result.stderr)
    except Exception as e:
        return ToolResult(success=False, error=str(e))


@tool(
    name="get_wifi_status",
    description="Get WiFi connection status and info",
    permission=Permission.GUEST,
)
def get_wifi_status() -> ToolResult:
    """Get WiFi status."""
    try:
        result = subprocess.run(
            ["termux-wifi-connectioninfo"], capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            data = json.loads(result.stdout)
            return ToolResult(success=True, result=data)
        return ToolResult(success=False, error=result.stderr)
    except Exception as e:
        return ToolResult(success=False, error=str(e))


@tool(
    name="send_notification",
    description="Send a local notification",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("title", str, "Notification title"),
        ToolParameter("content", str, "Notification content"),
        ToolParameter("id", int, "Notification ID", required=False, default=1),
    ],
)
def send_notification(title: str, content: str, id: int = 1) -> ToolResult:
    """Send a notification."""
    try:
        result = subprocess.run(
            [
                "termux-notification",
                "--title",
                title,
                "--content",
                content,
                "--id",
                str(id),
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return ToolResult(success=True, result=f"Notification sent: {title}")
        return ToolResult(success=False, error=result.stderr)
    except Exception as e:
        return ToolResult(success=False, error=str(e))


@tool(
    name="vibrate",
    description="Vibrate the device",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter(
            "duration",
            int,
            "Vibration duration in milliseconds",
            required=False,
            default=500,
        ),
    ],
)
def vibrate(duration: int = 500) -> ToolResult:
    """Vibrate device."""
    try:
        result = subprocess.run(
            ["termux-vibrate", "-d", str(duration)],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return ToolResult(success=True, result=f"Vibrated for {duration}ms")
        return ToolResult(success=False, error=result.stderr)
    except Exception as e:
        return ToolResult(success=False, error=str(e))


@tool(
    name="toast",
    description="Show a toast message",
    permission=Permission.GUEST,
    parameters=[
        ToolParameter("message", str, "Toast message"),
        ToolParameter(
            "duration", str, "Duration: short or long", required=False, default="short"
        ),
    ],
)
def toast(message: str, duration: str = "short") -> ToolResult:
    """Show toast message."""
    try:
        flag = "-l" if duration == "long" else "-s"
        result = subprocess.run(
            ["termux-toast", flag, message], capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            return ToolResult(success=True, result=f"Toast shown: {message}")
        return ToolResult(success=False, error=result.stderr)
    except Exception as e:
        return ToolResult(success=False, error=str(e))
