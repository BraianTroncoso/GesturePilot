# GesturePilot - Context for Claude

> Last updated: 2026-01-16
> Version: 0.2.1
> Status: WORKING - Jarvis Voice Control with Conversation Mode

---

## Project Summary

**GesturePilot** is an MCP server that provides voice control for Claude Code. Say "Hey Jarvis" and speak your commands.

### Core Features

| Feature | Implementation |
|---------|---------------|
| Wake Word | Whisper-based ("Hey Jarvis" + variants) |
| Hotkey | `Ctrl+Shift+G` via `keyboard` library |
| Presence Detection | MediaPipe Face Detection |
| Voice Transcription | Faster-Whisper (local, no API) |
| Conversation Mode | 30s timeout, no wake word repeat |
| TTS Interruption | Stop speaking when user talks |
| MCP Integration | Native Claude Code support |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     GesturePilot v0.2.1                      │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│   /jarvis command                                           │
│        │                                                     │
│        ▼                                                     │
│   ┌─────────────────┐                                       │
│   │  MCP Server     │  ←── Claude Code communicates here    │
│   │  (server.py)    │      + cleanup handlers               │
│   └────────┬────────┘                                       │
│            │                                                 │
│            ▼                                                 │
│   ┌─────────────────┐                                       │
│   │ JarvisAssistant │  ←── Main orchestrator               │
│   │  (jarvis.py)    │      + conversation mode             │
│   └────────┬────────┘                                       │
│            │                                                 │
│   ┌────────┼────────┬────────────┬─────────────┐           │
│   ▼        ▼        ▼            ▼             ▼           │
│ Camera  Presence  WakeWord    Hotkey      VoiceMode        │
│         Detector  Detector    Handler     + TTS (interr.)  │
│                                                              │
│   OpenCV  MediaPipe  Whisper   keyboard   Whisper+Piper    │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

---

## Main Flow

```
👤 User in front of camera (presence detected)
        │
        ▼
   ✅ IDLE (waiting)
        │
   ┌────┴────┐
   ▼         ▼
"Hey Jarvis"  Ctrl+Shift+G
   │         │
   └────┬────┘
        ▼
   🔄 CONVERSATION MODE ACTIVATED
        │
        ▼
   🎤 LISTENING (recording)
        │
   🔇 3s silence
        ▼
   ⏳ PROCESSING (Whisper transcription)
        │
        ▼
   📝 pending_prompt set
        │
        ▼
   Claude calls submit_voice_prompt → gets prompt → executes
        │
        ▼
   🎤 AUTO-LISTEN (no wake word needed)
        │
   ┌────┴────────────────────┐
   │                         │
 User speaks             30s timeout
   │                         │
   ▼                         ▼
 Process again        Exit conversation mode
```

---

## Conversation Mode

After first activation:
- **No wake word needed** - just keep talking
- **30s timeout** - exits if no speech for 30 seconds
- **Exit phrases**:
  - "eso es todo jarvis"
  - "hasta luego jarvis"
  - "adiós jarvis"
  - "jarvis salir"
  - "jarvis stop"

### TTS Interruption

- If you speak while Jarvis is talking, TTS stops
- System immediately switches to LISTENING
- Your new command takes priority

---

## Key Files

| File | Purpose |
|------|---------|
| `server.py` | MCP server + cleanup handlers |
| `jarvis.py` | JarvisAssistant + conversation mode |
| `integration/presence.py` | Face detection for presence |
| `integration/hotkey.py` | Ctrl+Shift+G handler |
| `integration/wakeword.py` | "Hey Jarvis" detection (Whisper) |
| `integration/voicemode.py` | Audio recording + Whisper |
| `integration/tts.py` | Piper TTS (interruptible) |

---

## MCP Tools

| Tool | Handler | Description |
|------|---------|-------------|
| `start_gesture_detection` | `handle_start` | Start JarvisAssistant |
| `stop_gesture_detection` | `handle_stop` | Stop JarvisAssistant |
| `get_gesture_state` | `handle_get_state` | Get state + conversation_mode |
| `submit_voice_prompt` | `handle_submit_prompt` | Get transcribed prompt |
| `jarvis_speak` | `handle_speak` | TTS output (interruptible) |
| `gesture_health_check` | `handle_health_check` | Health check |
| `reset_gesture_state` | `handle_reset` | Reset to IDLE |

---

## States

| State | Emoji | Description |
|-------|-------|-------------|
| `INACTIVE` | 💤 | No user present |
| `IDLE` | ✅ | Ready, waiting for activation |
| `LISTENING` | 🎤 | Recording voice |
| `PROCESSING` | ⏳ | Transcribing |
| `ERROR` | ❌ | Error state |

---

## Slash Command

Only one command: `/jarvis`

Located at: `~/.claude/commands/jarvis.md`

This activates Jarvis mode where Claude:
1. Calls `start_gesture_detection`
2. Loops calling `submit_voice_prompt`
3. Executes any prompt received
4. Uses `jarvis_speak` for confirmations
5. Shows clean UI (no raw JSON)

---

## Configuration

Environment variables (`.env`):

```env
GESTURE_CAMERA_INDEX=0
GESTURE_VOICE_ENABLED=true
GESTURE_WHISPER_MODEL=base
GESTURE_LOG_LEVEL=INFO
```

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Wake word not working | Check logs for transcription variants |
| Hotkey not working | `pip install keyboard` (may need admin) |
| Camera not found | Check `GESTURE_CAMERA_INDEX` |
| No transcription | Check microphone, reinstall `faster-whisper` |
| TTS not working | Optional - install `piper-tts` |
| Zombie processes | Restart Claude Code (cleanup now automatic) |
