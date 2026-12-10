#!/data/data/com.termux/files/usr/bin/bash
# Jarvis API Server Startup Script (On-Demand)

cd ~/jarvis

# Check if API is enabled in config
python3 -c "
from config import DEFAULT_CONFIG
config = DEFAULT_CONFIG.load()
if not config.api_enabled:
    print('API is disabled in config. Enable with: JARVIS_API_ENABLED=true')
    exit(1)
"

# Start API server
echo "Starting Jarvis API server on port 8080..."
python3 -m core.api &
API_PID=$!

echo "API server started (PID: $API_PID)"
echo "Web UI: http://localhost:8080"
echo "API docs: http://localhost:8080/health"
echo ""
echo "Press Ctrl+C to stop"

# Wait for interrupt
trap "kill $API_PID 2>/dev/null; echo 'API server stopped'" INT TERM
wait $API_PID