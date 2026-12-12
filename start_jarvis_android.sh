#!/data/data/com.termux/files/usr/bin/bash
# Jarvis Android Startup Script
# Run this in Termux on your Android device

set -e

# Get the directory of this script
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== Starting Jarvis on Android ==="
echo "Project directory: $SCRIPT_DIR"

# Check if Ollama is running
if ! pgrep -f "ollama serve" > /dev/null; then
    echo "Starting Ollama..."
    ollama serve &
    sleep 3
else
    echo "Ollama already running"
fi

# Set API host to localhost only for security
export JARVIS_API_HOST="127.0.0.1"
export JARVIS_API_PORT="8080"
export JARVIS_API_ENABLED="true"

# Start Jarvis API server
echo "Starting Jarvis API server on port 8080..."
echo "Web UI: http://127.0.0.1:8080/ui"
echo ""
echo "Press Ctrl+C to stop"

python3 main.py --mode api
