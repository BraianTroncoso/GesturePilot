"""
Módulo de integraciones de GesturePilot.

Contiene:
- VoiceMode: Grabación y transcripción de voz
- PresenceDetector: Detección de presencia via cámara
- HotkeyHandler: Hotkeys globales
- WakeWordDetector: Detección de wake word ("Hey Jarvis")
"""

from gesture_pilot.integration.voicemode import (
    AudioRecorder,
    TranscriptionCallback,
    TranscriptionResult,
    VoiceMode,
    VoiceModeStatus,
    VoiceTranscriber,
)

from gesture_pilot.integration.presence import (
    PresenceDetector,
    PresenceChecker,
    PresenceResult,
)

from gesture_pilot.integration.hotkey import (
    HotkeyHandler,
    HotkeyManager,
    HotkeyAction,
    HotkeyConfig,
)

from gesture_pilot.integration.wakeword import (
    WakeWordDetector,
    WakeWordResult,
    WakeWordStatus,
)

__all__ = [
    # Voice
    "AudioRecorder",
    "VoiceTranscriber",
    "VoiceMode",
    "VoiceModeStatus",
    "TranscriptionResult",
    "TranscriptionCallback",
    # Presence
    "PresenceDetector",
    "PresenceChecker",
    "PresenceResult",
    # Hotkey
    "HotkeyHandler",
    "HotkeyManager",
    "HotkeyAction",
    "HotkeyConfig",
    # Wake Word
    "WakeWordDetector",
    "WakeWordResult",
    "WakeWordStatus",
]
