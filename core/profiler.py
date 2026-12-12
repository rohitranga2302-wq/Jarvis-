#!/usr/bin/env python3
"""
Performance profiling and metrics for Jarvis.
"""

import time
import threading
from dataclasses import dataclass, field
from typing import Any, Optional
from collections import defaultdict
from contextlib import contextmanager
from config import DEFAULT_CONFIG


@dataclass
class ProfileEvent:
    name: str
    start_time: float
    end_time: float = 0
    duration: float = 0
    metadata: dict = field(default_factory=dict)
    success: bool = True
    error: str = ""


class Profiler:
    """Thread-safe profiler for measuring performance."""

    def __init__(self, enabled: bool = None):
        self.enabled = (
            enabled if enabled is not None else DEFAULT_CONFIG.profile_enabled
        )
        self._events: list[ProfileEvent] = []
        self._active: dict[str, ProfileEvent] = {}
        self._lock = threading.RLock()
        self._counters: dict[str, int] = defaultdict(int)
        self._timers: dict[str, list[float]] = defaultdict(list)

    @contextmanager
    def measure(self, name: str, **metadata):
        """Context manager for measuring execution time."""
        if not self.enabled:
            yield
            return

        event = ProfileEvent(
            name=name, start_time=time.perf_counter(), metadata=metadata
        )
        with self._lock:
            self._active[name] = event

        try:
            yield event
            event.success = True
        except Exception as e:
            event.success = False
            event.error = str(e)
            raise
        finally:
            event.end_time = time.perf_counter()
            event.duration = event.end_time - event.start_time
            with self._lock:
                self._events.append(event)
                self._active.pop(name, None)
                self._counters[name] += 1
                self._timers[name].append(event.duration)

    def increment(self, name: str, count: int = 1) -> None:
        """Increment a counter."""
        if not self.enabled:
            return
        with self._lock:
            self._counters[name] += count

    def timing(self, name: str, duration: float) -> None:
        """Record a timing manually."""
        if not self.enabled:
            return
        with self._lock:
            self._timers[name].append(duration)
            self._counters[name] += 1

    def get_stats(self) -> dict:
        """Get profiling statistics."""
        with self._lock:
            stats = {}
            for name, durations in self._timers.items():
                if durations:
                    stats[name] = {
                        "count": len(durations),
                        "total": sum(durations),
                        "avg": sum(durations) / len(durations),
                        "min": min(durations),
                        "max": max(durations),
                    }
            return {
                "events": len(self._events),
                "counters": dict(self._counters),
                "timers": stats,
            }

    def get_recent_events(self, limit: int = 50) -> list[dict]:
        """Get recent profile events."""
        with self._lock:
            recent = self._events[-limit:]
            return [
                {
                    "name": e.name,
                    "duration": round(e.duration * 1000, 2),  # ms
                    "success": e.success,
                    "error": e.error,
                    "metadata": e.metadata,
                }
                for e in recent
            ]

    def clear(self) -> None:
        """Clear all profiling data."""
        with self._lock:
            self._events.clear()
            self._counters.clear()
            self._timers.clear()


# Global profiler instance
_profiler: Optional[Profiler] = None


def get_profiler() -> Profiler:
    global _profiler
    if _profiler is None:
        _profiler = Profiler()
    return _profiler


def enable_profiling(enabled: bool = True) -> None:
    """Enable or disable profiling globally."""
    global _profiler
    if _profiler:
        _profiler.enabled = enabled


@contextmanager
def profile(name: str, **metadata):
    """Convenience context manager for profiling."""
    profiler = get_profiler()
    with profiler.measure(name, **metadata) as event:
        yield event


# Decorator for profiling functions
def profiled(name: str = None, **metadata):
    """Decorator to profile a function."""

    def decorator(func):
        profile_name = name or f"{func.__module__}.{func.__name__}"

        def wrapper(*args, **kwargs):
            with profile(profile_name, **metadata):
                return func(*args, **kwargs)

        async def async_wrapper(*args, **kwargs):
            with profile(profile_name, **metadata):
                return await func(*args, **kwargs)

        import inspect

        if inspect.iscoroutinefunction(func):
            return async_wrapper
        return wrapper

    return decorator
