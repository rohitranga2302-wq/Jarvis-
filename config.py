#!/usr/bin/env python3
"""
Jarvis Configuration Management
Supports environment variables and config file.
"""

import os
import json
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class Config:
    # Ollama settings - optimized for Snapdragon 695 (low RAM)
    ollama_host: str = "127.0.0.1"
    ollama_port: int = 11434
    ollama_model: str = "qwen3.5:2b-q4_K_M"  # Small model for 6-8GB RAM
    ollama_timeout: int = 60  # Reduced timeout
    ollama_temperature: float = 0.7
    ollama_max_tokens: int = 200  # Shorter responses = faster
    ollama_stream: bool = True
    ollama_num_ctx: int = 1024  # Reduced context window
    ollama_num_predict: int = 128  # Reduced prediction tokens
    ollama_num_gpu: int = 0  # CPU only on phone
    ollama_num_thread: int = 2  # Limit threads to save battery

    # Database
    db_path: str = "memory/jarvis_memory.db"

    # Voice settings - optimized for continuous listening
    tts_pitch: float = 0.85
    tts_rate: float = 0.90
    stt_timeout: int = 5  # Shorter timeout
    wake_word_sensitivity: float = 0.5  # Lower = less false positives
    continuous_listening: bool = True
    listening_interval: float = 2.0  # Seconds between STT checks

    # Security
    session_timeout_minutes: int = 60
    max_auth_attempts: int = 3
    passphrase_min_words: int = 3

    # Paths
    passphrase_file: str = "security/owner.phrase"
    log_level: str = "WARNING"  # Reduce logging overhead

    # Performance - battery optimized
    enable_cache: bool = True
    cache_ttl_seconds: int = 600  # Longer cache = fewer LLM calls
    max_cache_size: int = 500  # Smaller cache = less RAM
    parallel_tools: bool = False  # Sequential = less CPU spike
    max_parallel_tools: int = 1
    profile_enabled: bool = False

    # Battery awareness
    battery_aware: bool = True
    low_battery_threshold: int = 20  # Percent
    critical_battery_threshold: int = 10  # Percent
    pause_on_low_battery: bool = True
    reduce_polling_on_battery: bool = True

    # Pattern detection (humming, repeated phrases)
    pattern_detection_enabled: bool = True
    humming_detection_threshold: int = 3  # Times heard before asking
    phrase_repetition_threshold: int = 3
    pattern_cooldown_seconds: int = 300  # 5 min cooldown

    # Sensor polling intervals (seconds) - longer = less battery
    sensor_poll_interval: int = 300  # 5 min for battery/wifi
    gps_poll_interval: int = 600  # 10 min for GPS
    contacts_sync_interval: int = 3600  # 1 hour

    # API server (on-demand)
    api_enabled: bool = False
    api_host: str = "0.0.0.0"
    api_port: int = 8080

    # Code execution (disabled by default for security)
    code_exec_enabled: bool = False

    # Shell command execution (disabled by default for security)
    run_shell_enabled: bool = False

    @property
    def ollama_url(self) -> str:
        return f"http://{self.ollama_host}:{self.ollama_port}/api/chat"

    @classmethod
    def load(cls, config_path: Optional[str] = None) -> "Config":
        """Load config from file, env vars, then defaults."""
        config = cls()

        # 1. Load from config file if provided
        if config_path:
            path = Path(config_path)
        else:
            path = Path(__file__).parent / "jarvis_config.json"

        if path.exists():
            with open(path) as f:
                file_config = json.load(f)
                for key, value in file_config.items():
                    if hasattr(config, key):
                        setattr(config, key, value)

        # 2. Override with environment variables
        env_mapping = {
            "JARVIS_OLLAMA_HOST": "ollama_host",
            "JARVIS_OLLAMA_PORT": ("ollama_port", int),
            "JARVIS_OLLAMA_MODEL": "ollama_model",
            "JARVIS_OLLAMA_TIMEOUT": ("ollama_timeout", int),
            "JARVIS_OLLAMA_TEMPERATURE": ("ollama_temperature", float),
            "JARVIS_OLLAMA_MAX_TOKENS": ("ollama_max_tokens", int),
            "JARVIS_OLLAMA_STREAM": ("ollama_stream", lambda x: x.lower() == "true"),
            "JARVIS_OLLAMA_NUM_CTX": ("ollama_num_ctx", int),
            "JARVIS_OLLAMA_NUM_PREDICT": ("ollama_num_predict", int),
            "JARVIS_OLLAMA_NUM_GPU": ("ollama_num_gpu", int),
            "JARVIS_OLLAMA_NUM_THREAD": ("ollama_num_thread", int),
            "JARVIS_DB_PATH": "db_path",
            "JARVIS_TTS_PITCH": ("tts_pitch", float),
            "JARVIS_TTS_RATE": ("tts_rate", float),
            "JARVIS_STT_TIMEOUT": ("stt_timeout", int),
            "JARVIS_WAKE_SENSITIVITY": ("wake_word_sensitivity", float),
            "JARVIS_CONTINUOUS_LISTENING": (
                "continuous_listening",
                lambda x: x.lower() == "true",
            ),
            "JARVIS_LISTENING_INTERVAL": ("listening_interval", float),
            "JARVIS_SESSION_TIMEOUT": ("session_timeout_minutes", int),
            "JARVIS_MAX_AUTH_ATTEMPTS": ("max_auth_attempts", int),
            "JARVIS_PASSPHRASE_FILE": "passphrase_file",
            "JARVIS_LOG_LEVEL": "log_level",
            "JARVIS_ENABLE_CACHE": ("enable_cache", lambda x: x.lower() == "true"),
            "JARVIS_CACHE_TTL": ("cache_ttl_seconds", int),
            "JARVIS_MAX_CACHE_SIZE": ("max_cache_size", int),
            "JARVIS_PARALLEL_TOOLS": ("parallel_tools", lambda x: x.lower() == "true"),
            "JARVIS_MAX_PARALLEL_TOOLS": ("max_parallel_tools", int),
            "JARVIS_PROFILE_ENABLED": (
                "profile_enabled",
                lambda x: x.lower() == "true",
            ),
            "JARVIS_BATTERY_AWARE": ("battery_aware", lambda x: x.lower() == "true"),
            "JARVIS_LOW_BATTERY_THRESHOLD": ("low_battery_threshold", int),
            "JARVIS_CRITICAL_BATTERY_THRESHOLD": ("critical_battery_threshold", int),
            "JARVIS_PAUSE_ON_LOW_BATTERY": (
                "pause_on_low_battery",
                lambda x: x.lower() == "true",
            ),
            "JARVIS_REDUCE_POLLING_ON_BATTERY": (
                "reduce_polling_on_battery",
                lambda x: x.lower() == "true",
            ),
            "JARVIS_PATTERN_DETECTION": (
                "pattern_detection_enabled",
                lambda x: x.lower() == "true",
            ),
            "JARVIS_HUMMING_THRESHOLD": ("humming_detection_threshold", int),
            "JARVIS_PHRASE_THRESHOLD": ("phrase_repetition_threshold", int),
            "JARVIS_PATTERN_COOLDOWN": ("pattern_cooldown_seconds", int),
            "JARVIS_SENSOR_POLL_INTERVAL": ("sensor_poll_interval", int),
            "JARVIS_GPS_POLL_INTERVAL": ("gps_poll_interval", int),
            "JARVIS_CONTACTS_SYNC_INTERVAL": ("contacts_sync_interval", int),
            "JARVIS_API_ENABLED": ("api_enabled", lambda x: x.lower() == "true"),
            "JARVIS_API_HOST": "api_host",
            "JARVIS_API_PORT": ("api_port", int),
            "JARVIS_CODE_EXEC_ENABLED": (
                "code_exec_enabled",
                lambda x: x.lower() == "true",
            ),
            "JARVIS_RUN_SHELL_ENABLED": (
                "run_shell_enabled",
                lambda x: x.lower() == "true",
            ),
        }

        for env_var, attr in env_mapping.items():
            value = os.environ.get(env_var)
            if value is not None:
                if isinstance(attr, tuple):
                    attr_name, converter = attr
                    setattr(config, attr_name, converter(value))
                else:
                    setattr(config, attr, value)

        return config

    def save(self, config_path: Optional[str] = None) -> None:
        """Save current config to file."""
        if config_path:
            path = Path(config_path)
        else:
            path = Path(__file__).parent / "jarvis_config.json"

        with open(path, "w") as f:
            json.dump(asdict(self), f, indent=2)

    def ensure_directories(self) -> None:
        """Create necessary directories."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        Path(self.passphrase_file).parent.mkdir(parents=True, exist_ok=True)


DEFAULT_CONFIG = Config()
