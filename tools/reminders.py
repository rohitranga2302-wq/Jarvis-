"""
Proactive reminder system with scheduling and notifications.
"""

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Optional
from tools.base import tool, ToolResult, Permission, ToolParameter


@dataclass
class Reminder:
    """A scheduled reminder."""

    id: str
    message: str
    trigger_time: datetime
    recurring: Optional[str] = None  # "daily", "weekly", "monthly"
    created_at: datetime = field(default_factory=datetime.now)
    active: bool = True
    last_triggered: Optional[datetime] = None


class ReminderManager:
    """Manages scheduled reminders with background thread."""

    def __init__(self):
        self.reminders: dict[str, Reminder] = {}
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Optional[Thread] = None

    def start(self):
        """Start the reminder background thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop the reminder background thread."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)

    def _run_loop(self):
        """Background loop checking for due reminders."""
        while self._running:
            now = datetime.now()
            with self._lock:
                for reminder in list(self.reminders.values()):
                    if not reminder.active:
                        continue
                    if now >= reminder.trigger_time:
                        self._trigger_reminder(reminder)
            time.sleep(10)  # Check every 10 seconds

    def _trigger_reminder(self, reminder: Reminder):
        """Trigger a reminder notification."""
        try:
            # Send notification via Termux
            import subprocess

            # Use reminder ID as string for --id parameter
            notification_id = f"jarvis_reminder_{reminder.id}"
            result = subprocess.run(
                [
                    "termux-notification",
                    "--title",
                    "Jarvis Reminder",
                    "--content",
                    reminder.message,
                    "--id",
                    notification_id,
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode != 0:
                print(
                    f"Warning: Notification failed for reminder {reminder.id}: {result.stderr}"
                )
        except Exception as e:
            print(f"Warning: Notification error for reminder {reminder.id}: {e}")

        reminder.last_triggered = datetime.now()

        # Handle recurring reminders
        if reminder.recurring == "daily":
            reminder.trigger_time += timedelta(days=1)
        elif reminder.recurring == "weekly":
            reminder.trigger_time += timedelta(weeks=1)
        elif reminder.recurring == "monthly":
            # Approximate monthly
            reminder.trigger_time += timedelta(days=30)
        else:
            # One-time reminder - deactivate
            reminder.active = False

    def add_reminder(
        self,
        message: str,
        trigger_time: datetime,
        recurring: Optional[str] = None,
        reminder_id: Optional[str] = None,
    ) -> str:
        """Add a new reminder."""
        import uuid

        rid = reminder_id or str(uuid.uuid4())[:8]
        reminder = Reminder(
            id=rid,
            message=message,
            trigger_time=trigger_time,
            recurring=recurring,
        )
        with self._lock:
            self.reminders[rid] = reminder
        return rid

    def remove_reminder(self, reminder_id: str) -> bool:
        """Remove a reminder by ID."""
        with self._lock:
            if reminder_id in self.reminders:
                del self.reminders[reminder_id]
                return True
        return False

    def get_reminder(self, reminder_id: str) -> Optional[Reminder]:
        """Get a reminder by ID."""
        with self._lock:
            return self.reminders.get(reminder_id)

    def list_reminders(self, active_only: bool = True) -> list[Reminder]:
        """List all reminders."""
        with self._lock:
            reminders = list(self.reminders.values())
            if active_only:
                reminders = [r for r in reminders if r.active]
            return sorted(reminders, key=lambda r: r.trigger_time)

    def clear_inactive(self) -> int:
        """Remove all inactive reminders."""
        with self._lock:
            inactive = [rid for rid, r in self.reminders.items() if not r.active]
            for rid in inactive:
                del self.reminders[rid]
            return len(inactive)


# Global reminder manager instance
_reminder_manager = ReminderManager()
_reminder_manager.start()


# Helper functions for parsing time expressions
def parse_time_expression(expr: str) -> Optional[datetime]:
    """Parse natural language time expressions."""
    expr = expr.lower().strip()
    now = datetime.now()

    # Handle "in X minutes/hours/days"
    import re

    match = re.match(r"in\s+(\d+)\s*(minute|min|hour|hr|day|week)s?", expr)
    if match:
        value = int(match.group(1))
        unit = match.group(2)
        if unit.startswith("min"):
            return now + timedelta(minutes=value)
        elif unit.startswith("hour") or unit == "hr":
            return now + timedelta(hours=value)
        elif unit.startswith("day"):
            return now + timedelta(days=value)
        elif unit.startswith("week"):
            return now + timedelta(weeks=value)

    # Handle "at HH:MM" or "at HH:MM AM/PM"
    match = re.match(r"at\s+(\d{1,2}):(\d{2})\s*(am|pm)?", expr)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2))
        ampm = match.group(3)
        if ampm == "pm" and hour != 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        return target

    # Handle "tomorrow at HH:MM" or "tomorrow at H am/pm"
    match = re.match(r"tomorrow\s+at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", expr)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2)) if match.group(2) else 0
        ampm = match.group(3)
        if ampm == "pm" and hour != 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        target = (now + timedelta(days=1)).replace(
            hour=hour, minute=minute, second=0, microsecond=0
        )
        return target

    return None


# Reminder tools
@tool(
    name="remind",
    description="Set a reminder (e.g., 'remind me in 10 minutes to take a break')",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("message", str, "Reminder message"),
        ToolParameter(
            "when",
            str,
            "When to remind (e.g., 'in 10 minutes', 'at 3:30 pm', 'tomorrow at 9am')",
        ),
        ToolParameter(
            "recurring",
            str,
            "Recurring: daily, weekly, monthly",
            required=False,
            default="",
        ),
    ],
)
def remind(message: str, when: str, recurring: str = "") -> ToolResult:
    """Set a reminder with natural language time."""
    trigger_time = parse_time_expression(when)
    if not trigger_time:
        return ToolResult(
            success=False,
            error="Could not parse time. Use formats like: 'in 10 minutes', 'at 3:30 pm', 'tomorrow at 9am'",
        )

    recur = recurring.lower().strip() if recurring else None
    if recur not in (None, "", "daily", "weekly", "monthly"):
        return ToolResult(
            success=False, error="Recurring must be: daily, weekly, or monthly"
        )

    reminder_id = _reminder_manager.add_reminder(
        message=message,
        trigger_time=trigger_time,
        recurring=recur,
    )

    return ToolResult(
        success=True,
        result=f"Reminder set for {trigger_time.strftime('%Y-%m-%d %H:%M')}: {message} (ID: {reminder_id})",
    )


@tool(
    name="reminders_list",
    description="List all active reminders",
    permission=Permission.OWNER,
)
def reminders_list() -> ToolResult:
    """List all active reminders."""
    reminders = _reminder_manager.list_reminders(active_only=True)
    if not reminders:
        return ToolResult(success=True, result="No active reminders")

    lines = ["Active reminders:"]
    for r in reminders:
        recur = f" (recurring: {r.recurring})" if r.recurring else ""
        lines.append(
            f"  [{r.id}] {r.trigger_time.strftime('%Y-%m-%d %H:%M')}: {r.message}{recur}"
        )

    return ToolResult(success=True, result="\n".join(lines))


@tool(
    name="reminder_cancel",
    description="Cancel a reminder by ID",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("reminder_id", str, "ID of reminder to cancel"),
    ],
)
def reminder_cancel(reminder_id: str) -> ToolResult:
    """Cancel a reminder."""
    if _reminder_manager.remove_reminder(reminder_id):
        return ToolResult(success=True, result=f"Reminder {reminder_id} cancelled")
    return ToolResult(success=False, error=f"Reminder {reminder_id} not found")


@tool(
    name="reminder_clear_done",
    description="Clear all completed (inactive) reminders",
    permission=Permission.OWNER,
)
def reminder_clear_done() -> ToolResult:
    """Clear all inactive reminders."""
    count = _reminder_manager.clear_inactive()
    return ToolResult(success=True, result=f"Cleared {count} completed reminders")


@tool(
    name="reminder_test",
    description="Test notification system",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter(
            "message",
            str,
            "Test message",
            required=False,
            default="Test reminder from Jarvis",
        ),
    ],
)
def reminder_test(message: str = "Test reminder from Jarvis") -> ToolResult:
    """Send a test notification."""
    try:
        import subprocess

        result = subprocess.run(
            [
                "termux-notification",
                "--title",
                "Jarvis Test",
                "--content",
                message,
                "--id",
                "jarvis_test_9999",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return ToolResult(success=True, result="Test notification sent")
        return ToolResult(success=False, error=result.stderr)
    except Exception as e:
        return ToolResult(success=False, error=str(e))
