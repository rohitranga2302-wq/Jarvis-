#!/bin/bash
# Jarvis Uninstall Script
# Removes Jarvis installation but preserves user data by default

set -e

INSTALL_DIR="$HOME/Jarvis--main"
SYNC_BASE="$HOME/jarvis_sync"
LOG_DIR="$HOME/jarvis_logs"
BACKUP_DIR="$HOME/jarvis_backup_$(date +%Y%m%d_%H%M%S)"

echo "============================================"
echo "  JARVIS UNINSTALLER"
echo "============================================"
echo ""

# Parse arguments
PRESERVE_DATA=true
FORCE=false

for arg in "$@"; do
    case $arg in
        --purge)
            PRESERVE_DATA=false
            shift
            ;;
        --force)
            FORCE=true
            shift
            ;;
        --help)
            echo "Usage: ./uninstall.sh [--purge] [--force]"
            echo ""
            echo "Options:"
            echo "  --purge    Remove ALL data including memory, config, and sync folders"
            echo "  --force    Skip confirmation prompts"
            echo ""
            echo "By default, user data (memory, config, passphrase, Syncthing data) is preserved."
            exit 0
            ;;
    esac
done

# Confirmation
if [[ "$FORCE" != "true" ]]; then
    echo "This will remove Jarvis installation from: $INSTALL_DIR"
    if [[ "$PRESERVE_DATA" == "true" ]]; then
        echo "User data will be PRESERVED in:"
        echo "  - $SYNC_BASE (memory, config, security)"
        echo "  - $LOG_DIR (logs)"
    else
        echo "WARNING: --purge specified - ALL data will be DELETED including:"
        echo "  - $SYNC_BASE"
        echo "  - $LOG_DIR"
        echo "  - Termux boot scripts"
    fi
    echo ""
    read -p "Continue? (y/N): " -n 1 -r
    echo ""
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        echo "Cancelled."
        exit 0
    fi
fi

# Stop running processes
echo ""
echo "Stopping Jarvis processes..."
pkill -f "syncthing.*jarvis_sync" 2>/dev/null && echo "  Stopped Syncthing"
pkill -f "tailscaled.*jarvis_sync" 2>/dev/null && echo "  Stopped Tailscale"
pkill -f "ollama serve" 2>/dev/null && echo "  Stopped Ollama"
pkill -f "core.api" 2>/dev/null && echo "  Stopped API server"
pkill -f "main.py" 2>/dev/null && echo "  Stopped Jarvis CLI/Voice"

# Backup if preserving data
if [[ "$PRESERVE_DATA" == "true" ]] && ([[ -d "$INSTALL_DIR" ]] || [[ -d "$SYNC_BASE" ]]); then
    echo ""
    echo "Backing up user data to $BACKUP_DIR..."
    mkdir -p "$BACKUP_DIR"
    [[ -d "$SYNC_BASE" ]] && cp -r "$SYNC_BASE" "$BACKUP_DIR/" && echo "  Backed up sync data"
    [[ -d "$LOG_DIR" ]] && cp -r "$LOG_DIR" "$BACKUP_DIR/" && echo "  Backed up logs"
    [[ -f "$HOME/start_jarvis.sh" ]] && cp "$HOME/start_jarvis.sh" "$BACKUP_DIR/" && echo "  Backed up start script"
    [[ -f "$HOME/stop_jarvis.sh" ]] && cp "$HOME/stop_jarvis.sh" "$BACKUP_DIR/" && echo "  Backed up stop script"
    [[ -f "$HOME/.termux/boot/jarvis_primary.sh" ]] && cp "$HOME/.termux/boot/jarvis_primary.sh" "$BACKUP_DIR/" && echo "  Backed up boot script (primary)"
    [[ -f "$HOME/.termux/boot/jarvis_secondary.sh" ]] && cp "$HOME/.termux/boot/jarvis_secondary.sh" "$BACKUP_DIR/" && echo "  Backed up boot script (secondary)"
    echo "  Backup complete."
fi

# Remove installation directory
if [[ -d "$INSTALL_DIR" ]]; then
    echo ""
    echo "Removing installation directory: $INSTALL_DIR"
    rm -rf "$INSTALL_DIR"
    echo "  Removed."
fi

# Remove startup scripts
echo ""
echo "Removing startup scripts..."
[[ -f "$HOME/start_jarvis.sh" ]] && rm "$HOME/start_jarvis.sh" && echo "  Removed start_jarvis.sh"
[[ -f "$HOME/start_jarvis_api.sh" ]] && rm "$HOME/start_jarvis_api.sh" && echo "  Removed start_jarvis_api.sh"
[[ -f "$HOME/stop_jarvis.sh" ]] && rm "$HOME/stop_jarvis.sh" && echo "  Removed stop_jarvis.sh"
[[ -f "$HOME/start_jarvis_voice.sh" ]] && rm "$HOME/start_jarvis_voice.sh" && echo "  Removed start_jarvis_voice.sh"
[[ -f "$HOME/start_jarvis_wake.sh" ]] && rm "$HOME/start_jarvis_wake.sh" && echo "  Removed start_jarvis_wake.sh"

# Remove Termux boot scripts
[[ -f "$HOME/.termux/boot/jarvis_primary.sh" ]] && rm "$HOME/.termux/boot/jarvis_primary.sh" && echo "  Removed boot script (primary)"
[[ -f "$HOME/.termux/boot/jarvis_secondary.sh" ]] && rm "$HOME/.termux/boot/jarvis_secondary.sh" && echo "  Removed boot script (secondary)"

# Purge data if requested
if [[ "$PRESERVE_DATA" != "true" ]]; then
    echo ""
    echo "Purging user data..."
    [[ -d "$SYNC_BASE" ]] && rm -rf "$SYNC_BASE" && echo "  Removed $SYNC_BASE"
    [[ -d "$LOG_DIR" ]] && rm -rf "$LOG_DIR" && echo "  Removed $LOG_DIR"
fi

# Remove Python cache
echo ""
echo "Cleaning Python cache..."
find "$HOME" -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
find "$HOME" -name "*.pyc" -delete 2>/dev/null || true
echo "  Done."

echo ""
echo "============================================"
echo "  UNINSTALL COMPLETE"
echo "============================================"
echo ""

if [[ "$PRESERVE_DATA" == "true" ]]; then
    echo "User data preserved in:"
    echo "  - $SYNC_BASE"
    echo "  - $LOG_DIR"
    echo ""
    echo "Backup saved to: $BACKUP_DIR"
    echo ""
    echo "To reinstall: run install.sh again"
else
    echo "All Jarvis data has been removed."
    echo ""
    echo "To reinstall: run install.sh again"
fi
