<p align="center">
  <img src="https://raw.githubusercontent.com/anthropics/claude-code/main/assets/claude-code-icon.png" alt="GesturePilot" width="120" height="120">
</p>

<h1 align="center">GesturePilot</h1>

<p align="center">
  <strong>Control Claude Code with hand gestures - Program standing up, no keyboard needed</strong>
</p>

<p align="center">
  <a href="#features">Features</a> •
  <a href="#installation">Installation</a> •
  <a href="#usage">Usage</a> •
  <a href="#gestures">Gestures</a> •
  <a href="#configuration">Configuration</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10+-blue.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/MCP-Compatible-green.svg" alt="MCP Compatible">
  <img src="https://img.shields.io/badge/license-MIT-yellow.svg" alt="License MIT">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg" alt="Platform">
</p>

---

## The Problem

Programming seated 8+ hours a day is harmful. You want to:

- Work standing in front of a large screen
- Dictate code while walking around your office
- Activate voice commands without touching the keyboard
- Have a more natural "conversation" experience with your AI

**GesturePilot** solves this by letting you control Claude Code with simple hand gestures detected via your webcam.

---

## Features

- **Hand Gesture Detection** - Uses MediaPipe for real-time hand tracking (21 landmarks)
- **Voice Integration** - Built-in speech-to-text with Faster-Whisper (local, no API key needed)
- **State Machine** - Intuitive workflow: IDLE → LISTENING → PROCESSING → EXECUTING
- **MCP Server** - Native integration with Claude Code via Model Context Protocol
- **Visual Feedback** - Preview window shows detection status, gestures, and transcriptions
- **Auto-submit** - Voice commands are automatically sent to Claude after silence detection
- **Jarvis TTS** - Optional voice responses using Piper TTS

---

## Installation

### Prerequisites

- Python 3.10 or higher
- Webcam (USB or integrated)
- Microphone

### Quick Install

```bash
# Clone the repository
git clone https://github.com/yourusername/GesturePilot.git
cd GesturePilot

# Create virtual environment
python -m venv .venv

# Activate (Linux/macOS)
source .venv/bin/activate

# Activate (Windows)
.venv\Scripts\activate

# Install in development mode
pip install -e ".[dev]"
```

### Claude Code Configuration

Add GesturePilot to your Claude Code MCP settings:

<details>
<summary><b>Linux/macOS</b></summary>

Edit `~/.claude/settings.json`:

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
</details>

<details>
<summary><b>Windows (from WSL)</b></summary>

Since WSL doesn't have direct camera access, run Python from Windows:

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
</details>

---

## Usage

### Start Detection

Once configured, use the slash commands in Claude Code:

```bash
/gp start     # Start gesture detection (opens camera + preview window)
/gp stop      # Stop detection
/gp reset     # Reset to IDLE state
/gp           # Show current status
```

### Workflow

```
1. /gp start           → Opens camera and preview window
2. ✋ Open Palm (3s)   → Starts recording (LISTENING state)
3. Speak your command  → Audio is captured
4. 🔇 Silence (3s)     → Auto-processes:
                          - Stops recording
                          - Transcribes with Whisper
                          - Sends to Claude Code
                          - Returns to IDLE
```

**That's it!** Just speak and stop speaking. The system handles everything automatically.

---

## Gestures

| Gesture | Name | Action | Description |
|:-------:|------|--------|-------------|
| ✋ | Open Palm | Start listening | Hold open hand for 3s to activate microphone |
| ✊ | Closed Fist | Cancel | Cancel current recording |
| 👍 | Thumbs Up | Confirm | Confirm pending action |
| 👎 | Thumbs Down | Reject/Redo | Reject and re-record |
| ✌️ | Peace | Pause/Resume | Toggle pause state |

### State Flow

```
                    ┌─────────────┐
                    │    IDLE     │◄──────────────┐
                    │     💤      │               │
                    └──────┬──────┘               │
                           │ ✋ (3s)              │
                           ▼                      │
                    ┌─────────────┐               │
        ┌───────────│  LISTENING  │───────────┐   │
        │ ✌️        │     🎤      │           │   │
        ▼           └──────┬──────┘           │   │
  ┌───────────┐            │ 🔇 silence      │   │
  │  PAUSED   │            ▼                  │   │
  │    ⏸️     │     ┌─────────────┐          │   │
  └───────────┘     │ PROCESSING  │          │   │
                    │     ⏳      │          │   │
                    └──────┬──────┘          │   │
                           │ auto            │   │
                           ▼                  │   │
                    ┌─────────────┐          │   │
                    │  EXECUTING  │──────────┘   │
                    │     🚀      │               │
                    └─────────────┘───────────────┘
```

---

## Configuration

### Environment Variables

Create a `.env` file (copy from `.env.example`):

```bash
# Camera
GESTURE_CAMERA_INDEX=0
GESTURE_CAMERA_WIDTH=640
GESTURE_CAMERA_HEIGHT=480
GESTURE_CAMERA_FPS=30
GESTURE_CAMERA_MIRROR=true

# Gesture Detection
GESTURE_MIN_DETECTION_CONFIDENCE=0.7
GESTURE_MIN_TRACKING_CONFIDENCE=0.5
GESTURE_GESTURE_HOLD_TIME_MS=3000      # 3 seconds to activate gesture

# Voice Mode
GESTURE_VOICE_ENABLED=true
GESTURE_WHISPER_MODEL=base              # tiny, base, small, medium, large
GESTURE_WHISPER_LANGUAGE=es             # es, en, etc.

# Debug
GESTURE_SHOW_PREVIEW=true
GESTURE_LOG_LEVEL=INFO
```

### Available Whisper Models

| Model | Size | Speed | Accuracy |
|-------|------|-------|----------|
| `tiny` | 39 MB | Fastest | Basic |
| `base` | 74 MB | Fast | Good |
| `small` | 244 MB | Medium | Better |
| `medium` | 769 MB | Slow | Great |
| `large` | 1550 MB | Slowest | Best |

---

## MCP Tools

GesturePilot exposes the following MCP tools:

| Tool | Description |
|------|-------------|
| `gesture_health_check` | Check if the system is running |
| `start_gesture_detection` | Start camera and detection |
| `stop_gesture_detection` | Stop detection and close camera |
| `reset_gesture_state` | Reset state machine to IDLE |
| `get_gesture_state` | Get current state and statistics |
| `get_valid_gestures` | Get gestures valid in current state |
| `get_available_gestures` | List all supported gestures |
| `get_state_flow` | Show state machine diagram |
| `submit_voice_prompt` | Get pending voice transcription |
| `jarvis_speak` | Make Jarvis speak a message (TTS) |

---

## Project Structure

```
GesturePilot/
├── src/gesture_pilot/
│   ├── __init__.py          # Package exports
│   ├── __main__.py          # Entry point
│   ├── config.py            # Pydantic configuration
│   ├── server.py            # MCP Server
│   ├── controller.py        # Main orchestrator
│   │
│   ├── gesture/             # Gesture detection module
│   │   ├── camera.py        # OpenCV camera capture
│   │   ├── detector.py      # MediaPipe hand detection
│   │   ├── classifier.py    # Gesture classification
│   │   └── gestures.py      # Gesture definitions
│   │
│   ├── state/               # State machine module
│   │   ├── machine.py       # State machine logic
│   │   ├── states.py        # State definitions
│   │   └── transitions.py   # Transition rules
│   │
│   └── integration/         # External integrations
│       └── voicemode.py     # Voice recording + Whisper STT
│
├── scripts/                 # Utility scripts
├── tests/                   # Unit tests
├── models/                  # Downloaded models (MediaPipe, Piper)
├── agent/                   # Agent documentation
│
├── pyproject.toml           # Project configuration
├── .env.example             # Environment template
└── README.md                # This file
```

---

## Troubleshooting

<details>
<summary><b>Camera not detected</b></summary>

```bash
# List available cameras (Linux)
v4l2-ctl --list-devices

# Test camera
python -c "import cv2; print(cv2.VideoCapture(0).isOpened())"
```

Try changing `GESTURE_CAMERA_INDEX` to 1 or 2.
</details>

<details>
<summary><b>MediaPipe errors on Linux</b></summary>

MediaPipe has different APIs depending on version:
- **< 0.10.14**: Legacy API (`mp.solutions.hands`)
- **>= 0.10.14**: Tasks API (`mp.tasks.vision`)

GesturePilot auto-detects and uses the correct API.
</details>

<details>
<summary><b>WSL camera access</b></summary>

WSL2 doesn't have native USB camera access. Options:

1. **Recommended**: Run GesturePilot from Windows Python (see config above)
2. Use [usbipd-win](https://github.com/dorssel/usbipd-win) to pass camera to WSL
</details>

<details>
<summary><b>Whisper model download</b></summary>

Models are downloaded automatically on first use. Location:
- Linux/macOS: `~/.cache/huggingface/`
- Windows: `%USERPROFILE%\.cache\huggingface\`
</details>

---

## Requirements

### Minimum Hardware

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| CPU | Any x64 | Intel i5 / AMD Ryzen 5+ |
| RAM | 4 GB | 8 GB+ |
| Camera | 480p | 720p+ |
| Microphone | Any | Directional / Headset |

### Dependencies

Core dependencies are managed via `pyproject.toml`:

- `opencv-python` - Camera capture
- `mediapipe` - Hand detection
- `mcp` - Model Context Protocol SDK
- `faster-whisper` - Speech-to-text
- `sounddevice` - Audio capture
- `pydantic` - Configuration
- `numpy` - Array processing

---

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## Acknowledgments

- [MediaPipe](https://mediapipe.dev/) - Hand detection
- [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) - Speech recognition
- [Piper](https://github.com/rhasspy/piper) - Text-to-speech
- [Claude Code](https://claude.ai/code) - The best AI coding assistant
- [MCP Protocol](https://modelcontextprotocol.io/) - The standard that makes this possible

---

<p align="center">
  <b>GesturePilot</b> - Code with your hands, not on the keyboard
</p>
