"""
Example Jarvis Plugin: Weather & Time Utilities

This plugin demonstrates how to create custom tools for Jarvis.
Plugins are discovered from the plugins/ directory and can be loaded/unloaded dynamically.

To use this plugin:
1. Place this directory in the plugins/ directory
2. Run: plugin_load example_plugin
3. Use the new tools: weather, timezone, unix_time, calc
"""

from typing import Dict, Any, List
from datetime import datetime, timezone
import requests

from tools.base import Tool, ToolResult, ToolParameter, Permission, tool


# Plugin metadata (also in plugin.json)
PLUGIN_NAME = "example_plugin"
PLUGIN_VERSION = "1.0.0"
PLUGIN_DESCRIPTION = "Weather and time utilities plugin"
PLUGIN_AUTHOR = "Jarvis Team"


@tool(
    name="weather",
    description="Get current weather for a location using OpenWeatherMap API (requires API key).",
    permission=Permission.GUEST,
    parameters=[
        ToolParameter(
            name="location",
            type=str,
            description="City name or city,country code (e.g., 'London,UK')",
            required=True,
        ),
        ToolParameter(
            name="api_key",
            type=str,
            description="OpenWeatherMap API key (optional, can be set in config)",
            required=False,
            default="",
        ),
    ],
)
def weather_func(location: str, api_key: str = "") -> Dict[str, Any]:
    """Get current weather for a location."""
    # Try to get API key from config if not provided
    if not api_key:
        try:
            from config import config

            api_key = config.get("plugins", {}).get("weather_api_key", "")
        except Exception:
            pass

    if not api_key:
        return {
            "success": False,
            "error": "OpenWeatherMap API key required. Set in config or pass as parameter.",
        }

    try:
        url = "https://api.openweathermap.org/data/2.5/weather"
        params = {
            "q": location,
            "appid": api_key,
            "units": "metric",
        }
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()

        return {
            "success": True,
            "location": data.get("name", location),
            "temperature": data["main"]["temp"],
            "feels_like": data["main"]["feels_like"],
            "humidity": data["main"]["humidity"],
            "description": data["weather"][0]["description"],
            "wind_speed": data["wind"]["speed"],
        }
    except requests.RequestException as e:
        return {"success": False, "error": f"Weather API request failed: {e!s}"}
    except KeyError as e:
        return {"success": False, "error": f"Unexpected API response format: {e!s}"}
    except Exception as e:
        return {"success": False, "error": f"Weather lookup failed: {e!s}"}


@tool(
    name="timezone",
    description="Get current time for a timezone.",
    permission=Permission.GUEST,
    parameters=[
        ToolParameter(
            name="timezone_str",
            type=str,
            description="Timezone name (e.g., 'America/New_York', 'Europe/London', 'UTC')",
            required=True,
        ),
    ],
)
def timezone_func(timezone_str: str) -> Dict[str, Any]:
    """Get current time for a timezone."""
    try:
        import zoneinfo

        tz = zoneinfo.ZoneInfo(timezone_str)
        now = datetime.now(tz)

        return {
            "success": True,
            "timezone": timezone_str,
            "current_time": now.strftime("%Y-%m-%d %H:%M:%S %Z%z"),
            "iso_format": now.isoformat(),
        }
    except Exception as e:
        return {"success": False, "error": f"Invalid timezone or error: {e!s}"}


@tool(
    name="unix_time",
    description="Get current Unix timestamp or convert between formats.",
    permission=Permission.GUEST,
    parameters=[
        ToolParameter(
            name="action",
            type=str,
            description="Action: now, from_unix, to_unix",
            required=True,
        ),
        ToolParameter(
            name="value",
            type=str,
            description="Unix timestamp (for from_unix) or ISO datetime string (for to_unix)",
            required=False,
            default="",
        ),
    ],
)
def unix_time_func(action: str, value: str = "") -> Dict[str, Any]:
    """Unix time utilities."""
    try:
        if action == "now":
            now = datetime.now(timezone.utc)
            return {
                "success": True,
                "unix_timestamp": int(now.timestamp()),
                "iso_format": now.isoformat(),
                "readable": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
            }

        elif action == "from_unix":
            if not value:
                return {
                    "success": False,
                    "error": "Unix timestamp required for from_unix",
                }
            ts = int(value)
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            return {
                "success": True,
                "unix_timestamp": ts,
                "iso_format": dt.isoformat(),
                "readable": dt.strftime("%Y-%m-%d %H:%M:%S UTC"),
            }

        elif action == "to_unix":
            if not value:
                return {
                    "success": False,
                    "error": "ISO datetime string required for to_unix",
                }
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return {
                "success": True,
                "unix_timestamp": int(dt.timestamp()),
                "iso_format": dt.isoformat(),
                "readable": dt.strftime("%Y-%m-%d %H:%M:%S %Z"),
            }

        else:
            return {
                "success": False,
                "error": f"Unknown action: {action}. Use: now, from_unix, to_unix",
            }

    except ValueError as e:
        return {"success": False, "error": f"Invalid value format: {e!s}"}
    except Exception as e:
        return {"success": False, "error": f"Unix time operation failed: {e!s}"}


# Class-based tool example (alternative to @tool decorator)
class CalculatorTool(Tool):
    """Simple calculator tool demonstrating class-based approach."""

    name = "calc"
    description = "Basic calculator: add, subtract, multiply, divide"
    permission = Permission.GUEST

    def __init__(self):
        self.parameters = [
            ToolParameter(
                name="operation",
                type=str,
                description="Operation: add, sub, mul, div",
                required=True,
            ),
            ToolParameter(
                name="a", type=float, description="First number", required=True
            ),
            ToolParameter(
                name="b", type=float, description="Second number", required=True
            ),
        ]

    def execute(self, **kwargs) -> ToolResult:
        try:
            operation = kwargs["operation"]
            a = kwargs["a"]
            b = kwargs["b"]

            if operation == "add":
                result = a + b
            elif operation == "sub":
                result = a - b
            elif operation == "mul":
                result = a * b
            elif operation == "div":
                if b == 0:
                    return ToolResult(success=False, error="Division by zero")
                result = a / b
            else:
                return ToolResult(
                    success=False, error=f"Unknown operation: {operation}"
                )

            return ToolResult(
                success=True,
                result={"operation": operation, "a": a, "b": b, "result": result},
            )

        except Exception as e:
            return ToolResult(success=False, error=f"Calculation failed: {e!s}")


# Export tools for plugin loader
# Get the FunctionTool objects created by @tool decorator
from tools.base import tool as tool_decorator
import sys

# The @tool decorator registers functions in the global registry, but we need
# to explicitly add them to TOOLS list for the plugin system to pick them up.
# We can access them from the global registry after module load.
TOOLS = [
    CalculatorTool(),
]


# Plugin entry point - called when plugin is loaded
def register():
    """Entry point for plugin system."""
    # Import registry to access tools registered by @tool decorator
    from tools import registry

    # Get the FunctionTool objects for our decorated functions
    for tool_name in ["weather", "timezone", "unix_time"]:
        func_tool = registry.get(tool_name)
        if func_tool:
            TOOLS.append(func_tool)


def register():
    """Entry point for plugin system."""
    # This function is called when the plugin is loaded
    # Tools are already registered via @tool decorator and TOOLS list
    pass
