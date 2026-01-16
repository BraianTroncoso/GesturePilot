"""
Text-to-Speech module using Piper TTS.

Provides Jarvis-like voice synthesis for GesturePilot responses.
Uses the davefx Spanish voice for a professional, elegant tone.
"""

import os
import io
import wave
import threading
from pathlib import Path
from typing import Optional

from loguru import logger

# Directorio de modelos
MODELS_DIR = Path(__file__).parent.parent.parent.parent / "models" / "piper"
DEFAULT_MODEL = "es_ES-davefx-medium"


class JarvisTTS:
    """
    Text-to-Speech engine using Piper with davefx voice.

    Designed to sound like Jarvis from Iron Man - professional,
    calm, and helpful.

    Example:
    --------
    ```python
    jarvis = JarvisTTS()
    jarvis.speak("Hola señor Stark, en qué puedo ayudarlo")
    ```
    """

    def __init__(self, model_name: str = DEFAULT_MODEL):
        """
        Initialize JarvisTTS.

        Args:
            model_name: Name of the Piper model to use
        """
        self._model_path = MODELS_DIR / f"{model_name}.onnx"
        self._config_path = MODELS_DIR / f"{model_name}.onnx.json"
        self._voice = None
        self._lock = threading.Lock()
        self._initialized = False
        self._is_speaking = False
        self._stop_requested = False

        logger.info(f"JarvisTTS initialized with model: {model_name}")

    def _ensure_initialized(self) -> bool:
        """Lazy initialization of Piper voice."""
        if self._initialized:
            return True

        with self._lock:
            if self._initialized:
                return True

            try:
                from piper import PiperVoice

                if not self._model_path.exists():
                    logger.error(f"Model not found: {self._model_path}")
                    return False

                logger.info(f"Loading Piper voice from {self._model_path}...")
                self._voice = PiperVoice.load(
                    str(self._model_path),
                    str(self._config_path) if self._config_path.exists() else None
                )
                self._initialized = True
                logger.info("Piper voice loaded successfully")
                return True

            except Exception as e:
                logger.error(f"Failed to initialize Piper: {e}")
                return False

    def synthesize(self, text: str) -> Optional[bytes]:
        """
        Synthesize text to WAV audio bytes.

        Args:
            text: Text to synthesize

        Returns:
            WAV audio as bytes, or None if failed
        """
        if not self._ensure_initialized():
            return None

        try:
            # Create in-memory WAV file
            wav_buffer = io.BytesIO()

            with wave.open(wav_buffer, 'wb') as wav_file:
                # Set WAV parameters before synthesizing
                wav_file.setnchannels(1)  # Mono
                wav_file.setsampwidth(2)  # 16-bit
                wav_file.setframerate(self._voice.config.sample_rate)

                # Synthesize to WAV (synthesize_wav, not synthesize!)
                self._voice.synthesize_wav(text, wav_file)

            wav_buffer.seek(0)
            return wav_buffer.read()

        except Exception as e:
            logger.error(f"Failed to synthesize: {e}")
            return None

    def stop(self) -> None:
        """Stop current speech immediately."""
        if self._is_speaking:
            try:
                import sounddevice as sd
                self._stop_requested = True
                sd.stop()
                logger.info("🔊 Speech interrupted")
            except Exception as e:
                logger.error(f"Failed to stop speech: {e}")

    @property
    def is_speaking(self) -> bool:
        """True if currently speaking."""
        return self._is_speaking

    def speak(self, text: str, block: bool = True) -> bool:
        """
        Speak text aloud using Piper TTS.

        Args:
            text: Text to speak
            block: If True, wait until speech finishes

        Returns:
            True if successful
        """
        if not text or not text.strip():
            return False

        # Stop any current speech
        if self._is_speaking:
            self.stop()

        def _speak():
            self._is_speaking = True
            self._stop_requested = False
            try:
                import sounddevice as sd
                import numpy as np

                wav_data = self.synthesize(text)
                if not wav_data:
                    logger.error("No WAV data synthesized")
                    return False

                # Parse WAV data
                wav_buffer = io.BytesIO(wav_data)
                with wave.open(wav_buffer, 'rb') as wav_file:
                    sample_rate = wav_file.getframerate()
                    n_frames = wav_file.getnframes()
                    audio_data = wav_file.readframes(n_frames)
                    audio_array = np.frombuffer(audio_data, dtype=np.int16)
                    audio_float = audio_array.astype(np.float32) / 32768.0

                logger.info(f"🔊 Speaking: '{text[:50]}...'")
                sd.play(audio_float, sample_rate)
                sd.wait()

                if not self._stop_requested:
                    logger.info("🔊 Speech finished")

                return True

            except Exception as e:
                logger.error(f"Failed to speak: {e}")
                return False
            finally:
                self._is_speaking = False
                self._stop_requested = False

        if block:
            return _speak()
        else:
            thread = threading.Thread(target=_speak, daemon=True)
            thread.start()
            return True

    def greet_stark(self) -> bool:
        """
        Play the iconic Jarvis greeting.

        Returns:
            True if successful
        """
        return self.speak("Hola señor Stark, en qué puedo ayudarlo", block=False)

    def acknowledge(self) -> bool:
        """Quick acknowledgment."""
        return self.speak("Entendido", block=False)

    def goodbye(self) -> bool:
        """Farewell message."""
        return self.speak("Hasta luego señor Stark", block=False)

    def error(self) -> bool:
        """Error message."""
        return self.speak("Lo siento, ha ocurrido un error", block=False)

    def cancelled(self) -> bool:
        """Cancellation message."""
        return self.speak("Operación cancelada", block=False)

    def processing(self) -> bool:
        """Processing message."""
        return self.speak("Procesando", block=False)


# Global instance
_jarvis: Optional[JarvisTTS] = None


def get_jarvis() -> JarvisTTS:
    """Get the global JarvisTTS instance."""
    global _jarvis
    if _jarvis is None:
        _jarvis = JarvisTTS()
    return _jarvis


def speak(text: str, block: bool = True) -> bool:
    """
    Convenience function to speak text.

    Args:
        text: Text to speak
        block: If True, wait until speech finishes

    Returns:
        True if successful
    """
    return get_jarvis().speak(text, block)
