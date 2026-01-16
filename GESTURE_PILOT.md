# GesturePilot - Technical Documentation

## Jarvis Voice Control for Claude Code

> Version 0.2.1 | "Hey Jarvis" Edition

---

## Overview

GesturePilot is an MCP server that enables voice control for Claude Code. The system uses:

- **Wake Word Detection**: "Hey Jarvis" (Whisper-based, multiple variants)
- **Hotkey Activation**: Ctrl+Shift+G
- **Presence Detection**: Camera-based face detection
- **Voice Transcription**: Faster-Whisper (local)
- **Conversation Mode**: Continuous listening without repeating wake word
- **TTS Interruption**: Stop speaking when user talks

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      GesturePilot v0.2.1                         │
│                                                                  │
│   ┌──────────────────────────────────────────────────────────┐  │
│   │                     MCP Server                            │  │
│   │                    (server.py)                            │  │
│   │                                                           │  │
│   │   Tools:                                                  │  │
│   │   • start_gesture_detection    • submit_voice_prompt     │  │
│   │   • stop_gesture_detection     • jarvis_speak            │  │
│   │   • get_gesture_state          • gesture_health_check    │  │
│   │                                                           │  │
│   │   Cleanup: signal handlers + atexit for proper shutdown  │  │
│   └──────────────────────────────────────────────────────────┘  │
│                              │                                   │
│                              ▼                                   │
│   ┌──────────────────────────────────────────────────────────┐  │
│   │                   JarvisAssistant                         │  │
│   │                    (jarvis.py)                            │  │
│   │                                                           │  │
│   │   States: INACTIVE → IDLE → LISTENING → PROCESSING       │  │
│   │   Conversation Mode: 30s timeout, exit phrases           │  │
│   │                                                           │  │
│   │   Components:                                             │  │
│   │   ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐       │  │
│   │   │ Camera  │ │Presence │ │WakeWord │ │ Hotkey  │       │  │
│   │   │         │ │Detector │ │Detector │ │ Handler │       │  │
│   │   └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘       │  │
│   │        │           │           │           │             │  │
│   │        ▼           ▼           ▼           ▼             │  │
│   │   ┌─────────────────────────────────────────────┐       │  │
│   │   │              VoiceMode + TTS                 │       │  │
│   │   │   AudioRecorder + Whisper + Piper (interr.) │       │  │
│   │   └─────────────────────────────────────────────┘       │  │
│   └──────────────────────────────────────────────────────────┘  │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## State Machine

```
                    ┌────────────────┐
                    │    INACTIVE    │
                    │       💤       │
                    │ (no user)      │
                    └───────┬────────┘
                            │
                    face detected
                            │
                            ▼
                    ┌────────────────┐
       ┌───────────│      IDLE      │───────────┐
       │           │       ✅       │           │
       │           │ (ready)        │           │
       │           └───────┬────────┘           │
       │                   │                    │
       │      "Hey Jarvis" or Ctrl+Shift+G      │
       │                   │                    │
       │                   ▼                    │
       │           ┌────────────────┐           │
       │           │   LISTENING    │           │
 face lost         │       🎤       │      Escape
       │           │ (recording)    │           │
       │           └───────┬────────┘           │
       │                   │                    │
       │           3s silence detected          │
       │                   │                    │
       │                   ▼                    │
       │           ┌────────────────┐           │
       │           │  PROCESSING    │           │
       │           │       ⏳       │           │
       │           │ (transcribing) │           │
       │           └───────┬────────┘           │
       │                   │                    │
       │           prompt ready                 │
       │                   │                    │
       │                   ▼                    │
       │           ┌────────────────┐           │
       └──────────►│ CONVERSATION   │◄──────────┘
                   │  MODE (30s)    │
                   │  Auto-listen   │
                   └────────────────┘
```

---

## Conversation Mode

After first activation, the system enters **Conversation Mode**:

- **No wake word needed**: Just keep talking
- **30 second timeout**: After 30s of inactivity, exits conversation mode
- **Exit phrases**: Say these to end conversation mode:
  - "eso es todo jarvis"
  - "hasta luego jarvis"
  - "adiós jarvis"
  - "chao jarvis"
  - "jarvis salir"
  - "jarvis stop"
  - "jarvis detener"

### TTS Interruption

If you speak while Jarvis is talking:
- TTS stops immediately
- System switches to LISTENING
- Your new command takes priority

---

## Components

### 1. MCP Server (`server.py`)

The MCP server exposes tools that Claude Code can call:

```python
# Tools exposed to Claude
start_gesture_detection()   # Start JarvisAssistant
stop_gesture_detection()    # Stop JarvisAssistant
get_gesture_state()         # Get current state + conversation_mode
submit_voice_prompt()       # Get transcribed voice command
jarvis_speak(message)       # Text-to-speech (interruptible)
gesture_health_check()      # Health check
reset_gesture_state()       # Reset to IDLE
```

**Cleanup**: Server registers signal handlers (SIGINT, SIGTERM, SIGBREAK) and atexit to ensure proper shutdown.

### 2. JarvisAssistant (`jarvis.py`)

Main orchestrator:

```python
class JarvisAssistant:
    def __init__(
        self,
        enable_wake_word=True,    # "Hey Jarvis"
        enable_hotkey=True,       # Ctrl+Shift+G
        enable_presence=True,     # Face detection
        show_preview=False,       # Camera preview window
    )

    # Conversation mode
    _conversation_mode: bool          # Auto-enabled on first activation
    _conversation_timeout: float      # 30 seconds default

    def continue_listening()          # Called after prompt processed
```

### 3. Wake Word Detector (`integration/wakeword.py`)

Whisper-based wake word detection with multiple variants:

```python
# Recognized variants (Spanish Whisper transcription)
wake_words = [
    "jarvis", "yarvis", "jarvi", "jarriz", "jarris",
    "carvis", "carves", "charvis", "jarbis", "yarbis",
]

# Configuration
chunk_duration = 1.5  # seconds (reduced for lower latency)
model_size = "tiny"   # Fast detection
```

### 4. TTS (`integration/tts.py`)

Piper TTS with interruption support:

```python
class JarvisTTS:
    def speak(text, block=True)  # Speak text
    def stop()                    # Interrupt immediately
    @property
    def is_speaking -> bool       # Check if speaking
```

### 5. Presence Detector (`integration/presence.py`)

MediaPipe Face Detection:

```python
class PresenceChecker:
    def check(frame) -> bool     # With rate limiting
    @property
    def is_present -> bool
```

### 6. Hotkey Handler (`integration/hotkey.py`)

Global hotkey support (requires `keyboard` library):

```python
class HotkeyManager:
    on_toggle_recording: Callable  # Ctrl+Shift+G
    on_cancel: Callable            # Escape
    on_stop: Callable              # Ctrl+Shift+Q
```

---

## Configuration

### Environment Variables

```env
# Camera
GESTURE_CAMERA_INDEX=0
GESTURE_CAMERA_WIDTH=640
GESTURE_CAMERA_HEIGHT=480

# Voice
GESTURE_VOICE_ENABLED=true
GESTURE_WHISPER_MODEL=base
GESTURE_WHISPER_LANGUAGE=es

# Logging
GESTURE_LOG_LEVEL=INFO
```

### Claude Code MCP Settings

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

---

## Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| `mcp` | >=1.0.0 | MCP server SDK |
| `opencv-python` | >=4.8.0 | Camera capture |
| `mediapipe` | >=0.10.0 | Face detection |
| `faster-whisper` | >=1.0.0 | Speech-to-text |
| `sounddevice` | >=0.4.6 | Audio I/O |
| `keyboard` | >=0.13.5 | Global hotkey |
| `piper-tts` | - | Voice responses |
| `pydantic` | >=2.0.0 | Configuration |
| `loguru` | >=0.7.0 | Logging |

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 0.1.0 | 2026-01-14 | Initial release with hand gestures |
| 0.2.0 | 2026-01-16 | Jarvis voice control (wake word + hotkey) |
| 0.2.1 | 2026-01-16 | Conversation mode, TTS interruption, cleanup handlers |

---

<p align="center">
  <b>GesturePilot</b> - "Hey Jarvis, write some code"
</p>
