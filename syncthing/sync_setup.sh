#!/bin/bash
# Syncthing Setup Script for Jarvis Multi-Device Sync
# Run this on each device to initialize Syncthing folders

set -e

SYNC_BASE="/data/data/com.termux/files/home/jarvis_sync"
DEVICE_ROLE="${1:-secondary}"  # primary or secondary

echo "=== Jarvis Syncthing Setup ==="
echo "Device role: $DEVICE_ROLE"
echo "Sync base: $SYNC_BASE"

# Create sync directories
mkdir -p "$SYNC_BASE/memory"
mkdir -p "$SYNC_BASE/config"
mkdir -p "$SYNC_BASE/security"

# Copy existing memory/config if they exist
JARVIS_HOME="/data/data/com.termux/files/home/Jarvis--main"
if [ -d "$JARVIS_HOME/memory" ]; then
    cp -r "$JARVIS_HOME/memory/"* "$SYNC_BASE/memory/" 2>/dev/null || true
    echo "Copied memory database"
fi

if [ -d "$JARVIS_HOME/config" ]; then
    cp -r "$JARVIS_HOME/config/"* "$SYNC_BASE/config/" 2>/dev/null || true
    echo "Copied config files"
fi

if [ -f "$JARVIS_HOME/security/owner.phrase" ]; then
    cp "$JARVIS_HOME/security/owner.phrase" "$SYNC_BASE/security/"
    echo "Copied owner passphrase"
fi

# Generate device ID if not exists
DEVICE_ID_FILE="$SYNC_BASE/.device_id"
if [ ! -f "$DEVICE_ID_FILE" ]; then
    # Generate a Syncthing-compatible device ID (52 chars, base32)
    DEVICE_ID=$(openssl rand -base64 32 | tr -d '=+/' | cut -c1-52)
    echo "$DEVICE_ID" > "$DEVICE_ID_FILE"
    echo "Generated device ID: $DEVICE_ID"
else
    DEVICE_ID=$(cat "$DEVICE_ID_FILE")
    echo "Using existing device ID: $DEVICE_ID"
fi

# Generate API key for GUI
API_KEY_FILE="$SYNC_BASE/.api_key"
if [ ! -f "$API_KEY_FILE" ]; then
    API_KEY=$(openssl rand -hex 32)
    echo "$API_KEY" > "$API_KEY_FILE"
    echo "Generated API key"
else
    API_KEY=$(cat "$API_KEY_FILE")
fi

# Create config from template
CONFIG_TEMPLATE="/data/data/com.termux/files/home/Jarvis--main/syncthing/config.xml"
CONFIG_TARGET="$SYNC_BASE/config.xml"

if [ -f "$CONFIG_TEMPLATE" ]; then
    # Get peer device ID (would need to be exchanged manually or via QR)
    PEER_ID="${2:-}"
    
    sed -e "s/{{PRIMARY_DEVICE_ID}}/$([ "$DEVICE_ROLE" = "primary" ] && echo "$DEVICE_ID" || echo "$PEER_ID")/g" \
        -e "s/{{SECONDARY_DEVICE_ID}}/$([ "$DEVICE_ROLE" = "secondary" ] && echo "$DEVICE_ID" || echo "$PEER_ID")/g" \
        -e "s/{{API_KEY}}/$API_KEY/g" \
        "$CONFIG_TEMPLATE" > "$CONFIG_TARGET"
    
    echo "Created Syncthing config at $CONFIG_TARGET"
    echo "Device ID: $DEVICE_ID"
    echo "API Key: $API_KEY"
    echo ""
    echo "NEXT STEPS:"
    echo "1. On the OTHER device, run this script and provide THIS device's ID as argument 2"
    echo "2. Start Syncthing on both devices: syncthing -home=$SYNC_BASE"
    echo "3. Open GUI at http://127.0.0.1:8384 (API key: $API_KEY)"
    echo "4. Accept folder sharing invites on both devices"
else
    echo "ERROR: Config template not found at $CONFIG_TEMPLATE"
    exit 1
fi