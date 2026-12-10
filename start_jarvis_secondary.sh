#!/bin/bash
# Jarvis Secondary Device Startup Script
# Runs on secondary devices (tiny model qwen2.5:0.5b, falls back to primary API)

set -e

JARVIS_HOME="/data/data/com.termux/files/home/Jarvis--main"
SYNC_BASE="/data/data/com.termux/files/home/jarvis_sync"
LOG_DIR="/data/data/com.termux/files/home/jarvis_logs"

mkdir -p "$LOG_DIR"
mkdir -p "$SYNC_BASE/memory"
mkdir -p "$SYNC_BASE/config"
mkdir -p "$SYNC_BASE/security"

echo "=== Starting Jarvis SECONDARY Device ==="
echo "JARVIS_HOME: $JARVIS_HOME"
echo "SYNC_BASE: $SYNC_BASE"

cd "$JARVIS_HOME"

# 1. Start Syncthing for config/memory sync
echo "Starting Syncthing..."
syncthing -home="$SYNC_BASE" -no-browser -gui-address="127.0.0.1:8384" &
SYNCTHING_PID=$!
echo "Syncthing PID: $SYNCTHING_PID"
sleep 3

# 2. Start Tailscale for mesh VPN
echo "Starting Tailscale..."
tailscaled --state="$SYNC_BASE/tailscale.state" --socket="$SYNC_BASE/tailscale.sock" &
TAILSCALED_PID=$!
sleep 2
tailscale up --accept-dns=false --ssh --socket="$SYNC_BASE/tailscale.sock"
TAILSCALE_IP=$(tailscale ip -4 --socket="$SYNC_BASE/tailscale.sock" 2>/dev/null | head -1)
echo "Tailscale IP: $TAILSCALE_IP"

# Get primary device Tailscale IP from synced config
PRIMARY_IP_FILE="$SYNC_BASE/config/primary_tailscale_ip.txt"
if [ -f "$PRIMARY_IP_FILE" ]; then
    PRIMARY_IP=$(cat "$PRIMARY_IP_FILE")
    echo "Primary device IP: $PRIMARY_IP"
else
    echo "WARNING: Primary IP not found in sync config. Will discover via Tailscale."
    PRIMARY_IP=""
fi

# 3. Start Ollama with tiny model (qwen2.5:0.5b)
echo "Starting Ollama with tiny model..."
OLLAMA_HOST=0.0.0.0:11434 ollama serve &
OLLAMA_PID=$!
sleep 5

# Ensure tiny model is available
ollama pull qwen2.5:0.5b 2>/dev/null || echo "Tiny model pull failed, assuming already present"

# 3b. Also pull primary model as fallback (optional, for offline capability)
# ollama pull qwen2.5:1.5b 2>/dev/null || true

# 4. Start Jarvis Voice Assistant (wake word mode)
echo "Starting Jarvis Voice Assistant (wake word mode)..."
cd "$JARVIS_HOME"
# Set environment for hybrid routing
export JARVIS_DEVICE_ROLE=secondary
export JARVIS_PRIMARY_IP="$PRIMARY_IP"
export JARVIS_TAILSCALE_IP="$TAILSCALE_IP"
python main.py --mode wake &
VOICE_PID=$!
echo "Voice Assistant PID: $VOICE_PID"

# Save PIDs for cleanup
echo "$SYNCTHING_PID $TAILSCALED_PID $OLLAMA_PID $VOICE_PID" > "$LOG_DIR/jarvis_secondary.pids"

echo ""
echo "=== Jarvis SECONDARY Device Started ==="
echo "Tailscale IP: $TAILSCALE_IP"
echo "Primary API: http://$PRIMARY_IP:8080 (fallback)"
echo "Syncthing GUI: http://127.0.0.1:8384"
echo "Ollama (tiny): http://0.0.0.0:11434 (qwen2.5:0.5b)"
echo ""
echo "Logs: $LOG_DIR/"
echo "PIDs saved to: $LOG_DIR/jarvis_secondary.pids"
echo ""
echo "To stop: kill \$(cat $LOG_DIR/jarvis_secondary.pids)"
echo "To view logs: tail -f $LOG_DIR/*.log"