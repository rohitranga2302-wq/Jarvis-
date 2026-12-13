"""
System tools for basic operations.
"""

import subprocess
import json
import threading
import time
from datetime import datetime
from tools.base import tool, ToolResult, Permission, ToolParameter
from config import DEFAULT_CONFIG


# Global state for battery-aware operations
_battery_state = {"percentage": 100, "last_update": 0, "lock": threading.Lock()}
_reduce_polling = False


def _get_battery_level_cached() -> int:
    """Get battery level with caching to avoid frequent Termux calls."""
    global _battery_state
    now = time.time()
    with _battery_state["lock"]:
        if now - _battery_state["last_update"] > 60:  # Cache for 60 seconds
            try:
                result = subprocess.run(
                    ["termux-battery-status"], capture_output=True, text=True, timeout=5
                )
                data = json.loads(result.stdout)
                _battery_state["percentage"] = data.get("percentage", 100)
                _battery_state["last_update"] = now
            except:
                pass
        return _battery_state["percentage"]


@tool(name="get_time", description="Get current time", permission=Permission.GUEST)
def get_time() -> ToolResult:
    """Get current time."""
    now = datetime.now()
    return ToolResult(success=True, result=now.strftime("%I:%M %p"))


@tool(name="get_date", description="Get current date", permission=Permission.GUEST)
def get_date() -> ToolResult:
    """Get current date."""
    now = datetime.now()
    return ToolResult(success=True, result=now.strftime("%A, %B %d, %Y"))


@tool(
    name="run_shell_command",
    description="Run a safe shell command (owner only, disabled by default)",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("command", str, "Command to execute"),
        ToolParameter("timeout", int, "Timeout in seconds", required=False, default=30),
        ToolParameter(
            "confirm",
            bool,
            "Confirm execution (required)",
            required=False,
            default=False,
        ),
    ],
)
def run_shell_command(
    command: str, timeout: int = 30, confirm: bool = False
) -> ToolResult:
    """Run a shell command with safety checks."""
    # Check if shell execution is enabled
    if not getattr(DEFAULT_CONFIG, "run_shell_enabled", False):
        return ToolResult(
            success=False,
            error="Shell command execution is disabled. Enable with run_shell_enabled=true in config.",
        )

    # Require explicit confirmation
    if not confirm:
        return ToolResult(
            success=False,
            error="Shell command execution requires confirmation. Set confirm=true.",
        )

    # Basic safety - deny dangerous commands
    dangerous = [
        "rm -rf",
        "mkfs",
        "dd if=",
        "> /dev/",
        "chmod 777",
        "chown root",
        "sudo ",
        "su ",
        "passwd",
        "useradd",
        "userdel",
        "usermod",
        "chmod +s",
        "chown root:",
        "mount ",
        "umount ",
        "fdisk",
        "parted",
        "mkfs.",
        "mkswap",
        "swapon",
        "swapoff",
        "iptables",
        "ufw ",
        "firewall",
        "systemctl",
        "service ",
        "crontab",
        "at ",
        "ssh ",
        "scp ",
        "rsync ",
        "nc ",
        "netcat",
        "nmap",
        "tcpdump",
        "wireshark",
        "strace",
        "ltrace",
        "gdb",
        "ptrace",
        "/proc/",
        "/sys/",
        "/dev/mem",
        "/dev/kmem",
        "echo 1 > /proc/",
        "echo 0 > /proc/",
        "echo c > /proc/",
    ]
    cmd_lower = command.lower()
    for danger in dangerous:
        if danger in cmd_lower:
            return ToolResult(
                success=False, error=f"Dangerous command blocked: {danger}"
            )

    try:
        result = subprocess.run(
            command, shell=True, capture_output=True, text=True, timeout=timeout
        )
        return ToolResult(
            success=result.returncode == 0,
            result=result.stdout if result.returncode == 0 else result.stderr,
            error=result.stderr if result.returncode != 0 else None,
        )
    except subprocess.TimeoutExpired:
        return ToolResult(success=False, error=f"Command timed out after {timeout}s")
    except Exception as e:
        return ToolResult(success=False, error=str(e))


@tool(
    name="get_battery_level",
    description="Get battery level (cached, guest access)",
    permission=Permission.GUEST,
)
def get_battery_level() -> ToolResult:
    """Get battery level with caching."""
    level = _get_battery_level_cached()
    return ToolResult(success=True, result={"percentage": level})


@tool(
    name="battery_saver",
    description="Enable/disable battery saver mode (reduces polling, background tasks)",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("enabled", bool, "Enable battery saver", required=True),
        ToolParameter(
            "threshold", int, "Battery threshold %", required=False, default=20
        ),
    ],
)
def battery_saver(enabled: bool, threshold: int = 20) -> ToolResult:
    """Enable or disable battery saver mode."""
    global _reduce_polling
    _reduce_polling = enabled

    config = DEFAULT_CONFIG
    config.low_battery_threshold = threshold
    config.battery_aware = enabled
    config.reduce_polling_on_battery = enabled

    # Save config
    config.save()

    return ToolResult(
        success=True,
        result={
            "battery_saver": enabled,
            "threshold": threshold,
            "message": f"Battery saver {'enabled' if enabled else 'disabled'}",
        },
    )


@tool(
    name="reduce_polling",
    description="Reduce background polling frequency (called by voice loop)",
    permission=Permission.SYSTEM,
    parameters=[
        ToolParameter("enabled", bool, "Enable reduced polling", required=True),
    ],
)
def reduce_polling(enabled: bool) -> ToolResult:
    """Reduce background polling frequency."""
    global _reduce_polling
    _reduce_polling = enabled

    return ToolResult(success=True, result={"reduced_polling": enabled})


@tool(
    name="system_status",
    description="Get detailed system status including battery, memory, performance",
    permission=Permission.GUEST,
)
def system_status() -> ToolResult:
    """Get comprehensive system status."""
    battery = _get_battery_level_cached()

    # Get memory info
    try:
        with open("/proc/meminfo", "r") as f:
            meminfo = f.read()
        mem_total = (
            int([l for l in meminfo.split("\n") if "MemTotal" in l][0].split()[1])
            // 1024
        )
        mem_available = (
            int([l for l in meminfo.split("\n") if "MemAvailable" in l][0].split()[1])
            // 1024
        )
        mem_used = mem_total - mem_available
    except:
        mem_total = mem_used = mem_available = 0

    return ToolResult(
        success=True,
        result={
            "battery_percentage": battery,
            "battery_saver_active": _reduce_polling,
            "memory_total_mb": mem_total,
            "memory_used_mb": mem_used,
            "memory_available_mb": mem_available,
            "memory_usage_percent": round(mem_used / mem_total * 100, 1)
            if mem_total
            else 0,
        },
    )


def is_reduced_polling() -> bool:
    """Check if reduced polling is enabled."""
    return _reduce_polling
