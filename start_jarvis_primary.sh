#!/bin/bash
# Jarvis Primary Device Startup Script
# Runs on the main device (runs Ollama with full model, API server, SQLite primary)

set -e

JARVIS_HOME="/data/data/com.termux/files/home/Jarvis--main"
SYNC_BASE="/data/data/com.termux/files/home/jarvis_sync"
LOG_DIR="/data/data/com.termux/files/home/jarvis_logs"

mkdir -p "$LOG_DIR"
mkdir -p "$SYNC_BASE/memory"
mkdir -p "$SYNC_BASE/config"
mkdir -p "$SYNC_BASE/security"

echo "=== Starting Jarvis PRIMARY Device ==="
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

# Save Tailscale IP for other devices
echo "$TAILSCALE_IP" > "$SYNC_BASE/config/primary_tailscale_ip.txt"

# 3. Start Ollama with primary model (qwen2.5:1.5b)
echo "Starting Ollama..."
OLLAMA_HOST=0.0.0.0:11434 ollama serve &
OLLAMA_PID=$!
sleep 5

# Ensure primary model is available
ollama pull qwen2.5:1.5b 2>/dev/null || echo "Model pull failed, assuming already present"

# 4. Start Jarvis API Server (exposed via Tailscale)
echo "Starting Jarvis API Server..."
cd "$JARVIS_HOME"
python -m core.api --host 0.0.0.0 --port 8080 &
API_PID=$!
echo "API Server PID: $API_PID"
sleep 2

# 5. Start Jarvis Voice Assistant (background)
echo "Starting Jarvis Voice Assistant (wake word mode)..."
python main.py --mode wake &
VOICE_PID=$!
echo "Voice Assistant PID: $VOICE_PID"

# Save PIDs for cleanup
echo "$SYNCTHING_PID $TAILSCALED_PID $OLLAMA_PID $API_PID $VOICE_PID" > "$LOG_DIR/jarvis_primary.pids"

echo ""
echo "=== Jarvis PRIMARY Device Started ==="
echo "Tailscale IP: $TAILSCALE_IP"
echo "API Endpoint: http://$TAILSCALE_IP:8080"
echo "Syncthing GUI: http://127.0.0.1:8384"
echo "Ollama: http://0.0.0.0:11434"
echo ""
echo "Logs: $LOG_DIR/"
echo "PIDs saved to: $LOG_DIR/jarvis_primary.pids"
echo ""
echo "To stop: kill \$(cat $LOG_DIR/jarvis_primary.pids)"
echo "To view logs: tail -f $LOG_DIR/*.log"