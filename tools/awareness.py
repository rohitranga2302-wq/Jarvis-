"""
Proactive AI Awareness System
Detects patterns (humming, repeated phrases, routines) and suggests actions.
Integrates with audio analysis, sensors, and memory.
"""

import time
import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Callable, Any
from enum import Enum


class AwarenessLevel(Enum):
    PASSIVE = "passive"  # Only observes, no suggestions
    REACTIVE = "reactive"  # Responds to explicit triggers
    PROACTIVE = "proactive"  # Suggests actions based on patterns
    ANTICIPATORY = "anticipatory"  # Predicts needs before asked


@dataclass
class PatternObservation:
    """An observed user pattern."""

    pattern_type: str
    description: str
    confidence: float
    count: int
    first_seen: float
    last_seen: float
    context: Dict[str, Any] = field(default_factory=dict)
    suggested_actions: List[str] = field(default_factory=list)


@dataclass
class ProactiveSuggestion:
    """A proactive suggestion to the user."""

    id: str
    trigger: str
    message: str
    actions: List[Dict[str, Any]]  # [{tool: "...", params: {...}}]
    priority: int  # 1=high, 2=medium, 3=low
    timestamp: float
    expires_at: float = 0
    dismissed: bool = False


class AwarenessEngine:
    """
    Proactive awareness engine that:
    1. Monitors audio patterns (humming, repeated phrases)
    2. Tracks sensor patterns (location, time, battery)
    3. Learns user routines
    4. Generates contextual suggestions
    """

    def __init__(self, config=None, assistant=None):
        self.config = config
        self.assistant = assistant
        self.enabled = True
        self.awareness_level = AwarenessLevel.PROACTIVE

        # Pattern storage
        self.observations: Dict[str, PatternObservation] = {}
        self.suggestions: List[ProactiveSuggestion] = []
        self.suggestion_history: deque = deque(maxlen=100)

        # Callbacks
        self.on_suggestion: Optional[Callable[[ProactiveSuggestion], None]] = None

        # Timing
        self.last_check = time.time()
        self.check_interval = 60  # seconds

        # Routine learning
        self.time_patterns: Dict[str, List[float]] = {}  # action -> [timestamps]
        self.location_patterns: Dict[str, List[str]] = {}  # location -> [actions]

        # Battery awareness
        self.low_battery_mode = False

    def start(self):
        """Start awareness monitoring."""
        self.enabled = True
        # Audio analyzer integration would go here
        # self._start_audio_monitoring()

    def stop(self):
        """Stop awareness monitoring."""
        self.enabled = False

    def register_audio_pattern(self, pattern_type: str, features, count: int):
        """Register pattern detected by audio analyzer."""
        if not self.enabled:
            return

        now = time.time()
        key = f"audio_{pattern_type}"

        if key not in self.observations:
            self.observations[key] = PatternObservation(
                pattern_type=pattern_type,
                description=self._describe_audio_pattern(pattern_type),
                confidence=0.5,
                count=0,
                first_seen=now,
                last_seen=now,
            )

        obs = self.observations[key]
        obs.count = count
        obs.last_seen = now
        obs.confidence = min(0.9, 0.3 + (count * 0.1))

        # Generate suggestion if threshold met
        threshold = (
            getattr(self.config, "humming_detection_threshold", 3) if self.config else 3
        )
        cooldown = (
            getattr(self.config, "pattern_cooldown_seconds", 300)
            if self.config
            else 300
        )

        # Track last notification time per pattern
        if not hasattr(self, "_last_audio_notification"):
            self._last_audio_notification = {}

        last_notify = self._last_audio_notification.get(key, 0)
        if count >= threshold and (now - last_notify) > cooldown:
            self._generate_audio_suggestion(pattern_type, obs)
            self._last_audio_notification[key] = now

    def _describe_audio_pattern(self, pattern_type: str) -> str:
        descriptions = {
            "humming": "User humming a tune",
            "repeated_audio": "Repeated audio pattern detected",
            "repeated_phrase": "Repeated phrase detected",
        }
        return descriptions.get(pattern_type, f"Audio pattern: {pattern_type}")

    def _generate_audio_suggestion(self, pattern_type: str, obs: PatternObservation):
        """Generate suggestion based on audio pattern."""
        if pattern_type == "humming":
            suggestion = ProactiveSuggestion(
                id=f"suggest_music_{int(time.time())}",
                trigger="humming_detected",
                message="I noticed you're humming a tune. Want me to identify the song or play it?",
                actions=[
                    {
                        "tool": "web_search",
                        "params": {
                            "query": "identify song from humming",
                            "max_results": 3,
                        },
                    },
                    {"tool": "media", "params": {"action": "play"}},
                ],
                priority=2,
                timestamp=time.time(),
                expires_at=time.time() + 300,
            )
            self._add_suggestion(suggestion)

        elif pattern_type == "repeated_phrase":
            suggestion = ProactiveSuggestion(
                id=f"suggest_reminder_{int(time.time())}",
                trigger="repeated_phrase",
                message="You've mentioned that a few times. Want me to set a reminder?",
                actions=[
                    {
                        "tool": "remind",
                        "params": {
                            "message": "User repeated phrase",
                            "when": "in 5 minutes",
                        },
                    },
                ],
                priority=2,
                timestamp=time.time(),
                expires_at=time.time() + 300,
            )
            self._add_suggestion(suggestion)

    def register_user_action(self, action: str, context: Dict[str, Any] = None):
        """Register a user action for routine learning."""
        if not self.enabled:
            return

        now = time.time()
        context = context or {}

        # Track time patterns
        hour = time.localtime(now).tm_hour
        time_key = f"{action}_at_{hour}"
        if time_key not in self.time_patterns:
            self.time_patterns[time_key] = []
        self.time_patterns[time_key].append(now)

        # Keep only recent (last 30 days)
        cutoff = now - (30 * 24 * 3600)
        self.time_patterns[time_key] = [
            t for t in self.time_patterns[time_key] if t > cutoff
        ]

        # Check for routine suggestions
        self._check_routine_suggestions(action, hour, context)

    def _check_routine_suggestions(self, action: str, hour: int, context: Dict):
        """Check if current action matches learned routine."""
        # Simple routine: if user does X at hour H consistently, suggest it
        time_key = f"{action}_at_{hour}"
        timestamps = self.time_patterns.get(time_key, [])

        if len(timestamps) >= 3:  # At least 3 times
            # Check if it's been a while since last time
            last_time = max(timestamps) if timestamps else 0
            if time.time() - last_time > 12 * 3600:  # 12 hours
                suggestion = ProactiveSuggestion(
                    id=f"routine_{action}_{hour}_{int(time.time())}",
                    trigger="routine_pattern",
                    message=f"You usually {action} around this time. Want me to help?",
                    actions=[
                        {
                            "tool": "web_search",
                            "params": {"query": f"how to {action}", "max_results": 2},
                        }
                    ],
                    priority=3,
                    timestamp=time.time(),
                    expires_at=time.time() + 3600,
                )
                self._add_suggestion(suggestion)

    def register_sensor_data(self, sensor_type: str, data: Dict[str, Any]):
        """Register sensor data for context awareness."""
        if not self.enabled:
            return

        now = time.time()

        # Battery awareness
        if sensor_type == "battery":
            level = data.get("percentage", 100)
            threshold = (
                getattr(self.config, "low_battery_threshold", 20) if self.config else 20
            )
            critical = (
                getattr(self.config, "critical_battery_threshold", 10)
                if self.config
                else 10
            )

            if level <= critical and not self.low_battery_mode:
                self.low_battery_mode = True
                self._add_suggestion(
                    ProactiveSuggestion(
                        id=f"critical_battery_{int(time.time())}",
                        trigger="critical_battery",
                        message=f"Battery critically low ({level}%). Enabling power saving mode.",
                        actions=[
                            {"tool": "system", "params": {"action": "reduce_polling"}},
                        ],
                        priority=1,
                        timestamp=now,
                    )
                )
            elif level <= threshold and not self.low_battery_mode:
                self.low_battery_mode = True
                self._add_suggestion(
                    ProactiveSuggestion(
                        id=f"low_battery_{int(time.time())}",
                        trigger="low_battery",
                        message=f"Battery low ({level}%). Want me to reduce background activity?",
                        actions=[
                            {"tool": "system", "params": {"action": "reduce_polling"}},
                        ],
                        priority=2,
                        timestamp=now,
                    )
                )
            elif level > threshold and self.low_battery_mode:
                self.low_battery_mode = False
                self._add_suggestion(
                    ProactiveSuggestion(
                        id=f"battery_ok_{int(time.time())}",
                        trigger="battery_recovered",
                        message=f"Battery recovered ({level}%). Resuming normal operation.",
                        actions=[],
                        priority=3,
                        timestamp=now,
                    )
                )

        # Location patterns (GPS)
        elif sensor_type == "gps":
            lat = data.get("latitude")
            lon = data.get("longitude")
            if lat and lon:
                # Simple location clustering (round to ~100m)
                loc_key = f"{round(lat, 3)},{round(lon, 3)}"
                if loc_key not in self.location_patterns:
                    self.location_patterns[loc_key] = []
                self.location_patterns[loc_key].append(time.strftime("%H:%M"))

    def _add_suggestion(self, suggestion: ProactiveSuggestion):
        """Add suggestion and notify callback."""
        # Check for duplicates
        for existing in self.suggestions:
            if existing.trigger == suggestion.trigger and not existing.dismissed:
                if time.time() - existing.timestamp < 300:  # 5 min duplicate protection
                    return

        self.suggestions.append(suggestion)
        self.suggestion_history.append(suggestion)

        if self.on_suggestion:
            self.on_suggestion(suggestion)

    def get_pending_suggestions(self) -> List[ProactiveSuggestion]:
        """Get non-dismissed, non-expired suggestions."""
        now = time.time()
        return [
            s
            for s in self.suggestions
            if not s.dismissed and (s.expires_at == 0 or s.expires_at > now)
        ]

    def dismiss_suggestion(self, suggestion_id: str) -> bool:
        """Dismiss a suggestion."""
        for s in self.suggestions:
            if s.id == suggestion_id:
                s.dismissed = True
                return True
        return False

    def execute_suggestion_action(self, suggestion_id: str, action_index: int) -> bool:
        """Execute a suggested action via assistant."""
        suggestion = next((s for s in self.suggestions if s.id == suggestion_id), None)
        if not suggestion or action_index >= len(suggestion.actions):
            return False

        action = suggestion.actions[action_index]
        tool_name = action.get("tool")
        params = action.get("params", {})

        if self.assistant and tool_name:
            try:
                # Execute via assistant's tool system
                result = self.assistant.execute_tool(tool_name, **params)
                return result.success
            except Exception as e:
                print(f"Failed to execute suggestion action: {e}")

        return False

    def get_stats(self) -> Dict:
        """Get awareness engine stats."""
        return {
            "enabled": self.enabled,
            "awareness_level": self.awareness_level.value,
            "observations": len(self.observations),
            "pending_suggestions": len(self.get_pending_suggestions()),
            "low_battery_mode": self.low_battery_mode,
            "time_patterns_learned": len(self.time_patterns),
            "location_patterns_learned": len(self.location_patterns),
        }


# Global instance
_engine: Optional[AwarenessEngine] = None


def get_awareness_engine(config=None, assistant=None) -> AwarenessEngine:
    """Get or create global awareness engine."""
    global _engine
    if _engine is None:
        _engine = AwarenessEngine(config, assistant)
    return _engine


def start_awareness(config=None, assistant=None):
    """Start global awareness engine."""
    get_awareness_engine(config, assistant).start()


def stop_awareness():
    """Stop global awareness engine."""
    global _engine
    if _engine:
        _engine.stop()


if __name__ == "__main__":
    engine = AwarenessEngine()
    engine.start()
    print("Awareness engine started")
    print("Stats:", engine.get_stats())
