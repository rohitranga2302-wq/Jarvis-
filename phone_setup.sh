#!/bin/bash
# ============================================
# JARVIS PERMANENT PHONE SETUP - OnePlus Nord CE2 (PRIMARY)
# Run this ON YOUR PHONE in Termux
# REPOSITORY: https://github.com/rohitranga2302-wq/Jarvis-.git
# ============================================

set -euo pipefail

echo "============================================"
echo "  JARVIS PERMANENT PHONE SETUP"
echo "  Primary Device: OnePlus Nord CE2"
echo "  Repository: https://github.com/rohitranga2302-wq/Jarvis-.git"
echo "============================================"
echo ""

JARVIS_DIR="$HOME/Jarvis--main"
SYNC_BASE="$HOME/jarvis_sync"
LOG_DIR="$HOME/jarvis_logs"
BACKUP_DIR="$HOME/jarvis_backup_$(date +%Y%m%d_%H%M%S)"

# ---- 0. Backup existing installation ----
if [ -d "$JARVIS_DIR" ] || [ -d "$SYNC_BASE" ]; then
    echo "[0/11] Backing up existing installation to $BACKUP_DIR..."
    mkdir -p "$BACKUP_DIR"
    [ -d "$JARVIS_DIR" ] && cp -r "$JARVIS_DIR" "$BACKUP_DIR/"
    [ -d "$SYNC_BASE" ] && cp -r "$SYNC_BASE" "$BACKUP_DIR/"
    [ -f "$HOME/start_jarvis.sh" ] && cp "$HOME/start_jarvis.sh" "$BACKUP_DIR/"
    [ -f "$HOME/stop_jarvis.sh" ] && cp "$HOME/stop_jarvis.sh" "$BACKUP_DIR/"
    [ -f "$HOME/.termux/boot/jarvis_primary.sh" ] && cp "$HOME/.termux/boot/jarvis_primary.sh" "$BACKUP_DIR/"
    echo "  Backup complete."
fi

# ---- 1. Termux Base Setup ----
echo "[1/11] Updating Termux packages..."
pkg update -y && pkg upgrade -y

echo "[2/11] Installing required packages..."
pkg install -y \
    git \
    python \
    termux-api \
    openssl \
    proot-distro \
    syncthing \
    tailscale \
    ffmpeg \
    sox \
    jq \
    curl \
    wget

# Grant storage permission
echo "[3/11] Setting up storage access..."
termux-setup-storage

# ---- 4. Clone Jarvis Repository ----
echo "[4/11] Cloning Jarvis repository..."
if [ -d "$JARVIS_DIR/.git" ]; then
    echo "  Repository exists, pulling latest..."
    cd "$JARVIS_DIR" && git fetch && git stash push -u -m "auto-stash $(date)" && git pull origin main
else
    git clone https://github.com/rohitranga2302-wq/Jarvis-.git "$JARVIS_DIR" || {
        echo "Git clone failed, trying with token..."
        # Try with HTTPS token if available
        if [ -n "$GITHUB_TOKEN" ]; then
            git clone https://${GITHUB_TOKEN}@github.com/rohitranga2302-wq/Jarvis-.git "$JARVIS_DIR"
        else
            echo "Cannot clone without GITHUB_TOKEN. Set it or clone manually."
            exit 1
        fi
    }
    cd "$JARVIS_DIR"
fi

# ---- 5. Python Dependencies ----
echo "[5/11] Installing Python dependencies..."
cd "$JARVIS_DIR"
pip install --upgrade pip
pip install -r requirements-android.txt

# ---- 6. Ollama Installation (ARM64 compatible) ----
echo "[6/11] Installing Ollama..."

# Check if Ollama already works
if proot-distro login ubuntu -- which ollama >/dev/null 2>&1; then
    echo "  Ollama already installed in proot-distro"
else
    echo "  Installing Ollama in proot-distro Ubuntu..."
    if ! proot-distro list | grep -q "ubuntu"; then
        proot-distro install ubuntu
    fi
    
    # ARM64: Try install.sh first, fallback to direct binary
    OLLAMA_INSTALL_DIR="$JARVIS_DIR/ollama_install"
    mkdir -p "$OLLAMA_INSTALL_DIR"
    cat > "$OLLAMA_INSTALL_DIR/install_ollama.sh" << 'EOF'
#!/bin/bash
set -e
# Try official install script
if curl -fsSL https://ollama.com/install.sh | sh; then
    echo "Official install succeeded"
else
    echo "Official install failed, trying direct ARM64 binary..."
    # Direct ARM64 binary fallback
    cd "$OLLAMA_INSTALL_DIR"
    curl -fsSL -O https://github.com/ollama/ollama/releases/latest/download/ollama-linux-arm64.tgz
    tar -xzf ollama-linux-arm64.tgz
    mv ollama /usr/local/bin/
    chmod +x /usr/local/bin/ollama
fi

# Start ollama for model pulls
ollama serve &
OLLAMA_PID=$!
sleep 8

# Pull models with retry
for model in qwen3.5:2b-q4_K_M qwen3.5:0.5b-q4_K_M; do
    for attempt in 1 2 3; do
        if ollama pull "$model"; then
            echo "Pulled $model"
            break
        else
            echo "Attempt $attempt failed for $model, retrying..."
            sleep 5
        fi
    done
done

pkill -f "ollama serve" || true
EOF
    chmod +x "$OLLAMA_INSTALL_DIR/install_ollama.sh"
    proot-distro login ubuntu -- bash "$OLLAMA_INSTALL_DIR/install_ollama.sh"
fi

# Verify models exist
echo "  Verifying models..."
proot-distro login ubuntu -- ollama list

# ---- 7. Syncthing Setup ----
echo "[7/11] Setting up Syncthing..."
mkdir -p "$SYNC_BASE/memory" "$SYNC_BASE/config" "$SYNC_BASE/security"

# Preserve existing memory/config if present
if [ -d "$JARVIS_DIR/memory" ] && [ ! -f "$SYNC_BASE/memory/jarvis_memory.db" ]; then
    echo "  Migrating existing memory database..."
    cp -r "$JARVIS_DIR/memory/"* "$SYNC_BASE/memory/" 2>/dev/null || true
fi
if [ -d "$JARVIS_DIR/config" ] && [ ! -f "$SYNC_BASE/config/jarvis_config.json" ]; then
    echo "  Migrating existing config..."
    cp -r "$JARVIS_DIR/config/"* "$SYNC_BASE/config/" 2>/dev/null || true
fi
if [ -f "$JARVIS_DIR/security/owner.phrase" ] && [ ! -f "$SYNC_BASE/security/owner.phrase" ]; then
    echo "  Migrating existing credentials..."
    cp "$JARVIS_DIR/security/owner.phrase" "$SYNC_BASE/security/"
fi

# Run syncthing setup (generates device ID, config)
bash "$JARVIS_DIR/syncthing/sync_setup.sh" primary

# Start Syncthing briefly to initialize
echo "  Initializing Syncthing..."
syncthing -home="$SYNC_BASE" -no-browser -gui-address="127.0.0.1:8384" &
SYNCTHING_PID=$!
sleep 5
kill $SYNCTHING_PID 2>/dev/null || true
sleep 1

# ---- 8. Tailscale Setup ----
echo "[8/11] Setting up Tailscale..."
# Start tailscaled
tailscaled --state="$SYNC_BASE/tailscale.state" --socket="$SYNC_BASE/tailscale.sock" &
sleep 3

# Authenticate (will show URL) - NO --ssh flag
echo "  Authenticating Tailscale (visit the URL shown)..."
tailscale up --accept-dns=false --accept-routes=false --socket="$SYNC_BASE/tailscale.sock"
TAILSCALE_IP=$(tailscale ip -4 --socket="$SYNC_BASE/tailscale.sock" 2>/dev/null | head -1)
if [ -n "$TAILSCALE_IP" ]; then
    echo "  Primary Tailscale IP: $TAILSCALE_IP"
    echo "$TAILSCALE_IP" > "$SYNC_BASE/config/primary_tailscale_ip.txt"
else
    echo "  WARNING: Tailscale IP not yet assigned (authentication may be pending)"
    echo "  Run 'tailscale up --socket=$SYNC_BASE/tailscale.sock' after authenticating"
fi

# Stop tailscaled for now (will be started by boot script)
pkill -f "tailscaled.*jarvis_sync" 2>/dev/null || true

# ---- 9. Owner Passphrase ----
echo "[9/11] Setting up owner passphrase..."
cd "$JARVIS_DIR"
if [ -f "$SYNC_BASE/security/owner.phrase" ]; then
    echo "  Owner passphrase already exists (preserved from backup/sync)"
else
    python3 -c "from security.auth import setup_passphrase; setup_passphrase()"
    # Copy to sync location
    cp "$JARVIS_DIR/security/owner.phrase" "$SYNC_BASE/security/" 2>/dev/null || true
fi

# ---- 10. Auto-start Configuration ----
echo "[10/11] Configuring auto-start..."

mkdir -p "$HOME/.termux/boot"
cat > "$HOME/.termux/boot/jarvis_primary.sh" << 'BOOTEOF'
#!/bin/bash
# Auto-start Jarvis Primary on Termux boot
set -euo pipefail

SYNC_BASE="$HOME/jarvis_sync"
JARVIS_DIR="$HOME/Jarvis--main"
LOG_DIR="$HOME/jarvis_logs"

mkdir -p "$LOG_DIR"

echo "$(date): Starting Jarvis Primary..." >> "$LOG_DIR/boot.log"

# Start Syncthing
syncthing -home="$SYNC_BASE" -no-browser -gui-address="127.0.0.1:8384" >> "$LOG_DIR/syncthing.log" 2>&1 &
sleep 3

# Start Tailscale
tailscaled --state="$SYNC_BASE/tailscale.state" --socket="$SYNC_BASE/tailscale.sock" >> "$LOG_DIR/tailscale.log" 2>&1 &
sleep 2
tailscale up --accept-dns=false --accept-routes=false --socket="$SYNC_BASE/tailscale.sock" >> "$LOG_DIR/tailscale.log" 2>&1

# Start Ollama (in proot-distro Ubuntu)
proot-distro login ubuntu -- bash -c "OLLAMA_HOST=0.0.0.0:11434 ollama serve" >> "$LOG_DIR/ollama.log" 2>&1 &
sleep 8

# Start Jarvis API
cd "$JARVIS_DIR"
python -m core.api --host 0.0.0.0 --port 8080 >> "$LOG_DIR/api.log" 2>&1 &
sleep 3

# Start Jarvis Voice (wake word mode)
python main.py --mode wake >> "$LOG_DIR/voice.log" 2>&1 &

echo "$(date): Jarvis Primary auto-started" >> "$LOG_DIR/boot.log"
BOOTEOF

chmod +x "$HOME/.termux/boot/jarvis_primary.sh"

# Manual start script
cat > "$HOME/start_jarvis.sh" << 'STARTEOF'
#!/bin/bash
# Manual start script
bash "$HOME/.termux/boot/jarvis_primary.sh"
echo "Jarvis Primary started! Check logs in ~/jarvis_logs/"
if [ -f ~/jarvis_sync/config/primary_tailscale_ip.txt ]; then
    echo "API: http://$(cat ~/jarvis_sync/config/primary_tailscale_ip.txt):8080"
fi
echo "Syncthing GUI: http://127.0.0.1:8384"
STARTEOF
chmod +x "$HOME/start_jarvis.sh"

# Stop script
cat > "$HOME/stop_jarvis.sh" << 'STOPEOF'
#!/bin/bash
# Stop all Jarvis processes
pkill -f "syncthing.*jarvis_sync" 2>/dev/null && echo "Stopped Syncthing"
pkill -f "tailscaled.*jarvis_sync" 2>/dev/null && echo "Stopped Tailscale"
pkill -f "ollama serve" 2>/dev/null && echo "Stopped Ollama"
pkill -f "core.api" 2>/dev/null && echo "Stopped API"
pkill -f "main.py --mode wake" 2>/dev/null && echo "Stopped Voice"
echo "Jarvis stopped"
STOPEOF
chmod +x "$HOME/stop_jarvis.sh"

# ---- 11. Final Verification ----
echo "[11/11] Final verification..."

echo ""
echo "============================================"
echo "  SETUP COMPLETE!"
echo "============================================"
echo ""
echo "NEXT STEPS (REQUIRED):"
echo "1. Authenticate Tailscale:"
echo "   - Visit the URL shown during setup"
echo "   - Or run: tailscale up --socket=$SYNC_BASE/tailscale.sock"
echo ""
echo "2. Open Syncthing GUI: http://127.0.0.1:8384"
echo "   - Note your Device ID (for secondary devices)"
echo "   - Accept folder shares from secondary devices"
echo ""
echo "3. Install Termux:Boot from F-Droid"
echo "   - Enable 'Run at boot' in Termux:Boot settings"
echo ""
echo "4. Disable battery optimization for Termux:"
echo "   Settings → Apps → Termux → Battery → Unrestricted"
echo ""
echo "5. Acquire wakelock in Termux notification"
echo ""
echo "TO START MANUALLY:"
echo "   ~/start_jarvis.sh"
echo ""
echo "TO STOP:"
echo "   ~/stop_jarvis.sh"
echo ""
echo "LOGS: ~/jarvis_logs/"
echo "CONFIG: ~/jarvis_sync/config/"
echo "MEMORY: ~/jarvis_sync/memory/"
echo "BACKUP: $BACKUP_DIR (if created)"