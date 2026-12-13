#!/bin/bash
# Jarvis Install Script
# One-command install for desktop Linux and Android Termux

set -e

echo "============================================"
echo "  JARVIS INSTALLER"
echo "============================================"
echo ""

# Detect platform
if [[ -n "$TERMUX_VERSION" ]] || [[ "$(uname -o)" == "Android" ]]; then
    PLATFORM="termux"
    echo "Detected: Android Termux"
elif [[ "$(uname -s)" == "Linux" ]]; then
    PLATFORM="linux"
    echo "Detected: Linux (desktop/server)"
else
    echo "Unsupported platform: $(uname -s)"
    exit 1
fi

# Configuration
REPO_URL="https://github.com/rohitranga2302-wq/Jarvis-.git"
INSTALL_DIR="$HOME/Jarvis--main"
REQUIREMENTS_FILE="requirements-android.txt"

# Get current branch if in a git repo, otherwise use fix/installable
CURRENT_BRANCH="fix/installable"
if [[ -d "$INSTALL_DIR/.git" ]]; then
    CURRENT_BRANCH=$(cd "$INSTALL_DIR" && git branch --show-current 2>/dev/null || echo "fix/installable")
fi

# Platform-specific setup
if [[ "$PLATFORM" == "termux" ]]; then
    echo ""
    echo "[1/6] Updating Termux packages..."
    pkg update -y && pkg upgrade -y

    echo "[2/6] Installing Termux dependencies..."
    pkg install -y python git termux-api

    # Grant storage permission
    echo "[3/6] Setting up storage access..."
    termux-setup-storage

    REQUIREMENTS_FILE="requirements-android.txt"
else
    echo ""
    echo "[1/6] Checking system dependencies..."
    if ! command -v python3 &> /dev/null; then
        echo "Python3 not found. Please install it first."
        exit 1
    fi
    if ! command -v git &> /dev/null; then
        echo "Git not found. Please install it first."
        exit 1
    fi
    REQUIREMENTS_FILE="requirements.txt"
fi

# Clone or update repository
echo "[4/6] Setting up Jarvis repository..."
if [[ -d "$INSTALL_DIR/.git" ]]; then
    echo "  Repository exists, updating (branch: $CURRENT_BRANCH)..."
    cd "$INSTALL_DIR" && git fetch && git stash push -u -m "auto-stash $(date)" && git pull origin "$CURRENT_BRANCH"
else
    echo "  Cloning repository (branch: $CURRENT_BRANCH)..."
    git clone -b "$CURRENT_BRANCH" "$REPO_URL" "$INSTALL_DIR" || {
        echo "Git clone failed. If private repo, set GITHUB_TOKEN and retry."
        exit 1
    }
fi

cd "$INSTALL_DIR"

# Install Python dependencies
echo "[5/6] Installing Python dependencies..."
if [[ "$PLATFORM" != "termux" ]]; then
    pip install --upgrade pip
fi
pip install -r "$REQUIREMENTS_FILE"

# Initialize memory database
echo "[6/6] Initializing memory database..."
python3 -c "from memory.store import initialise; initialise(); print('Memory initialized')"

# Install and configure Ollama (Linux only)
if [[ "$PLATFORM" == "linux" ]]; then
    echo ""
    echo "[7/7] Setting up Ollama for local LLM..."
    if ! command -v ollama &> /dev/null; then
        echo "  Installing Ollama..."
        curl -fsSL https://ollama.com/install.sh | sh
    else
        echo "  Ollama already installed"
    fi

    echo "  Starting Ollama server..."
    ollama serve &
    OLLAMA_PID=$!
    sleep 5

    echo "  Pulling model qwen3.5:2b-q4_K_M..."
    if ollama pull qwen3.5:2b-q4_K_M; then
        echo "  Model pulled successfully"
    else
        echo "  WARNING: Failed to pull model. You can pull it later with:"
        echo "    ollama pull qwen3.5:2b-q4_K_M"
    fi

    # Stop the background ollama serve
    kill $OLLAMA_PID 2>/dev/null || true
    sleep 1
fi

# Create startup scripts
echo ""
echo "Creating startup scripts..."

cat > "$HOME/start_jarvis.sh" << 'EOF'
#!/bin/bash
cd "$HOME/Jarvis--main"

# Start Ollama if not running (desktop Linux)
if [[ "$(uname -o)" != "Android" ]] && ! pgrep -f "ollama serve" > /dev/null; then
    echo "Starting Ollama..."
    ollama serve &
    sleep 3
fi

echo "Starting Jarvis (CLI mode)..."
python3 main.py --mode cli
EOF

chmod +x "$HOME/start_jarvis.sh"

cat > "$HOME/start_jarvis_api.sh" << 'EOF'
#!/bin/bash
cd "$HOME/Jarvis--main"

# Start Ollama if not running
if [[ "$(uname -o)" != "Android" ]] && ! pgrep -f "ollama serve" > /dev/null; then
    echo "Starting Ollama..."
    ollama serve &
    sleep 3
fi

echo "Starting Jarvis API server on http://127.0.0.1:8080"
echo "Web UI: http://localhost:8080/ui"
python3 -m core.api --host 127.0.0.1 --port 8080
EOF

chmod +x "$HOME/start_jarvis_api.sh"

cat > "$HOME/stop_jarvis.sh" << 'EOF'
#!/bin/bash
pkill -f "ollama serve" 2>/dev/null && echo "Stopped Ollama"
pkill -f "core.api" 2>/dev/null && echo "Stopped API"
pkill -f "main.py" 2>/dev/null && echo "Stopped Jarvis"
echo "Jarvis stopped"
EOF

chmod +x "$HOME/stop_jarvis.sh"

echo ""
echo "============================================"
echo "  INSTALLATION COMPLETE!"
echo "============================================"
echo ""
echo "To run Jarvis:"
echo "  ~/start_jarvis.sh        # CLI mode"
echo "  ~/start_jarvis_api.sh    # API server + Web UI (http://localhost:8080/ui)"
echo ""
echo "To stop:"
echo "  ~/stop_jarvis.sh"
echo ""
echo "Repository: $INSTALL_DIR"
echo ""

if [[ "$PLATFORM" == "termux" ]]; then
    echo "For local LLM support on Android (requires proot-distro):"
    echo "  1. Install proot-distro: pkg install proot-distro"
    echo "  2. Install Ubuntu: proot-distro install ubuntu"
    echo "  3. Install Ollama in Ubuntu:"
    echo "     proot-distro login ubuntu -- bash -c \"curl -fsSL https://ollama.com/install.sh | sh\""
    echo "  4. Pull model: proot-distro login ubuntu -- ollama pull qwen3.5:2b-q4_K_M"
    echo ""
    echo "Required Android permissions for Termux:"
    echo "  - Microphone (voice input)"
    echo "  - Notifications (reminders)"
    echo "  - Storage (memory database)"
    echo ""
    echo "Install Termux:API app from F-Droid or Play Store"
    echo "Then run: termux-api-start"
fi

echo ""
echo "To set up owner passphrase:"
echo "  cd $INSTALL_DIR && python3 -c \"from security.auth import setup_passphrase; setup_passphrase()\""
echo ""
echo "For health check:"
echo "  cd $INSTALL_DIR && python3 -m jarvis.doctor"
echo ""
echo "To uninstall:"
echo "  cd $INSTALL_DIR && ./uninstall.sh"
echo ""
