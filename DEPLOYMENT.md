# Jarvis Android/Termux Deployment Guide

## Prerequisites

- Android device with Termux installed (from F-Droid recommended)
- Termux:API app installed (from F-Droid or Play Store)
- Storage permission granted to Termux
- Microphone permission granted to Termux
- Notifications permission granted to Termux:API

## Quick Start (Single Device)

```bash
# In Termux:
pkg update && pkg upgrade -y
pkg install -y termux-api python git
termux-setup-storage

# Clone and setup
git clone <your-repo-url> ~/jarvis
cd ~/jarvis
./setup-termux.sh

# Set up owner passphrase
python3 -c "from security.auth import setup_passphrase; setup_passphrase()"

# Run
./start_jarvis.sh        # CLI mode
./start_jarvis_voice.sh  # Voice mode
./start_jarvis_wake.sh   # Wake word mode
```

## Multi-Device Mesh Setup (NEW)

Jarvis now supports a **multi-device mesh** with:
- **Primary device**: Runs full model (qwen2.5:1.5b), API server, SQLite primary
- **Secondary devices**: Run tiny model (qwen2.5:0.5b), fallback to primary API
- **Syncthing**: Syncs memory database, config, and security between devices
- **Tailscale**: Secure mesh VPN for remote API access

### Hardware Requirements

| Role | Device | RAM | Model |
|------|--------|-----|-------|
| Primary | OnePlus Nord CE2 (or similar) | 6-8GB | qwen2.5:1.5b |
| Secondary | Any Android (even low-end) | 2-4GB | qwen2.5:0.5b |

### Primary Device Setup

```bash
# On primary device (OnePlus Nord CE2)
cd ~/jarvis

# Run primary startup script (starts everything)
./start_jarvis_primary.sh

# This starts:
# 1. Syncthing (syncs memory/config/security)
# 2. Tailscale (mesh VPN)
# 3. Ollama with qwen2.5:1.5b
# 4. Jarvis API Server (port 8080, exposed via Tailscale)
# 5. Jarvis Voice Assistant (wake word mode)
```

### Secondary Device Setup

```bash
# On secondary device(s)
cd ~/jarvis

# Run secondary startup script
./start_jarvis_secondary.sh

# This starts:
# 1. Syncthing (syncs from primary)
# 2. Tailscale (joins same tailnet)
# 3. Ollama with qwen2.5:0.5b (tiny model)
# 4. Jarvis Voice Assistant (wake word mode, falls back to primary API)
```

### API-Only Mode (Headless/Server)

```bash
# For a dedicated API server (no voice)
./start_jarvis_api_only.sh
```

### Device Pairing Process

1. **Run primary setup first** - it generates device IDs and Tailscale IP
2. **Run secondary setup** - it discovers primary via Tailscale
3. **Syncthing auto-discovers** - devices connect via local LAN or Tailscale
4. **Accept folder shares** - Syncthing GUI (http://127.0.0.1:8384) on each device

### Verifying Multi-Device Setup

```bash
# On any device, check device registry
python3 -c "
from tools.multi_device import create_device_registry, DeviceRole
reg = create_device_registry(role=DeviceRole.SECONDARY)
for d in reg.get_all_devices():
    print(f'{d.name} ({d.role.value}): {d.status.value} - {d.tailscale_ip}')
"

# Check Tailscale peers
tailscale status --peers

# Check Syncthing status
curl -H "X-API-Key: $(cat ~/jarvis_sync/.api_key)" http://127.0.0.1:8384/rest/system/connections
```

## Required Termux:API Commands

| Feature | Termux:API Command |
|---------|-------------------|
| Speech to Text | `termux-speech-to-text` |
| Text to Speech | `termux-tts-speak` |
| Notifications | `termux-notification` |
| Vibration | `termux-vibrate` |
| Toast Messages | `termux-toast` |
| Battery Status | `termux-battery-status` |
| WiFi Info | `termux-wifi-connectioninfo` |
| Open Apps | `termux-open` |
| Contacts | `termux-contact-list` |
| SMS | `termux-sms-list` |
| Calendar | `termux-calendar-list` |
| Sensors | `termux-sensor` |

## Optional: MacroDroid Integration

For Android automation via MacroDroid:
1. Install MacroDroid app
2. Grant MacroDroid necessary permissions
3. Create macros in MacroDroid
4. Use Jarvis tools: `macrodroid_trigger`, `macrodroid_list`, etc.

## Local LLM with Ollama

```bash
# Install Ollama (requires root or proot-distro)
curl -fsSL https://ollama.com/install.sh | sh

# Or use proot-distro for non-root:
pkg install proot-distro
proot-distro install ubuntu
proot-distro login ubuntu -- bash -c "curl -fsSL https://ollama.com/install.sh | sh"

# Start Ollama server
ollama serve &

# Pull models
ollama pull qwen2.5:1.5b      # Primary model
ollama pull qwen2.5:0.5b      # Tiny model for secondary devices
```

## Project Structure

```
jarvis/
├── main.py                     # Entry point (cli/voice/wake/api modes)
├── config.py                   # Configuration management (battery-optimized)
├── requirements.txt            # Core dependencies
├── requirements-android.txt    # Android dependencies
├── setup-termux.sh             # Termux setup script
├── start_jarvis.sh             # CLI startup
├── start_jarvis_voice.sh       # Voice mode startup
├── start_jarvis_wake.sh        # Wake word startup
├── start_jarvis_primary.sh     # Multi-device primary startup
├── start_jarvis_secondary.sh   # Multi-device secondary startup
├── start_jarvis_api_only.sh    # API-only headless startup
├── stop_jarvis.sh              # Stop all Jarvis processes
├── DEPLOYMENT.md               # This file
├── syncthing/                  # Syncthing configuration
│   ├── config.xml              # Syncthing config template
│   └── sync_setup.sh           # Syncthing setup script
├── tailscale/                  # Tailscale integration
│   ├── tailscale_setup.sh      # Tailscale setup script
│   └── tailscale_service.py    # Tailscale management
├── core/
│   ├── assistant.py            # Main assistant logic
│   ├── brain.py                # Ollama AI integration (hybrid LLM routing)
│   ├── cache.py                # Smart caching layer (AI, memory, tools)
│   ├── profiler.py             # Performance profiling
│   └── api.py                  # REST API + WebSocket server
├── memory/
│   ├── store.py                # SQLite memory storage
│   └── smart.py                # Importance scoring
├── security/
│   ├── auth.py                 # PBKDF2 passphrase auth
│   ├── permissions.py          # Owner/Guest permissions
│   └── session.py              # Session management
├── voice/
│   ├── loop.py                 # Async voice loop with interruption
│   ├── wake_word.py            # Lightweight wake word detection
│   └── audio_analysis.py       # Humming/song recognition (no ML)
├── tools/
│   ├── base.py                 # Tool framework
│   ├── android.py              # Termux:API tools
│   ├── system.py               # System tools (battery, polling, status)
│   ├── macrodroid.py           # MacroDroid integration
│   ├── chaining.py             # Multi-step tool chains
│   ├── reminders.py            # Proactive reminders
│   ├── agents.py               # Context-aware agents
│   ├── plugin.py               # Plugin system
│   ├── web_search.py           # DuckDuckGo web search
│   ├── files.py                # Sandboxed file operations
│   ├── code_exec.py            # Sandboxed Python code execution
│   ├── sensors.py              # Android sensors (GPS, accelerometer, etc.)
│   ├── awareness.py            # Proactive awareness engine
│   └── multi_device/           # Multi-device mesh tools
│       ├── device_registry.py  # Device discovery & status
│       └── conflict_resolver.py # SQLite conflict resolution
├── plugins/                    # Plugin directory
│   └── example_plugin/         # Example plugin
├── web_ui/                     # Web UI frontend
│   └── index.html              # Modern responsive chat interface
└── tests/                      # Unit tests (172+ tests)
```

## Key Features

### Phase A: Stabilize ✓
- CLI, voice, and wake word modes
- Configuration management
- SQLite memory with importance scoring
- PBKDF2 owner authentication
- Comprehensive test suite

### Phase B: Voice Improvements ✓
- Async voice loop with interruption support
- Lightweight wake word detection (no heavy ML deps)

### Phase C: Tools & Android Integration ✓
- Termux:API tools (battery, WiFi, notifications, etc.)
- MacroDroid integration
- System tools (time, date, shell commands)
- Permission-based tool access

### Phase D: Memory Enhancement ✓
- Importance-based memory ordering
- Conversation history tracking
- Relevant memory retrieval

### Phase E: Security Hardening ✓
- Session management
- Role-based permissions (Owner/Guest)
- PBKDF2-HMAC-SHA256 passphrase

### Phase F: Advanced Intelligence ✓
- **Tool Chaining**: Multi-step workflows with context passing
- **Proactive Reminders**: Natural language scheduling with notifications
- **Context-Aware Agents**: Specialized agents for research, Android control, productivity, system

### Speed & Efficiency Optimizations ✓
- **Async Brain with Streaming**: `ask_ai_async()`, `ask_ai_stream()` for non-blocking LLM calls
- **Smart Caching Layer**: Three caches (AI responses, memory queries, tool results) with TTL+LRU eviction
- **Model Optimization Config**: `ollama_num_ctx`, `ollama_num_predict`, `ollama_num_gpu`, `ollama_num_thread`, `ollama_stream`
- **Parallel Tool Execution**: Batched parallel tool execution (configurable `max_parallel_tools=4`)
- **Performance Profiling**: `@profiled` decorator and context manager with per-function statistics

### Humane/Analytic AI Enhancements ✓
- **Enhanced Brain Prompts**: Metacognition, reasoning framework, emotional intelligence
- **ReasoningTrace**: Step-by-step reasoning with timing and confidence scores
- **`ask_ai_with_trace()`**: Returns answer + full reasoning trace

### Plugin System ✓
- **PluginManager**: Dynamic discovery, load/unload/reload of plugins
- **Plugin Tools**: `plugin_list`, `plugin_load`, `plugin_unload`, `plugin_reload` (owner-only)
- **Example Plugin**: Weather, timezone, Unix time, calculator tools

### New Core Tools ✓
- **Web Search** (`web_search`): DuckDuckGo HTML scraping with fallback selectors
- **File Operations** (`file_ops`): Sandboxed read/write/list/delete/copy/move/mkdir with path traversal protection
- **Code Execution** (`code_exec`): Python sandbox with restricted builtins/imports, process isolation option
- **Android Sensors** (`sensor`, `contacts`, `sms`, `calendar`, `media`): Termux:API sensor integration
- **REST API** (`core/api.py`): aiohttp server with chat, memory, tools, config, profiling, cache, WebSocket endpoints
- **Web UI** (`web_ui/index.html`): Modern responsive HTML/JS frontend with streaming chat, mode selector, tools panel

### Battery-First Optimizations ✓
- **Config** (`config.py`): Reduced context (1024), predict tokens (128), threads (2), GPU (0)
- **Smart Caching**: 600s TTL, 500 max entries
- **Battery-Aware Pausing**: At 20%/10%, configurable polling intervals
- **Sequential Tool Execution**: Disabled parallel tools for battery savings
- **Log Level**: WARNING to reduce I/O

### Humming/Song Recognition ✓
- **AudioAnalyzer** (`voice/audio_analysis.py`): Records via `termux-microphone-record`, extracts features (RMS, ZCR, pitch via autocorrelation, spectral centroid)
- **Humming Detection**: Stable pitch 80-400Hz, moderate energy, low ZCR, high pitch stability
- **Threshold**: 3 repetitions → suggestion ("Want me to identify/play?")
- **5min cooldown** between suggestions

### Proactive Awareness ✓
- **AwarenessEngine** (`tools/awareness.py`): Audio patterns + routine learning + sensor awareness
- **Routine Learning**: Tracks actions by hour → suggests at usual times
- **Battery Awareness**: Auto-enables power saving, notifies user
- **Suggestion System**: Priority-based, dismissible, executable actions

### Continuous Voice Listening ✓
- **Wake Word Mode**: "Jarvis", "Hey Jarvis", "OK Jarvis"
- **Background Humming Detection**: During voice mode
- **Battery-Aware Pausing**: Before each listen cycle
- **Interruption Support**: User can interrupt anytime

### Android Sensors ✓ (5 tools)
- `sensor` (guest): accelerometer, gyroscope, light, proximity, GPS, battery, WiFi, cellular
- `contacts` (owner): list/search/get
- `sms` (owner): send/list inbox/sent
- `calendar` (owner): list/today/upcoming
- `media` (guest): play/pause/next/prev/volume/info

### System Tools ✓ (4 new tools)
- `battery_saver` (owner): enable/disable power saving with threshold
- `reduce_polling` (system): internal voice loop control
- `system_status` (guest): battery, memory, performance dashboard
- `get_battery_level` (guest): cached battery check

### Multi-Device Mesh ✓ (NEW)
- **Syncthing**: Auto-syncs `memory/jarvis_memory.db` + `jarvis_config.json` + `security/owner.phrase`
- **Tailscale**: Secure mesh VPN for remote API access
- **Hybrid LLM Routing**: Primary runs qwen2.5:1.5b, secondaries run qwen2.5:0.5b or fallback to primary API
- **Device Registry**: `tools/multi_device/device_registry.py` - register/discover devices, sync status
- **Conflict Resolution**: Last-write-wins + vector clocks for SQLite sync conflicts
- **Startup Scripts**: `start_jarvis_primary.sh`, `start_jarvis_secondary.sh`, `start_jarvis_api_only.sh`

## Voice Commands

- `hello` / `hi` - Greeting
- `time` / `date` - Current time/date
- `remember <info>` - Store memory
- `recall` - List memories
- `search <keyword>` - Search memories
- `update <old> | <new>` - Update memory
- `forget <keyword>` - Delete memory
- `status` - System status
- `tools` - List available tools
- `tool <name> [args]` - Execute tool
- `activate owner mode` - Authenticate as owner
- `logout` - Return to guest mode
- `exit` / `quit` - Shutdown

## New Tool Commands

```bash
# Web search
tool web_search query="Python async tutorial" max_results=5

# File operations
tool file_ops operation=write path=notes.txt content="Hello World"
tool file_ops operation=read path=notes.txt
tool file_ops operation=list path=.
tool file_ops operation=delete path=old_file.txt

# Code execution (Owner only)
tool code_exec code="print(sum(range(100)))" timeout=5

# Android sensors
tool sensor sensor=accelerometer action=read
tool sensor sensor=gps action=read
tool sensor sensor=list
tool contacts action=list
tool contacts action=search query="John"
tool sms action=inbox
tool calendar action=today
tool media action=play

# Plugin management (Owner only)
tool plugin_list
tool plugin_load name=example_plugin
tool plugin_unload name=example_plugin
tool plugin_reload name=example_plugin

# Plugin tools (after loading example_plugin)
tool weather location="London,UK"
tool timezone timezone_str="America/New_York"
tool unix_time action=now
tool unix_time action=from_unix value="0"
tool calc operation=add a=5 b=3

# Multi-device tools
tool device_list
tool device_status device_id=<id>
tool sync_status
```

## Advanced Tool Examples

```bash
# Set reminder
tool remind message="Take a break" when="in 10 minutes"

# List reminders
tool reminders_list

# Run agent
tool agent_auto task="Check battery and notify if low"

# Create tool chain (save first, then execute)
tool chain_save name=morning_check chain_json='{"steps":[{"tool_name":"get_battery_level"},{"tool_name":"get_wifi_status"}]}'
tool chain_execute chain_json='{"steps":[{"tool_name":"get_time"},{"tool_name":"get_date"}]}'

# MacroDroid
tool macrodroid_list
tool macrodroid_trigger macro_name="Morning Routine"

# Web search
tool web_search query="Termux:API commands" max_results=3

# File operations
tool file_ops operation=write path=test.txt content="Hello from Jarvis"
tool file_ops operation=read path=test.txt

# Code execution
tool code_exec code="import json; print(json.dumps({'status': 'ok'}))"

# Sensors
tool sensor sensor=battery action=read
tool contacts action=list
tool media action=info
```

## Troubleshooting

### Voice not working
- Ensure Termux:API app is installed and running
- Grant microphone permission to Termux
- Run `termux-api-start` in Termux

### Ollama connection failed
- Ensure `ollama serve` is running
- Check config.py for correct Ollama URL
- Try `ollama pull qwen2.5:1.5b` to download model

### MacroDroid tools not working
- Ensure MacroDroid app is installed
- Grant MacroDroid necessary permissions
- Check macro names match exactly

### Wake word not detecting
- Uses lightweight STT polling (no Porcupine)
- May have higher latency than dedicated wake word engines
- Consider installing pvporcupine if available for your architecture

### Syncthing not syncing
- Check both devices are on same network or Tailscale
- Verify folder sharing accepted in Syncthing GUI (port 8384)
- Check Syncthing logs: `syncthing -home=~/jarvis_sync -logflags=0`

### Tailscale not connecting
- Ensure both devices authenticated to same tailnet
- Check `tailscale status` for peer visibility
- Verify firewall allows UDP 41641

### Hybrid LLM not routing correctly
- Check device role in `JARVIS_DEVICE_ROLE` env var
- Verify primary IP in `~/jarvis_sync/config/primary_tailscale_ip.txt`
- Check Ollama models: `ollama list`

## Testing

Run all tests:
```bash
python3 -m pytest tests/ -v
```

Run specific test modules:
```bash
python3 -m pytest tests/test_plugins.py -v
python3 -m pytest tests/test_sensors.py -v
python3 -m pytest tests/test_web_search.py -v
python3 -m pytest tests/test_files.py -v
python3 -m pytest tests/test_code_exec.py -v
python3 -m pytest tests/test_api.py -v
```

## Security Notes

- Owner passphrase uses PBKDF2-HMAC-SHA256 with 200,000 iterations
- Passphrase stored in `~/jarvis/security/owner.phrase` (chmod 600)
- Guest mode has limited permissions
- Sensitive tools require owner authentication
- Memory database is local SQLite (synced via Syncthing)
- Tailscale provides encrypted mesh VPN (WireGuard-based)
- Syncthing uses TLS for sync transport

## Upgrading

```bash
cd ~/jarvis
git pull
pip install -r requirements-android.txt
python3 -m pytest tests/ -v
```

## REST API & Web UI

Start the API server:
```bash
python3 -m core.api
# Or: ./start_jarvis_api.sh
```

API will be available at `http://localhost:8080` (or `http://<tailscale-ip>:8080` via mesh)

Web UI will be available at `http://localhost:8080/`

### API Endpoints

- `GET /health` - Health check
- `GET /api/status` - System status
- `GET /api/config` - Configuration
- `POST /api/chat` - Chat with AI (streaming support)
- `POST /api/tools/execute` - Execute a tool
- `GET /api/tools` - List available tools
- `GET /api/memory` - Get memories
- `POST /api/memory` - Add memory
- `GET /api/cache/stats` - Cache statistics
- `POST /api/cache/invalidate` - Invalidate cache
- `GET /api/profile` - Performance profiling data
- `WS /api/ws` - WebSocket for real-time chat

### Multi-Device API Access

From secondary device or remote:
```bash
# Get primary IP from synced config
PRIMARY_IP=$(cat ~/jarvis_sync/config/primary_tailscale_ip.txt)

# Use API
curl -X POST http://$PRIMARY_IP:8080/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello from secondary device"}'
```