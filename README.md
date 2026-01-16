<p align="center">
  <img src="https://raw.githubusercontent.com/anthropics/claude-code/main/assets/claude-code-icon.png" alt="GesturePilot" width="120" height="120">
</p>

<h1 align="center">GesturePilot</h1>

<p align="center">
  <strong>Jarvis Voice Control for Claude Code - Say "Hey Jarvis" and code hands-free</strong>
</p>

<p align="center">
  <a href="#features">Features</a> •
  <a href="#quick-start">Quick Start</a> •
  <a href="#usage">Usage</a> •
  <a href="#how-it-works">How It Works</a> •
  <a href="#configuration">Configuration</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10+-blue.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/MCP-Compatible-green.svg" alt="MCP Compatible">
  <img src="https://img.shields.io/badge/license-MIT-yellow.svg" alt="License MIT">
  <img src="https://img.shields.io/badge/version-0.2.0-orange.svg" alt="Version">
</p>

---

## The Vision

Programming seated 8+ hours a day is harmful. With GesturePilot you can:

- **Stand** in front of a large screen and code by voice
- **Walk around** your office while dictating code
- **Keep hands free** - no keyboard needed to interact with Claude

Just say **"Hey Jarvis"** and speak your command.

```
"Hey Jarvis, crea una función que valide emails"
→ Claude creates the function
```

---

## Features

| Feature | Description |
|---------|-------------|
| **Wake Word** | Say "Hey Jarvis" to activate voice recording |
| **Hotkey** | Press `Ctrl+Shift+G` as alternative activation |
| **Presence Detection** | Camera detects when you're present - Jarvis only listens when you're there |
| **Voice Transcription** | Local Whisper-based STT (no API key needed) |
| **Auto-process** | 3 seconds of silence automatically triggers processing |
| **MCP Integration** | Seamless integration with Claude Code |
| **Jarvis TTS** | Optional voice responses (Piper TTS) |

---

## Quick Start

### 1. Install

```bash
# Clone
git clone https://github.com/yourusername/GesturePilot.git
cd GesturePilot

# Create virtual environment (Windows - required for camera access)
python -m venv .venv-win
.venv-win\Scripts\activate

# Install with all features
pip install -e ".[jarvis]"
```

### 2. Configure Claude Code

Add to your Claude Code MCP settings.

**Windows (from WSL)** - Edit `~/.claude.json`:

```json
{
  "mcpServers": {
    "gesture-pilot": {
      "command": "cmd.exe",
      "args": [
        "/c",
        "cd /d C:\\path\\to\\GesturePilot && .venv-win\\Scripts\\python.exe -m gesture_pilot"
      ]
    }
  }
}
```

**Native Windows/Linux/macOS**:

```json
{
  "mcpServers": {
    "gesture-pilot": {
      "command": "python",
      "args": ["-m", "gesture_pilot"],
      "cwd": "/path/to/GesturePilot"
    }
  }
}
```

### 3. Use

In Claude Code, type:

```
/jarvis
```

Then:
1. Say **"Hey Jarvis"** or press **Ctrl+Shift+G**
2. Speak your command
3. Wait 3 seconds of silence
4. Claude executes your command

---

## How It Works

```
┌─────────────────────────────────────────────────────────────┐
│                                                              │
│  📷 Camera detects your presence                            │
│           │                                                  │
│           ▼                                                  │
│      ✅ IDLE (ready, waiting for activation)                │
│           │                                                  │
│     ┌─────┴─────┐                                           │
│     ▼           ▼                                           │
│ "Hey Jarvis"  Ctrl+Shift+G                                  │
│     │           │                                           │
│     └─────┬─────┘                                           │
│           ▼                                                  │
│      🎤 LISTENING (recording your voice)                    │
│           │                                                  │
│      🔇 3 seconds of silence detected                       │
│           ▼                                                  │
│      ⏳ PROCESSING (transcribing with Whisper)              │
│           │                                                  │
│           ▼                                                  │
│      📝 Claude receives prompt and executes                 │
│           │                                                  │
│           ▼                                                  │
│      ✅ IDLE (ready for next command)                       │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### States

| State | Emoji | Description |
|-------|-------|-------------|
| INACTIVE | 💤 | No user present (camera doesn't see you) |
| IDLE | ✅ | Ready, waiting for "Hey Jarvis" or Ctrl+Shift+G |
| LISTENING | 🎤 | Recording your voice |
| PROCESSING | ⏳ | Transcribing audio |

---

## Usage

### The `/jarvis` Command

This is the only command you need:

```
/jarvis
```

This activates Jarvis mode where Claude:
1. Starts the voice control system
2. Continuously checks for voice commands
3. Executes commands as if you typed them
4. Responds with voice (if TTS is available)

### Activation Methods

| Method | How | When to use |
|--------|-----|-------------|
| **Wake Word** | Say "Hey Jarvis" | Hands-free activation |
| **Hotkey** | Press `Ctrl+Shift+G` | Quick activation, noisy environment |

### Tips

- **Speak clearly** - Whisper works best with clear speech
- **Wait for silence** - The system auto-processes after 3 seconds of silence
- **Stay visible** - Presence detection ensures Jarvis only listens when you're there
- **Say "salir"** - To exit Jarvis mode

---

## Configuration

### Environment Variables

Create a `.env` file in the project root:

```env
# Camera
GESTURE_CAMERA_INDEX=0          # Camera index (0 = default)
GESTURE_CAMERA_WIDTH=640
GESTURE_CAMERA_HEIGHT=480

# Voice
GESTURE_VOICE_ENABLED=true
GESTURE_WHISPER_MODEL=base      # tiny, base, small, medium, large
GESTURE_WHISPER_LANGUAGE=es     # es, en, etc.

# Logging
GESTURE_LOG_LEVEL=INFO
```

### Whisper Models

| Model | Size | Speed | Accuracy | Best for |
|-------|------|-------|----------|----------|
| `tiny` | 39 MB | Fastest | Basic | Quick tests |
| `base` | 74 MB | Fast | Good | **Recommended** |
| `small` | 244 MB | Medium | Better | Better accuracy |
| `medium` | 769 MB | Slow | Great | High accuracy |
| `large` | 1.5 GB | Slowest | Best | Maximum accuracy |

---

## MCP Tools

GesturePilot exposes these tools to Claude:

| Tool | Description |
|------|-------------|
| `start_gesture_detection` | Start Jarvis voice control |
| `stop_gesture_detection` | Stop Jarvis and release camera |
| `get_gesture_state` | Get current state (IDLE, LISTENING, etc.) |
| `submit_voice_prompt` | Get the transcribed voice command |
| `jarvis_speak` | Make Jarvis speak using TTS |
| `gesture_health_check` | Check system health |
| `reset_gesture_state` | Reset to IDLE state |

---

## Project Structure

```
GesturePilot/
├── src/gesture_pilot/
│   ├── __init__.py           # Package exports
│   ├── server.py             # MCP server
│   ├── jarvis.py             # JarvisAssistant (main orchestrator)
│   ├── config.py             # Pydantic settings
│   │
│   ├── gesture/              # Vision module
│   │   ├── camera.py         # OpenCV camera capture
│   │   └── detector.py       # MediaPipe detection
│   │
│   ├── integration/          # Integration modules
│   │   ├── voicemode.py      # Audio recording & Whisper STT
│   │   ├── presence.py       # Face detection (presence)
│   │   ├── hotkey.py         # Ctrl+Shift+G handler
│   │   ├── wakeword.py       # "Hey Jarvis" detection
│   │   └── tts.py            # Piper TTS (optional)
│   │
│   └── state/                # State machine
│       ├── machine.py
│       ├── states.py
│       └── transitions.py
│
├── scripts/
│   └── test_jarvis.py        # Test script
├── models/                   # AI models (auto-downloaded)
├── agent/                    # Documentation for Claude
└── pyproject.toml
```

---

## Requirements

### Hardware

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| CPU | Any x64 | Intel i5 / Ryzen 5+ |
| RAM | 4 GB | 8 GB+ |
| Camera | 480p | 720p+ |
| Microphone | Any | Headset or directional |

### Software

- Python 3.10+
- Windows (recommended for camera access from Claude Code)
- Or Linux/macOS with native camera access

### Dependencies

| Package | Purpose |
|---------|---------|
| `mcp` | MCP server for Claude Code |
| `opencv-python` | Camera capture |
| `mediapipe` | Face detection (presence) |
| `faster-whisper` | Voice transcription |
| `sounddevice` | Audio recording |
| `openwakeword` | "Hey Jarvis" detection |
| `keyboard` | Hotkey support |
| `piper-tts` | Voice responses (optional) |

---

## Troubleshooting

### "Hey Jarvis" not working

```bash
pip install openwakeword
```

OpenWakeWord requires the model to be downloaded on first use.

### Hotkey not working

```bash
pip install keyboard
```

On Windows, may require running as administrator.

### Camera not detected

- Make sure no other app is using the camera
- Try `GESTURE_CAMERA_INDEX=1` or `2`
- On WSL, use Windows Python (WSL doesn't have camera access)

### No transcription

```bash
pip install --force-reinstall faster-whisper
```

Check that your microphone is working and selected as default.

### TTS not working

TTS is optional. If Piper is not installed, Jarvis simply won't speak but everything else works.

```bash
pip install piper-tts
```

---

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Lint
ruff check .

# Type check
mypy src/
```

---

## License

MIT License - see [LICENSE](LICENSE) file.

---

## Acknowledgments

- [OpenWakeWord](https://github.com/dscripka/openWakeWord) - Wake word detection
- [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) - Speech recognition
- [MediaPipe](https://mediapipe.dev/) - Face detection
- [Piper](https://github.com/rhasspy/piper) - Text-to-speech
- [MCP Protocol](https://modelcontextprotocol.io/) - Claude Code integration

---

<p align="center">
  <b>GesturePilot</b> - "Hey Jarvis, write some code"
</p>
