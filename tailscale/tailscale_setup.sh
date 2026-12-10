#!/bin/bash
# Tailscale Setup Script for Jarvis Multi-Device Mesh VPN
# Run this on each device to configure Tailscale for secure API access

set -e

echo "=== Jarvis Tailscale Setup ==="

# Check if Tailscale is installed
if ! command -v tailscale &> /dev/null; then
    echo "Installing Tailscale..."
    # Termux installation
    pkg install -y tailscale 2>/dev/null || {
        echo "Trying alternative install..."
        curl -fsSL https://tailscale.com/install.sh | sh
    }
fi

# Start Tailscale daemon
echo "Starting Tailscale daemon..."
tailscaled --state=/data/data/com.termux/files/home/tailscale.state --socket=/data/data/com.termux/files/home/tailscale.sock &

# Wait for daemon to start
sleep 2

# Authenticate (requires user interaction)
echo "Authenticating with Tailscale..."
echo "Please visit the URL shown below to authenticate this device."
tailscale up --accept-dns=false --ssh

# Get Tailscale IP
TAILSCALE_IP=$(tailscale ip -4 2>/dev/null | head -1)
echo "Tailscale IP: $TAILSCALE_IP"

# Save IP for Jarvis config
JARVIS_SYNC="/data/data/com.termux/files/home/jarvis_sync"
mkdir -p "$JARVIS_SYNC/config"
echo "$TAILSCALE_IP" > "$JARVIS_SYNC/config/tailscale_ip.txt"

echo ""
echo "=== Tailscale Setup Complete ==="
echo "Tailscale IP: $TAILSCALE_IP"
echo ""
echo "NEXT STEPS:"
echo "1. Run this script on all Jarvis devices"
echo "2. All devices will be on the same tailnet (mesh VPN)"
echo "3. Primary device API will be accessible at http://$TAILSCALE_IP:8080"
echo "4. Update device registry with this IP"
echo ""
echo "To check status: tailscale status"
echo "To see all peers: tailscale status --peers"