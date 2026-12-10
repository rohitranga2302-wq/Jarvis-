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
    # Ollama settings
    ollama_host: str = "127.0.0.1"
    ollama_port: int = 11434
    ollama_model: str = "qwen2.5:1.5b"
    ollama_timeout: int = 120
    ollama_temperature: float = 0.7
    ollama_max_tokens: int = 300

    # Database
    db_path: str = "memory/jarvis_memory.db"

    # Voice settings
    tts_pitch: float = 0.85
    tts_rate: float = 0.90
    stt_timeout: int = 10

    # Security
    session_timeout_minutes: int = 60
    max_auth_attempts: int = 3
    passphrase_min_words: int = 3

    # Paths
    passphrase_file: str = "security/owner.phrase"
    log_level: str = "INFO"

    @property
    def ollama_url(self) -> str:
        return f"http://{self.ollama_host}:{self.ollama_port}/v1/chat/completions"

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
            "JARVIS_DB_PATH": "db_path",
            "JARVIS_TTS_PITCH": ("tts_pitch", float),
            "JARVIS_TTS_RATE": ("tts_rate", float),
            "JARVIS_SESSION_TIMEOUT": ("session_timeout_minutes", int),
            "JARVIS_MAX_AUTH_ATTEMPTS": ("max_auth_attempts", int),
            "JARVIS_PASSPHRASE_FILE": "passphrase_file",
            "JARVIS_LOG_LEVEL": "log_level",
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
