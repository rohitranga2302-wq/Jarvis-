#!/bin/bash
# Jarvis API-Only Mode (for headless/server deployment)
# Runs API server + Ollama + Syncthing + Tailscale

set -e

JARVIS_HOME="/data/data/com.termux/files/home/Jarvis--main"
SYNC_BASE="/data/data/com.termux/files/home/jarvis_sync"
LOG_DIR="/data/data/com.termux/files/home/jarvis_logs"

mkdir -p "$LOG_DIR"
mkdir -p "$SYNC_BASE/memory"
mkdir -p "$SYNC_BASE/config"
mkdir -p "$SYNC_BASE/security"

echo "=== Starting Jarvis API-Only Mode ==="
echo "JARVIS_HOME: $JARVIS_HOME"

cd "$JARVIS_HOME"

# 1. Start Syncthing
echo "Starting Syncthing..."
syncthing -home="$SYNC_BASE" -no-browser -gui-address="127.0.0.1:8384" &
SYNCTHING_PID=$!
sleep 3

# 2. Start Tailscale
echo "Starting Tailscale..."
tailscaled --state="$SYNC_BASE/tailscale.state" --socket="$SYNC_BASE/tailscale.sock" &
TAILSCALED_PID=$!
sleep 2
tailscale up --accept-dns=false --ssh --socket="$SYNC_BASE/tailscale.sock"
TAILSCALE_IP=$(tailscale ip -4 --socket="$SYNC_BASE/tailscale.sock" 2>/dev/null | head -1)
echo "Tailscale IP: $TAILSCALE_IP"
echo "$TAILSCALE_IP" > "$SYNC_BASE/config/tailscale_ip.txt"

# 3. Start Ollama
echo "Starting Ollama..."
OLLAMA_HOST=0.0.0.0:11434 ollama serve &
OLLAMA_PID=$!
sleep 5
ollama pull qwen2.5:1.5b 2>/dev/null || true

# 4. Start Jarvis API Server
echo "Starting Jarvis API Server on 0.0.0.0:8080..."
python -m core.api --host 0.0.0.0 --port 8080 &
API_PID=$!
sleep 2

# Save PIDs
echo "$SYNCTHING_PID $TAILSCALED_PID $OLLAMA_PID $API_PID" > "$LOG_DIR/jarvis_api.pids"

echo ""
echo "=== Jarvis API-Only Started ==="
echo "Tailscale IP: $TAILSCALE_IP"
echo "API: http://$TAILSCALE_IP:8080"
echo "Syncthing GUI: http://127.0.0.1:8384"
echo "Ollama: http://0.0.0.0:11434"
echo "PIDs: $LOG_DIR/jarvis_api.pids"