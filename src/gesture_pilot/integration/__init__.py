"""
Módulo de integraciones de GesturePilot.

Contiene:
- VoiceMode: Grabación y transcripción de voz
"""

from gesture_pilot.integration.voicemode import (
    AudioRecorder,
    TranscriptionCallback,
    TranscriptionResult,
    VoiceMode,
    VoiceModeStatus,
    VoiceTranscriber,
)

__all__ = [
    "AudioRecorder",
    "VoiceTranscriber",
    "VoiceMode",
    "VoiceModeStatus",
    "TranscriptionResult",
    "TranscriptionCallback",
]
