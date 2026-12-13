#!/bin/bash
# ============================================
# JARVIS SECONDARY DEVICE SETUP - Android Phone/Tablet
# Run this ON SECONDARY DEVICE in Termux
# REPOSITORY: https://github.com/rohitranga2302-wq/Jarvis-.git
# ============================================

set -euo pipefail

echo "============================================"
echo "  JARVIS SECONDARY DEVICE SETUP"
echo "  Repository: https://github.com/rohitranga2302-wq/Jarvis-.git"
echo "============================================"
echo ""

JARVIS_DIR="$HOME/Jarvis--main"
SYNC_BASE="$HOME/jarvis_sync"
LOG_DIR="$HOME/jarvis_logs"
BACKUP_DIR="$HOME/jarvis_backup_$(date +%Y%m%d_%H%M%S)"

# ---- 0. Backup existing installation ----
if [ -d "$JARVIS_DIR" ] || [ -d "$SYNC_BASE" ]; then
    echo "[0/10] Backing up existing installation to $BACKUP_DIR..."
    mkdir -p "$BACKUP_DIR"
    [ -d "$JARVIS_DIR" ] && cp -r "$JARVIS_DIR" "$BACKUP_DIR/"
    [ -d "$SYNC_BASE" ] && cp -r "$SYNC_BASE" "$BACKUP_DIR/"
    [ -f "$HOME/start_jarvis.sh" ] && cp "$HOME/start_jarvis.sh" "$BACKUP_DIR/"
    [ -f "$HOME/stop_jarvis.sh" ] && cp "$HOME/stop_jarvis.sh" "$BACKUP_DIR/"
    [ -f "$HOME/.termux/boot/jarvis_secondary.sh" ] && cp "$HOME/.termux/boot/jarvis_secondary.sh" "$BACKUP_DIR/"
    echo "  Backup complete."
fi

# ---- 1. Termux Base Setup ----
echo "[1/10] Updating Termux packages..."
pkg update -y && pkg upgrade -y

echo "[2/10] Installing required packages..."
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
echo "[3/10] Setting up storage access..."
termux-setup-storage

# ---- 4. Clone Jarvis Repository ----
echo "[4/10] Cloning Jarvis repository..."
if [ -d "$JARVIS_DIR/.git" ]; then
    echo "  Repository exists, pulling latest..."
    cd "$JARVIS_DIR" && git fetch && git stash push -u -m "auto-stash $(date)" && git pull origin main
else
    git clone https://github.com/rohitranga2302-wq/Jarvis-.git "$JARVIS_DIR" || {
        echo "Git clone failed, trying with token..."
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
echo "[5/10] Installing Python dependencies..."
cd "$JARVIS_DIR"
pip install --upgrade pip
pip install -r requirements-android.txt

# ---- 6. Ollama Installation (ARM64 - tiny model only) ----
echo "[6/10] Installing Ollama (tiny model)..."

if proot-distro login ubuntu -- which ollama >/dev/null 2>&1; then
    echo "  Ollama already installed in proot-distro"
else
    echo "  Installing Ollama in proot-distro Ubuntu..."
    if ! proot-distro list | grep -q "ubuntu"; then
        proot-distro install ubuntu
    fi
    
    OLLAMA_INSTALL_DIR="$JARVIS_DIR/ollama_install"
    mkdir -p "$OLLAMA_INSTALL_DIR"
    cat > "$OLLAMA_INSTALL_DIR/install_ollama.sh" << 'EOF'
#!/bin/bash
set -e
if curl -fsSL https://ollama.com/install.sh | sh; then
    echo "Official install succeeded"
else
    echo "Official install failed, trying direct ARM64 binary..."
    cd "$OLLAMA_INSTALL_DIR"
    curl -fsSL -O https://github.com/ollama/ollama/releases/latest/download/ollama-linux-arm64.tgz
    tar -xzf ollama-linux-arm64.tgz
    mv ollama /usr/local/bin/
    chmod +x /usr/local/bin/ollama
fi

ollama serve &
sleep 8

# Only pull tiny model for secondary
for attempt in 1 2 3; do
    if ollama pull qwen3.5:0.5b-q4_K_M; then
        echo "Pulled qwen3.5:0.5b-q4_K_M"
        break
    else
        echo "Attempt $attempt failed, retrying..."
        sleep 5
    fi
done

pkill -f "ollama serve" || true
EOF
    chmod +x "$OLLAMA_INSTALL_DIR/install_ollama.sh"
    proot-distro login ubuntu -- bash "$OLLAMA_INSTALL_DIR/install_ollama.sh"
fi

# Verify model exists
proot-distro login ubuntu -- ollama list

# ---- 7. Syncthing Setup ----
echo "[7/10] Setting up Syncthing..."
mkdir -p "$SYNC_BASE/memory" "$SYNC_BASE/config" "$SYNC_BASE/security"

# Run syncthing setup as secondary (will prompt for primary device ID)
echo "  Run Syncthing setup - you'll need the PRIMARY device's Syncthing Device ID"
bash "$JARVIS_DIR/syncthing/sync_setup.sh" secondary

# Start Syncthing briefly to initialize
syncthing -home="$SYNC_BASE" -no-browser -gui-address="127.0.0.1:8384" &
SYNCTHING_PID=$!
sleep 5
kill $SYNCTHING_PID 2>/dev/null || true
sleep 1

# ---- 8. Tailscale Setup ----
echo "[8/10] Setting up Tailscale..."
tailscaled --state="$SYNC_BASE/tailscale.state" --socket="$SYNC_BASE/tailscale.sock" &
sleep 3

echo "  Authenticating Tailscale (visit the URL shown)..."
tailscale up --accept-dns=false --accept-routes=false --socket="$SYNC_BASE/tailscale.sock"
TAILSCALE_IP=$(tailscale ip -4 --socket="$SYNC_BASE/tailscale.sock" 2>/dev/null | head -1)
if [ -n "$TAILSCALE_IP" ]; then
    echo "  Secondary Tailscale IP: $TAILSCALE_IP"
else
    echo "  WARNING: Tailscale IP not yet assigned"
fi

# Get primary IP from synced config (if available)
PRIMARY_IP_FILE="$SYNC_BASE/config/primary_tailscale_ip.txt"
if [ -f "$PRIMARY_IP_FILE" ]; then
    PRIMARY_IP=$(cat "$PRIMARY_IP_FILE")
    echo "  Primary API: http://$PRIMARY_IP:8080"
else
    echo "  Primary IP not yet synced - will discover via Tailscale peers"
fi

pkill -f "tailscaled.*jarvis_sync" 2>/dev/null || true

# ---- 9. Owner Passphrase (synced from primary) ----
echo "[9/10] Checking owner passphrase..."
cd "$JARVIS_DIR"
if [ -f "$SYNC_BASE/security/owner.phrase" ]; then
    echo "  Owner passphrase synced from primary"
    cp "$SYNC_BASE/security/owner.phrase" "$JARVIS_DIR/security/owner.phrase" 2>/dev/null || true
else
    echo "  WARNING: No owner passphrase found - will sync from primary via Syncthing"
fi

# ---- 10. Auto-start Configuration ----
echo "[10/10] Configuring auto-start..."

mkdir -p "$HOME/.termux/boot"
cat > "$HOME/.termux/boot/jarvis_secondary.sh" << 'BOOTEOF'
#!/bin/bash
# Auto-start Jarvis Secondary on Termux boot
set -euo pipefail

SYNC_BASE="$HOME/jarvis_sync"
JARVIS_DIR="$HOME/Jarvis--main"
LOG_DIR="$HOME/jarvis_logs"

mkdir -p "$LOG_DIR"

echo "$(date): Starting Jarvis Secondary..." >> "$LOG_DIR/boot.log"

# Start Syncthing
syncthing -home="$SYNC_BASE" -no-browser -gui-address="127.0.0.1:8384" >> "$LOG_DIR/syncthing.log" 2>&1 &
sleep 3

# Start Tailscale
tailscaled --state="$SYNC_BASE/tailscale.state" --socket="$SYNC_BASE/tailscale.sock" >> "$LOG_DIR/tailscale.log" 2>&1 &
sleep 2
tailscale up --accept-dns=false --accept-routes=false --socket="$SYNC_BASE/tailscale.sock" >> "$LOG_DIR/tailscale.log" 2>&1

# Start Ollama (tiny model)
proot-distro login ubuntu -- bash -c "OLLAMA_HOST=0.0.0.0:11434 ollama serve" >> "$LOG_DIR/ollama.log" 2>&1 &
sleep 8

# Start Jarvis Voice (wake word mode) - will fallback to primary API
cd "$JARVIS_DIR"
export JARVIS_DEVICE_ROLE=secondary
export JARVIS_PRIMARY_IP=$(cat "$SYNC_BASE/config/primary_tailscale_ip.txt" 2>/dev/null || echo "")
export JARVIS_TAILSCALE_IP=$(tailscale ip -4 --socket="$SYNC_BASE/tailscale.sock" 2>/dev/null | head -1)
python main.py --mode wake >> "$LOG_DIR/voice.log" 2>&1 &

echo "$(date): Jarvis Secondary auto-started" >> "$LOG_DIR/boot.log"
BOOTEOF

chmod +x "$HOME/.termux/boot/jarvis_secondary.sh"

# Manual start script
cat > "$HOME/start_jarvis.sh" << 'STARTEOF'
#!/bin/bash
bash "$HOME/.termux/boot/jarvis_secondary.sh"
echo "Jarvis Secondary started! Check logs in ~/jarvis_logs/"
if [ -f ~/jarvis_sync/config/primary_tailscale_ip.txt ]; then
    echo "Primary API: http://$(cat ~/jarvis_sync/config/primary_tailscale_ip.txt):8080"
fi
echo "Syncthing GUI: http://127.0.0.1:8384"
STARTEOF
chmod +x "$HOME/start_jarvis.sh"

# Stop script
cat > "$HOME/stop_jarvis.sh" << 'STOPEOF'
#!/bin/bash
pkill -f "syncthing.*jarvis_sync" 2>/dev/null && echo "Stopped Syncthing"
pkill -f "tailscaled.*jarvis_sync" 2>/dev/null && echo "Stopped Tailscale"
pkill -f "ollama serve" 2>/dev/null && echo "Stopped Ollama"
pkill -f "main.py --mode wake" 2>/dev/null && echo "Stopped Voice"
echo "Jarvis stopped"
STOPEOF
chmod +x "$HOME/stop_jarvis.sh"

echo ""
echo "============================================"
echo "  SECONDARY SETUP COMPLETE!"
echo "============================================"
echo ""
echo "NEXT STEPS:"
echo "1. Authenticate Tailscale (same tailnet as primary)"
echo "2. Open Syncthing GUI: http://127.0.0.1:8384"
echo "   - Accept folder shares FROM primary device"
echo "   - Primary Device ID was needed during setup"
echo "3. Install Termux:Boot from F-Droid, enable 'Run at boot'"
echo "4. Disable battery optimization for Termux"
echo "5. Acquire wakelock in Termux notification"
echo ""
echo "TO START: ~/start_jarvis.sh"
echo "TO STOP:  ~/stop_jarvis.sh"
echo ""
echo "LOGS: ~/jarvis_logs/"
echo "BACKUP: $BACKUP_DIR (if created)"