#!/bin/bash
# Jarvis Stop Script - stops all Jarvis processes

LOG_DIR="/data/data/com.termux/files/home/jarvis_logs"

echo "=== Stopping Jarvis ==="

# Stop using saved PIDs
for pid_file in "$LOG_DIR"/jarvis_*.pids; do
    if [ -f "$pid_file" ]; then
        echo "Stopping processes from $pid_file..."
        pids=$(cat "$pid_file")
        for pid in $pids; do
            if kill -0 "$pid" 2>/dev/null; then
                kill "$pid" 2>/dev/null && echo "  Stopped PID $pid"
            fi
        done
        # Force kill after 5 seconds
        sleep 5
        for pid in $pids; do
            if kill -0 "$pid" 2>/dev/null; then
                kill -9 "$pid" 2>/dev/null && echo "  Force killed PID $pid"
            fi
        done
    fi
done

# Also kill by name (fallback)
pkill -f "ollama serve" 2>/dev/null && echo "Stopped ollama"
pkill -f "syncthing" 2>/dev/null && echo "Stopped syncthing"
pkill -f "tailscaled" 2>/dev/null && echo "Stopped tailscaled"
pkill -f "core.api" 2>/dev/null && echo "Stopped API server"
pkill -f "main.py" 2>/dev/null && echo "Stopped voice assistant"

echo "=== Jarvis Stopped ==="