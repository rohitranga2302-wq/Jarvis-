"""
Tailscale Integration for Jarvis
Manages Tailscale daemon and provides mesh VPN utilities.
"""

import asyncio
import json
import logging
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class TailscalePeer:
    """Represents a peer in the Tailscale tailnet."""

    name: str
    ip: str
    online: bool
    last_seen: str
    device_id: str = ""


class TailscaleManager:
    """Manages Tailscale daemon and peer discovery."""

    def __init__(self, state_dir: str = "/data/data/com.termux/files/home"):
        self.state_dir = Path(state_dir)
        self.state_file = self.state_dir / "tailscale.state"
        self.socket_file = self.state_dir / "tailscale.sock"
        self.daemon_process: Optional[subprocess.Popen] = None
        self._peers_cache: Dict[str, TailscalePeer] = {}
        self._cache_time = 0
        self._cache_ttl = 30  # seconds

    def start_daemon(self) -> bool:
        """Start Tailscale daemon if not running."""
        if self.is_running():
            logger.info("Tailscale daemon already running")
            return True

        try:
            env = os.environ.copy()
            env["TS_SOCKET"] = str(self.socket_file)

            self.daemon_process = subprocess.Popen(
                [
                    "tailscaled",
                    f"--state={self.state_file}",
                    f"--socket={self.socket_file}",
                ],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

            # Wait for daemon to be ready
            for _ in range(10):
                time.sleep(0.5)
                if self.is_running():
                    logger.info("Tailscale daemon started")
                    return True

            logger.error("Tailscale daemon failed to start")
            return False
        except Exception as e:
            logger.error(f"Failed to start Tailscale daemon: {e}")
            return False

    def is_running(self) -> bool:
        """Check if Tailscale daemon is running."""
        try:
            result = subprocess.run(
                ["tailscale", "status", f"--socket={self.socket_file}"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            return result.returncode == 0
        except Exception:
            return False

    def up(self, accept_dns: bool = False, ssh: bool = True) -> bool:
        """Bring up Tailscale interface."""
        try:
            cmd = ["tailscale", "up", f"--socket={self.socket_file}"]
            if not accept_dns:
                cmd.append("--accept-dns=false")
            if ssh:
                cmd.append("--ssh")

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            return result.returncode == 0
        except Exception as e:
            logger.error(f"Failed to bring up Tailscale: {e}")
            return False

    def get_self_ip(self) -> Optional[str]:
        """Get this device's Tailscale IPv4 address."""
        try:
            result = subprocess.run(
                ["tailscale", "ip", "-4", f"--socket={self.socket_file}"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                ip = result.stdout.strip().split("\n")[0]
                return ip if ip else None
        except Exception as e:
            logger.error(f"Failed to get Tailscale IP: {e}")
        return None

    def get_peers(self, force_refresh: bool = False) -> List[TailscalePeer]:
        """Get list of peers in the tailnet."""
        now = time.time()
        if (
            not force_refresh
            and now - self._cache_time < self._cache_ttl
            and self._peers_cache
        ):
            return list(self._peers_cache.values())

        try:
            result = subprocess.run(
                ["tailscale", "status", "--json", f"--socket={self.socket_file}"],
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode != 0:
                logger.warning("Failed to get Tailscale status")
                return list(self._peers_cache.values())

            data = json.loads(result.stdout)
            peers = []

            for peer_data in data.get("Peer", {}).values():
                peer = TailscalePeer(
                    name=peer_data.get("HostName", "unknown"),
                    ip=peer_data.get("TailscaleIPs", [""])[0]
                    if peer_data.get("TailscaleIPs")
                    else "",
                    online=peer_data.get("Online", False),
                    last_seen=peer_data.get("LastSeen", ""),
                    device_id=peer_data.get("ID", {}).get("Node", ""),
                )
                peers.append(peer)
                self._peers_cache[peer.name] = peer

            self._cache_time = now
            return peers
        except Exception as e:
            logger.error(f"Failed to parse Tailscale peers: {e}")
            return list(self._peers_cache.values())

    def get_online_peers(self) -> List[TailscalePeer]:
        """Get only online peers."""
        return [p for p in self.get_peers() if p.online]

    def find_peer_by_name(self, name: str) -> Optional[TailscalePeer]:
        """Find a peer by hostname."""
        peers = self.get_peers()
        for peer in peers:
            if peer.name == name or name in peer.name:
                return peer
        return None

    def ping_peer(self, ip: str) -> bool:
        """Ping a peer to check connectivity."""
        try:
            result = subprocess.run(
                ["tailscale", "ping", ip, f"--socket={self.socket_file}"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.returncode == 0
        except Exception:
            return False

    def stop(self):
        """Stop Tailscale daemon."""
        if self.daemon_process:
            self.daemon_process.terminate()
            self.daemon_process.wait(timeout=5)
            self.daemon_process = None
            logger.info("Tailscale daemon stopped")


async def ensure_tailscale_running(
    state_dir: str = "/data/data/com.termux/files/home",
) -> Optional[str]:
    """Ensure Tailscale is running and return this device's IP."""
    manager = TailscaleManager(state_dir)

    if not manager.is_running():
        if not manager.start_daemon():
            logger.error("Failed to start Tailscale daemon")
            return None

    # Try to get IP, if not authenticated yet, return None
    ip = manager.get_self_ip()
    if ip:
        logger.info(f"Tailscale ready at {ip}")
    else:
        logger.warning("Tailscale running but not authenticated yet")

    return ip
