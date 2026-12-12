#!/data/data/com.termux/files/usr/bin/bash
# Jarvis Android Stop Script

echo "=== Stopping Jarvis ==="

# Stop Jarvis API server
pkill -f "main.py --mode api" 2>/dev/null && echo "Stopped Jarvis API server" || echo "Jarvis API server not running"

# Optionally stop Ollama (comment out if you want to keep it running)
# pkill -f "ollama serve" 2>/dev/null && echo "Stopped Ollama" || echo "Ollama not running"

echo "Done"
