"""
Android sensor integration tools via Termux:API.
"""

import subprocess
import json
from typing import Dict, Any, List
from .base import Tool, ToolResult, ToolParameter, Permission, tool


class SensorError(Exception):
    """Exception raised when sensor operation fails."""

    pass


def run_termux_cmd(cmd: List[str]) -> Dict[str, Any]:
    """Run a Termux:API command and return parsed JSON result."""
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if result.returncode != 0:
            return {
                "success": False,
                "error": result.stderr.strip() or "Command failed",
            }
        try:
            return {
                "success": True,
                "data": json.loads(result.stdout) if result.stdout.strip() else {},
            }
        except json.JSONDecodeError:
            return {"success": True, "data": {"raw": result.stdout.strip()}}
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "Command timed out"}
    except FileNotFoundError:
        return {"success": False, "error": "Termux:API not installed"}
    except Exception as e:
        return {"success": False, "error": str(e)}


class SensorTool(Tool):
    """Android sensor tools via Termux:API."""

    name = "sensor"
    description = "Access Android sensors (accelerometer, gyroscope, light, proximity, GPS, etc.) via Termux:API."
    permission = Permission.OWNER

    def __init__(self):
        self.parameters = [
            ToolParameter(
                name="sensor",
                type=str,
                description="Sensor type: accelerometer, gyroscope, light, proximity, gravity, magnetic, orientation, gps, battery, wifi, cellular",
                required=True,
            ),
            ToolParameter(
                name="action",
                type=str,
                description="Action: read, start, stop, list",
                required=False,
                default="read",
            ),
            ToolParameter(
                name="duration",
                type=int,
                description="Duration in seconds for continuous reading (default: 1)",
                required=False,
                default=1,
            ),
        ]

    def execute(self, **kwargs) -> ToolResult:
        try:
            error = self.validate_params(kwargs)
            if error:
                return ToolResult(success=False, error=error)

            sensor = kwargs["sensor"].lower()
            action = kwargs.get("action", "read").lower()
            duration = kwargs.get("duration", 1)

            if action == "list":
                return self._list_sensors()

            # Map sensor names to Termux commands
            sensor_map = {
                "accelerometer": ["termux-sensor", "-s", "accelerometer"],
                "gyroscope": ["termux-sensor", "-s", "gyroscope"],
                "light": ["termux-sensor", "-s", "light"],
                "proximity": ["termux-sensor", "-s", "proximity"],
                "gravity": ["termux-sensor", "-s", "gravity"],
                "magnetic": ["termux-sensor", "-s", "magnetic"],
                "orientation": ["termux-sensor", "-s", "orientation"],
                "gps": ["termux-location"],
                "battery": ["termux-battery-status"],
                "wifi": ["termux-wifi-scaninfo"],
                "cellular": ["termux-telephony-cellinfo"],
            }

            if sensor not in sensor_map:
                return ToolResult(
                    success=False,
                    error=f"Unknown sensor: {sensor}. Available: {', '.join(sensor_map.keys())}",
                )

            cmd = sensor_map[sensor]
            if sensor != "gps" and action == "read":
                cmd.extend(["-n", str(duration)])

            result = run_termux_cmd(cmd)

            if result["success"]:
                return ToolResult(
                    success=True,
                    result={
                        "sensor": sensor,
                        "action": action,
                        "data": result["data"],
                    },
                )
            else:
                return ToolResult(success=False, error=result["error"])

        except Exception as e:
            return ToolResult(success=False, error=f"Sensor operation failed: {e!s}")

    def _list_sensors(self) -> ToolResult:
        """List available sensors."""
        result = run_termux_cmd(["termux-sensor", "-l"])
        if result["success"]:
            return ToolResult(
                success=True,
                result={"sensors": result["data"]},
            )
        else:
            # Fallback list
            return ToolResult(
                success=True,
                result={
                    "sensors": [
                        "accelerometer",
                        "gyroscope",
                        "light",
                        "proximity",
                        "gravity",
                        "magnetic",
                        "orientation",
                        "gps",
                        "battery",
                        "wifi",
                        "cellular",
                    ]
                },
            )


class ContactsTool(Tool):
    """Access Android contacts via Termux:API."""

    name = "contacts"
    description = "Read and search Android contacts via Termux:API."
    permission = Permission.OWNER  # Contacts are sensitive

    def __init__(self):
        self.parameters = [
            ToolParameter(
                name="action",
                type=str,
                description="Action: list, search, get",
                required=True,
            ),
            ToolParameter(
                name="query",
                type=str,
                description="Search query (for search action)",
                required=False,
                default="",
            ),
            ToolParameter(
                name="contact_id",
                type=str,
                description="Contact ID (for get action)",
                required=False,
                default="",
            ),
            ToolParameter(
                name="limit",
                type=int,
                description="Maximum results (default: 50)",
                required=False,
                default=50,
            ),
        ]

    def execute(self, **kwargs) -> ToolResult:
        try:
            error = self.validate_params(kwargs)
            if error:
                return ToolResult(success=False, error=error)

            action = kwargs["action"].lower()
            query = kwargs.get("query", "")
            contact_id = kwargs.get("contact_id", "")
            limit = kwargs.get("limit", 50)

            if action == "list":
                result = run_termux_cmd(["termux-contact-list"])
            elif action == "search":
                if not query:
                    return ToolResult(success=False, error="Query required for search")
                result = run_termux_cmd(["termux-contact-list", "-q", query])
            elif action == "get":
                if not contact_id:
                    return ToolResult(
                        success=False, error="Contact ID required for get"
                    )
                # termux-contact-get doesn't exist in Termux:API
                # Search by ID using termux-contact-list with query
                result = run_termux_cmd(["termux-contact-list", "-q", contact_id])
            else:
                return ToolResult(success=False, error=f"Unknown action: {action}")

            if result["success"]:
                data = result["data"]
                if isinstance(data, list):
                    data = data[:limit]
                return ToolResult(
                    success=True,
                    result={
                        "action": action,
                        "contacts": data,
                        "count": len(data) if isinstance(data, list) else 1,
                    },
                )
            else:
                return ToolResult(success=False, error=result["error"])

        except Exception as e:
            return ToolResult(success=False, error=f"Contacts operation failed: {e!s}")


class SMSTool(Tool):
    """Send and read SMS via Termux:API."""

    name = "sms"
    description = "Send and read SMS messages via Termux:API."
    permission = Permission.OWNER  # SMS is sensitive

    def __init__(self):
        self.parameters = [
            ToolParameter(
                name="action",
                type=str,
                description="Action: send, list, inbox, sent",
                required=True,
            ),
            ToolParameter(
                name="number",
                type=str,
                description="Phone number (for send action)",
                required=False,
                default="",
            ),
            ToolParameter(
                name="message",
                type=str,
                description="Message text (for send action)",
                required=False,
                default="",
            ),
            ToolParameter(
                name="limit",
                type=int,
                description="Maximum messages to retrieve (default: 20)",
                required=False,
                default=20,
            ),
        ]

    def execute(self, **kwargs) -> ToolResult:
        try:
            error = self.validate_params(kwargs)
            if error:
                return ToolResult(success=False, error=error)

            action = kwargs["action"].lower()
            number = kwargs.get("number", "")
            message = kwargs.get("message", "")
            limit = kwargs.get("limit", 20)

            if action == "send":
                if not number or not message:
                    return ToolResult(
                        success=False, error="Number and message required for send"
                    )
                result = run_termux_cmd(
                    ["termux-sms-send", "-n", number, "-b", message]
                )
            elif action in ("list", "inbox"):
                result = run_termux_cmd(["termux-sms-list", "-l", str(limit)])
            elif action == "sent":
                result = run_termux_cmd(
                    ["termux-sms-list", "-l", str(limit), "-t", "sent"]
                )
            else:
                return ToolResult(success=False, error=f"Unknown action: {action}")

            if result["success"]:
                data = result["data"]
                if isinstance(data, list):
                    data = data[:limit]
                return ToolResult(
                    success=True,
                    result={
                        "action": action,
                        "messages": data,
                        "count": len(data) if isinstance(data, list) else 1,
                    },
                )
            else:
                return ToolResult(success=False, error=result["error"])

        except Exception as e:
            return ToolResult(success=False, error=f"SMS operation failed: {e!s}")


class CalendarTool(Tool):
    """Access Android calendar via content provider (Termux:API doesn't have calendar command)."""

    name = "calendar"
    description = "Read Android calendar events via content provider."
    permission = Permission.OWNER  # Calendar is sensitive

    def __init__(self):
        self.parameters = [
            ToolParameter(
                name="action",
                type=str,
                description="Action: list, today, upcoming",
                required=True,
            ),
            ToolParameter(
                name="days",
                type=int,
                description="Days ahead for upcoming (default: 7)",
                required=False,
                default=7,
            ),
            ToolParameter(
                name="limit",
                type=int,
                description="Maximum events (default: 50)",
                required=False,
                default=50,
            ),
        ]

    def execute(self, **kwargs) -> ToolResult:
        try:
            error = self.validate_params(kwargs)
            if error:
                return ToolResult(success=False, error=error)

            action = kwargs["action"].lower()
            days = kwargs.get("days", 7)
            limit = kwargs.get("limit", 50)

            # Use content query to access calendar provider
            # CalendarContract.Events content URI
            base_cmd = [
                "content",
                "query",
                "--uri",
                "content://com.android.calendar/events",
            ]

            if action == "list":
                cmd = base_cmd + [
                    "--projection",
                    "title,dtstart,dtend,description,eventLocation",
                ]
            elif action == "today":
                from datetime import datetime, timedelta

                today_start = int(
                    datetime.now()
                    .replace(hour=0, minute=0, second=0, microsecond=0)
                    .timestamp()
                    * 1000
                )
                today_end = int(
                    (datetime.now() + timedelta(days=1))
                    .replace(hour=0, minute=0, second=0, microsecond=0)
                    .timestamp()
                    * 1000
                )
                cmd = base_cmd + [
                    "--projection",
                    "title,dtstart,dtend,description,eventLocation",
                    "--where",
                    f"dtstart >= {today_start} AND dtstart < {today_end}",
                ]
            elif action == "upcoming":
                from datetime import datetime, timedelta

                now = int(datetime.now().timestamp() * 1000)
                future = int((datetime.now() + timedelta(days=days)).timestamp() * 1000)
                cmd = base_cmd + [
                    "--projection",
                    "title,dtstart,dtend,description,eventLocation",
                    "--where",
                    f"dtstart >= {now} AND dtstart < {future}",
                ]
            else:
                return ToolResult(success=False, error=f"Unknown action: {action}")

            result = run_termux_cmd(cmd)

            if result["success"]:
                data = result["data"]
                if isinstance(data, list):
                    data = data[:limit]
                return ToolResult(
                    success=True,
                    result={
                        "action": action,
                        "events": data,
                        "count": len(data) if isinstance(data, list) else 1,
                    },
                )
            else:
                return ToolResult(success=False, error=result["error"])

        except Exception as e:
            return ToolResult(success=False, error=f"Calendar operation failed: {e!s}")


class MediaTool(Tool):
    """Control Android media playback via Termux:API."""

    name = "media"
    description = (
        "Control media playback (play, pause, next, previous, volume) via Termux:API."
    )
    permission = Permission.GUEST

    def __init__(self):
        self.parameters = [
            ToolParameter(
                name="action",
                type=str,
                description="Action: play, pause, next, previous, stop, volume, info",
                required=True,
            ),
            ToolParameter(
                name="level",
                type=int,
                description="Volume level 0-100 (for volume action)",
                required=False,
                default=50,
            ),
        ]

    def execute(self, **kwargs) -> ToolResult:
        try:
            error = self.validate_params(kwargs)
            if error:
                return ToolResult(success=False, error=error)

            action = kwargs["action"].lower()
            level = kwargs.get("level", 50)

            action_map = {
                "play": ["termux-media-player", "play"],
                "pause": ["termux-media-player", "pause"],
                "next": ["termux-media-player", "next"],
                "previous": ["termux-media-player", "previous"],
                "stop": ["termux-media-player", "stop"],
                "volume": ["termux-volume", "music", str(level)],
                "info": ["termux-media-player", "info"],
            }

            if action not in action_map:
                return ToolResult(success=False, error=f"Unknown action: {action}")

            result = run_termux_cmd(action_map[action])

            if result["success"]:
                return ToolResult(
                    success=True,
                    result={"action": action, "data": result["data"]},
                )
            else:
                return ToolResult(success=False, error=result["error"])

        except Exception as e:
            return ToolResult(success=False, error=f"Media operation failed: {e!s}")


# Function tools for decorator registration
@tool(
    name="sensor",
    description="Access Android sensors via Termux:API.",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter(
            name="sensor", type=str, description="Sensor type", required=True
        ),
        ToolParameter(
            name="action",
            type=str,
            description="Action: read, start, stop, list",
            required=False,
            default="read",
        ),
        ToolParameter(
            name="duration",
            type=int,
            description="Duration in seconds",
            required=False,
            default=1,
        ),
    ],
)
def sensor_func(sensor: str, action: str = "read", duration: int = 1) -> Dict[str, Any]:
    tool_instance = SensorTool()
    result = tool_instance.execute(sensor=sensor, action=action, duration=duration)
    if result.success:
        return result.result
    raise SensorError(result.error)


@tool(
    name="contacts",
    description="Read and search Android contacts via Termux:API.",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter(
            name="action",
            type=str,
            description="Action: list, search, get",
            required=True,
        ),
        ToolParameter(
            name="query",
            type=str,
            description="Search query",
            required=False,
            default="",
        ),
        ToolParameter(
            name="contact_id",
            type=str,
            description="Contact ID",
            required=False,
            default="",
        ),
        ToolParameter(
            name="limit",
            type=int,
            description="Max results",
            required=False,
            default=50,
        ),
    ],
)
def contacts_func(
    action: str, query: str = "", contact_id: str = "", limit: int = 50
) -> Dict[str, Any]:
    tool_instance = ContactsTool()
    result = tool_instance.execute(
        action=action, query=query, contact_id=contact_id, limit=limit
    )
    if result.success:
        return result.result
    raise SensorError(result.error)


@tool(
    name="sms",
    description="Send and read SMS messages via Termux:API.",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter(
            name="action",
            type=str,
            description="Action: send, list, inbox, sent",
            required=True,
        ),
        ToolParameter(
            name="number",
            type=str,
            description="Phone number",
            required=False,
            default="",
        ),
        ToolParameter(
            name="message",
            type=str,
            description="Message text",
            required=False,
            default="",
        ),
        ToolParameter(
            name="limit",
            type=int,
            description="Max messages",
            required=False,
            default=20,
        ),
    ],
)
def sms_func(
    action: str, number: str = "", message: str = "", limit: int = 20
) -> Dict[str, Any]:
    tool_instance = SMSTool()
    result = tool_instance.execute(
        action=action, number=number, message=message, limit=limit
    )
    if result.success:
        return result.result
    raise SensorError(result.error)


@tool(
    name="calendar",
    description="Read Android calendar events via Termux:API.",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter(
            name="action",
            type=str,
            description="Action: list, today, upcoming",
            required=True,
        ),
        ToolParameter(
            name="days", type=int, description="Days ahead", required=False, default=7
        ),
        ToolParameter(
            name="limit", type=int, description="Max events", required=False, default=50
        ),
    ],
)
def calendar_func(action: str, days: int = 7, limit: int = 50) -> Dict[str, Any]:
    tool_instance = CalendarTool()
    result = tool_instance.execute(action=action, days=days, limit=limit)
    if result.success:
        return result.result
    raise SensorError(result.error)


@tool(
    name="media",
    description="Control media playback via Termux:API.",
    permission=Permission.GUEST,
    parameters=[
        ToolParameter(
            name="action",
            type=str,
            description="Action: play, pause, next, previous, stop, volume, info",
            required=True,
        ),
        ToolParameter(
            name="level",
            type=int,
            description="Volume level 0-100",
            required=False,
            default=50,
        ),
    ],
)
def media_func(action: str, level: int = 50) -> Dict[str, Any]:
    tool_instance = MediaTool()
    result = tool_instance.execute(action=action, level=level)
    if result.success:
        return result.result
    raise SensorError(result.error)


__all__ = [
    "SensorError",
    "SensorTool",
    "sensor_func",
    "ContactsTool",
    "contacts_func",
    "SMSTool",
    "sms_func",
    "CalendarTool",
    "calendar_func",
    "MediaTool",
    "media_func",
]
