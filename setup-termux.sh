#!/bin/bash
# Jarvis Android/Termux Setup Script
# Run this script in Termux on your Android device

set -e

echo "=== Jarvis Termux Setup ==="

# Update packages
echo "Updating Termux packages..."
pkg update -y && pkg upgrade -y

# Install required Termux packages
echo "Installing Termux:API and dependencies..."
pkg install -y termux-api python git

# Install Termux:API app from F-Droid or Play Store
echo ""
echo "IMPORTANT: Install Termux:API app from F-Droid or Google Play Store"
echo "Then run: termux-api-start"
echo ""

# Create project directory
PROJECT_DIR="$HOME/jarvis"
if [ ! -d "$PROJECT_DIR" ]; then
    echo "Cloning Jarvis repository..."
    git clone https://github.com/rohitranga2302-wq/Jarvis-.git "$PROJECT_DIR"
else
    echo "Project directory exists, updating..."
    cd "$PROJECT_DIR" && git pull
fi

cd "$PROJECT_DIR"

# Install Python dependencies
echo "Installing Python dependencies..."
pip install -r requirements-android.txt

# Initialize memory database
echo "Initializing memory database..."
python3 -c "from memory.store import initialise; initialise(); print('Memory initialized')"

# Set up Ollama (optional - for local LLM)
echo ""
echo "For local LLM support, install Ollama:"
echo "  curl -fsSL https://ollama.com/install.sh | sh"
echo "  ollama serve &"
echo "  ollama pull qwen2.5:1.5b"
echo ""

# Create startup script
cat > start_jarvis.sh << 'EOF'
#!/bin/bash
cd "$HOME/jarvis"

# Start Ollama if not running
if ! pgrep -f "ollama serve" > /dev/null; then
    echo "Starting Ollama..."
    ollama serve &
    sleep 3
fi

# Run Jarvis
echo "Starting Jarvis..."
python3 main.py --mode cli
EOF

chmod +x start_jarvis.sh

# Create voice mode startup script
cat > start_jarvis_voice.sh << 'EOF'
#!/bin/bash
cd "$HOME/jarvis"

# Start Ollama if not running
if ! pgrep -f "ollama serve" > /dev/null; then
    echo "Starting Ollama..."
    ollama serve &
    sleep 3
fi

# Run Jarvis in voice mode
echo "Starting Jarvis (voice mode)..."
python3 main.py --mode voice
EOF

chmod +x start_jarvis_voice.sh

# Create wake word mode startup script
cat > start_jarvis_wake.sh << 'EOF'
#!/bin/bash
cd "$HOME/jarvis"

# Start Ollama if not running
if ! pgrep -f "ollama serve" > /dev/null; then
    echo "Starting Ollama..."
    ollama serve &
    sleep 3
fi

# Run Jarvis in wake word mode
echo "Starting Jarvis (wake word mode)..."
python3 main.py --mode wake
EOF

chmod +x start_jarvis_wake.sh

echo ""
echo "=== Setup Complete ==="
echo ""
echo "To run Jarvis:"
echo "  ./start_jarvis.sh        # CLI mode"
echo "  ./start_jarvis_voice.sh  # Voice mode (continuous listening)"
echo "  ./start_jarvis_wake.sh   # Wake word mode (say 'Jarvis' to activate)"
echo ""
echo "To set up owner passphrase:"
echo "  python3 -c \"from security.auth import setup_passphrase; setup_passphrase()\""
echo ""
echo "Required Android permissions for Termux:"
echo "  - Microphone (for voice input)"
echo "  - Notifications (for reminders/notifications)"
echo "  - Storage (for memory database)"
echo ""
echo "Termux:API commands used:"
echo "  termux-speech-to-text    # Speech recognition"
echo "  termux-tts-speak         # Text-to-speech"
echo "  termux-notification      # Notifications"
echo "  termux-vibrate           # Vibration"
echo "  termux-toast             # Toast messages"
echo "  termux-battery-status    # Battery info"
echo "  termux-wifi-connectioninfo # WiFi info"
echo "  termux-open              # Open apps"
echo "  am broadcast             # MacroDroid integration"
echo "  content query            # MacroDroid macro queries"