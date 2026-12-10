"""
Device Registry for Jarvis Multi-Device Mesh
Handles device discovery, registration, and status synchronization via Syncthing.
"""

import json
import os
import time
import uuid
from dataclasses import dataclass, asdict, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Any
import threading
import logging

logger = logging.getLogger(__name__)


class DeviceRole(Enum):
    PRIMARY = "primary"
    SECONDARY = "secondary"


class DeviceStatus(Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    SYNCING = "syncing"
    ERROR = "error"


@dataclass
class DeviceInfo:
    device_id: str
    name: str
    role: DeviceRole
    status: DeviceStatus = DeviceStatus.OFFLINE
    last_seen: float = field(default_factory=time.time)
    tailscale_ip: Optional[str] = None
    ollama_models: List[str] = field(default_factory=list)
    battery_level: Optional[int] = None
    is_charging: bool = False
    capabilities: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        d = asdict(self)
        d["role"] = self.role.value
        d["status"] = self.status.value
        d["last_seen_iso"] = datetime.fromtimestamp(self.last_seen).isoformat()
        return d

    @classmethod
    def from_dict(cls, data: Dict) -> "DeviceInfo":
        data = data.copy()
        data["role"] = DeviceRole(data["role"])
        data["status"] = DeviceStatus(data["status"])
        data.pop("last_seen_iso", None)
        return cls(**data)


class DeviceRegistry:
    """Manages device registry with Syncthing-backed persistence."""

    def __init__(self, sync_dir: str, device_id: str, role: DeviceRole):
        self.sync_dir = Path(sync_dir)
        self.registry_file = self.sync_dir / "device_registry.json"
        self.device_id = device_id
        self.role = role
        self._lock = threading.RLock()
        self._devices: Dict[str, DeviceInfo] = {}
        self._load()

    def _load(self):
        """Load registry from Syncthing-synced file."""
        with self._lock:
            if self.registry_file.exists():
                try:
                    with open(self.registry_file, "r") as f:
                        data = json.load(f)
                    self._devices = {
                        k: DeviceInfo.from_dict(v) for k, v in data.items()
                    }
                    logger.info(f"Loaded {len(self._devices)} devices from registry")
                except Exception as e:
                    logger.error(f"Failed to load device registry: {e}")
                    self._devices = {}
            else:
                self._devices = {}

    def _save(self):
        """Save registry to Syncthing-synced file."""
        with self._lock:
            try:
                self.sync_dir.mkdir(parents=True, exist_ok=True)
                data = {k: v.to_dict() for k, v in self._devices.items()}
                with open(self.registry_file, "w") as f:
                    json.dump(data, f, indent=2)
            except Exception as e:
                logger.error(f"Failed to save device registry: {e}")

    def register_self(
        self,
        name: str,
        tailscale_ip: Optional[str] = None,
        ollama_models: Optional[List[str]] = None,
        capabilities: Optional[Dict] = None,
    ) -> DeviceInfo:
        """Register this device in the registry."""
        with self._lock:
            device = DeviceInfo(
                device_id=self.device_id,
                name=name,
                role=self.role,
                status=DeviceStatus.ONLINE,
                tailscale_ip=tailscale_ip,
                ollama_models=ollama_models or [],
                capabilities=capabilities or {},
            )
            self._devices[self.device_id] = device
            self._save()
            logger.info(f"Registered self as {name} ({self.role.value})")
            return device

    def update_self(self, **kwargs):
        """Update this device's info."""
        with self._lock:
            if self.device_id in self._devices:
                device = self._devices[self.device_id]
                for key, value in kwargs.items():
                    if hasattr(device, key):
                        setattr(device, key, value)
                device.last_seen = time.time()
                device.status = DeviceStatus.ONLINE
                self._save()

    def heartbeat(self, battery_level: Optional[int] = None, is_charging: bool = False):
        """Update heartbeat with battery status."""
        self.update_self(battery_level=battery_level, is_charging=is_charging)

    def get_device(self, device_id: str) -> Optional[DeviceInfo]:
        """Get device by ID."""
        with self._lock:
            return self._devices.get(device_id)

    def get_all_devices(self) -> List[DeviceInfo]:
        """Get all registered devices."""
        with self._lock:
            return list(self._devices.values())

    def get_online_devices(self) -> List[DeviceInfo]:
        """Get devices seen recently (within 5 minutes)."""
        with self._lock:
            now = time.time()
            return [
                d
                for d in self._devices.values()
                if now - d.last_seen < 300 and d.status == DeviceStatus.ONLINE
            ]

    def get_primary_device(self) -> Optional[DeviceInfo]:
        """Get the primary device (should be only one)."""
        with self._lock:
            for d in self._devices.values():
                if d.role == DeviceRole.PRIMARY:
                    return d
            return None

    def get_secondary_devices(self) -> List[DeviceInfo]:
        """Get all secondary devices."""
        with self._lock:
            return [d for d in self._devices.values() if d.role == DeviceRole.SECONDARY]

    def update_device(self, device_id: str, **kwargs) -> bool:
        """Update a device's info (called when receiving sync updates)."""
        with self._lock:
            if device_id in self._devices:
                device = self._devices[device_id]
                for key, value in kwargs.items():
                    if hasattr(device, key):
                        setattr(device, key, value)
                device.last_seen = time.time()
                self._save()
                return True
            return False

    def mark_offline(self, device_id: str):
        """Mark a device as offline."""
        with self._lock:
            if device_id in self._devices:
                self._devices[device_id].status = DeviceStatus.OFFLINE
                self._save()

    def cleanup_stale(self, max_age_seconds: int = 3600):
        """Remove devices not seen for max_age_seconds."""
        with self._lock:
            now = time.time()
            stale = [
                k
                for k, v in self._devices.items()
                if now - v.last_seen > max_age_seconds
            ]
            for k in stale:
                del self._devices[k]
            if stale:
                self._save()
                logger.info(f"Cleaned up {len(stale)} stale devices")

    def get_llm_routing_target(self, prefer_local: bool = True) -> Optional[DeviceInfo]:
        """
        Determine where to route LLM requests.
        Primary runs heavy models; secondaries use tiny model or fallback to primary.
        """
        with self._lock:
            primary = self.get_primary_device()

            if self.role == DeviceRole.PRIMARY:
                return None  # Run locally

            # Secondary device
            if prefer_local and "qwen2.5:0.5b" in (
                self._devices.get(
                    self.device_id, DeviceInfo("", "", DeviceRole.SECONDARY)
                ).ollama_models
            ):
                return None  # Run locally with tiny model

            # Fallback to primary via API
            if (
                primary
                and primary.status == DeviceStatus.ONLINE
                and primary.tailscale_ip
            ):
                return primary

            return None


def create_device_registry(
    sync_base: str = "/data/data/com.termux/files/home/jarvis_sync",
    device_id: Optional[str] = None,
    role: DeviceRole = DeviceRole.SECONDARY,
) -> DeviceRegistry:
    """Factory function to create device registry."""
    device_id_file = Path(sync_base) / ".device_id"

    if device_id is None:
        if device_id_file.exists():
            device_id = device_id_file.read_text().strip()
        else:
            device_id = str(uuid.uuid4()).replace("-", "")[:52]
            device_id_file.write_text(device_id)

    return DeviceRegistry(
        sync_dir=str(Path(sync_base) / "config"), device_id=device_id, role=role
    )
