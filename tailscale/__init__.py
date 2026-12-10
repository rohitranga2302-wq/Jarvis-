"""
Tailscale integration for Jarvis multi-device mesh.
"""

from .tailscale_service import (
    TailscaleManager,
    TailscalePeer,
    ensure_tailscale_running,
)

__all__ = [
    "TailscaleManager",
    "TailscalePeer",
    "ensure_tailscale_running",
]
