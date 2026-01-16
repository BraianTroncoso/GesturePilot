"""
VoiceMode - Grabación y transcripción de voz para GesturePilot.

Este módulo maneja:
1. AudioRecorder: Captura audio del micrófono
2. VoiceTranscriber: Transcribe audio a texto con Whisper
3. VoiceMode: Orquesta grabación + transcripción

Flujo:
------
1. Usuario hace gesto ✋ (LISTENING) → VoiceMode.start_recording()
2. Usuario habla: "Crea una función que sume dos números"
3. Usuario hace gesto ✊ (PROCESSING) → VoiceMode.stop_and_transcribe()
4. Whisper transcribe → retorna texto
5. Texto se envía a Claude Code

Dependencias:
- sounddevice: Captura de audio
- faster-whisper: Transcripción local (sin API key)
"""

import io
import threading
import time
import wave
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from typing import Callable

import numpy as np
from loguru import logger

from gesture_pilot.config import settings


class VoiceModeStatus(Enum):
    """Estado del módulo de voz."""
    IDLE = auto()           # Listo para grabar
    RECORDING = auto()      # Grabando audio
    TRANSCRIBING = auto()   # Transcribiendo con Whisper
    ERROR = auto()          # Error


@dataclass
class TranscriptionResult:
    """Resultado de una transcripción."""
    text: str                          # Texto transcrito
    language: str                      # Idioma detectado
    duration_s: float                  # Duración del audio
    transcription_time_s: float        # Tiempo que tomó transcribir
    confidence: float = 0.0            # Confianza promedio
    timestamp: datetime = field(default_factory=datetime.now)


# Callback type para cuando hay nueva transcripción
TranscriptionCallback = Callable[[TranscriptionResult], None]


class AudioRecorder:
    """
    Grabador de audio con VAD (Voice Activity Detection).

    Captura audio del micrófono y detecta silencio automáticamente.
    Cuando hay silencio por X segundos, dispara un callback.

    Ejemplo:
    --------
    ```python
    recorder = AudioRecorder(silence_timeout=3.0)
    recorder.on_silence = lambda: print("Silencio detectado!")
    recorder.start()
    # Cuando haya 3 segundos de silencio, se llama on_silence
    ```
    """

    def __init__(
        self,
        sample_rate: int | None = None,
        channels: int | None = None,
        silence_timeout: float | None = None,
        silence_threshold: float = 0.02,  # Subido para menos falsos positivos
    ):
        """
        Inicializa el grabador con VAD.

        Args:
            sample_rate: Frecuencia de muestreo (default: settings.audio_sample_rate)
            channels: Número de canales (default: settings.audio_channels)
            silence_timeout: Segundos de silencio (default: settings.silence_timeout)
            silence_threshold: Umbral de volumen para silencio (default: 0.02)
        """
        self.sample_rate = sample_rate or settings.audio_sample_rate
        self.channels = channels or settings.audio_channels
        self.silence_timeout = silence_timeout or settings.silence_timeout
        self.silence_threshold = silence_threshold

        self._recording = False
        self._audio_chunks: list[np.ndarray] = []
        self._stream = None
        self._lock = threading.Lock()
        self._start_time: float | None = None

        # VAD
        self._last_sound_time: float | None = None
        self._silence_triggered = False
        self.on_silence: callable | None = None  # Callback cuando hay silencio

        logger.debug(f"AudioRecorder initialized: {self.sample_rate}Hz, {self.channels}ch, silence={silence_timeout}s")

    def _audio_callback(self, indata, frames, time_info, status):
        """Callback llamado por sounddevice para cada chunk de audio."""
        if status:
            logger.warning(f"Audio status: {status}")

        if self._recording:
            with self._lock:
                self._audio_chunks.append(indata.copy())

            # VAD: detectar si hay sonido
            volume = np.abs(indata).mean()
            current_time = time.time()

            if volume > self.silence_threshold:
                # Hay sonido
                self._last_sound_time = current_time
                self._silence_triggered = False
            elif self._last_sound_time and not self._silence_triggered:
                # Silencio - verificar timeout
                silence_duration = current_time - self._last_sound_time
                if silence_duration >= self.silence_timeout:
                    self._silence_triggered = True
                    if self.on_silence:
                        logger.info(f"🔇 Silence detected ({silence_duration:.1f}s)")
                        # Llamar callback en thread separado para no bloquear audio
                        threading.Thread(target=self.on_silence, daemon=True).start()

    def start(self) -> bool:
        """
        Inicia la grabación.

        Returns:
            True si inició correctamente
        """
        if self._recording:
            logger.warning("Already recording")
            return False

        try:
            import sounddevice as sd

            self._audio_chunks = []
            self._recording = True
            self._start_time = time.time()
            self._last_sound_time = time.time()  # Iniciar VAD
            self._silence_triggered = False

            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype=np.float32,
                callback=self._audio_callback,
            )
            self._stream.start()

            logger.info("Recording started")
            return True

        except Exception as e:
            logger.error(f"Failed to start recording: {e}")
            self._recording = False
            return False

    def stop(self) -> np.ndarray | None:
        """
        Detiene la grabación y retorna el audio.

        Returns:
            numpy array con el audio (float32), o None si hubo error
        """
        if not self._recording:
            logger.warning("Not recording")
            return None

        self._recording = False
        self._start_time = None  # Resetear timestamp

        try:
            if self._stream:
                self._stream.stop()
                self._stream.close()
                self._stream = None

            with self._lock:
                if not self._audio_chunks:
                    logger.warning("No audio recorded")
                    return None

                # Concatenar todos los chunks
                audio = np.concatenate(self._audio_chunks, axis=0)
                self._audio_chunks = []

            duration = len(audio) / self.sample_rate
            logger.info(f"Recording stopped: {duration:.1f}s, {len(audio)} samples")

            return audio

        except Exception as e:
            logger.error(f"Error stopping recording: {e}")
            return None

    @property
    def is_recording(self) -> bool:
        """True si está grabando."""
        return self._recording

    @property
    def duration(self) -> float:
        """Duración actual de la grabación en segundos."""
        if not self._audio_chunks:
            return 0.0
        with self._lock:
            total_samples = sum(len(chunk) for chunk in self._audio_chunks)
        return total_samples / self.sample_rate


class VoiceTranscriber:
    """
    Transcriptor de voz usando faster-whisper.

    Carga el modelo de Whisper una vez y permite transcribir
    múltiples audios sin recargar.

    Ejemplo:
    --------
    ```python
    transcriber = VoiceTranscriber()
    result = transcriber.transcribe(audio_array)
    print(result.text)  # "Crea una función que sume dos números"
    ```
    """

    def __init__(
        self,
        model_name: str | None = None,
        language: str | None = None,
        device: str = "auto",
    ):
        """
        Inicializa el transcriptor.

        Args:
            model_name: Nombre del modelo (tiny, base, small, medium, large)
            language: Idioma para transcripción (es, en, etc.)
            device: Dispositivo (auto, cpu, cuda)
        """
        self.model_name = model_name or settings.whisper_model
        self.language = language or settings.whisper_language
        self.device = device

        self._model = None
        self._model_loaded = False

        logger.info(f"VoiceTranscriber initialized: model={self.model_name}, lang={self.language}")

    def _ensure_model_loaded(self) -> bool:
        """Carga el modelo si no está cargado."""
        if self._model_loaded:
            return True

        try:
            from faster_whisper import WhisperModel

            logger.info(f"Loading Whisper model '{self.model_name}'...")
            start = time.time()

            # Determinar compute type basado en dispositivo
            compute_type = "int8"  # Más rápido y menos memoria
            if self.device == "cuda":
                compute_type = "float16"

            self._model = WhisperModel(
                self.model_name,
                device=self.device,
                compute_type=compute_type,
            )

            elapsed = time.time() - start
            logger.info(f"Model loaded in {elapsed:.1f}s")
            self._model_loaded = True
            return True

        except Exception as e:
            logger.error(f"Failed to load Whisper model: {e}")
            return False

    def transcribe(
        self,
        audio: np.ndarray,
        sample_rate: int | None = None,
    ) -> TranscriptionResult | None:
        """
        Transcribe un array de audio a texto.

        Args:
            audio: numpy array con audio (float32)
            sample_rate: Sample rate del audio (default: settings.audio_sample_rate)

        Returns:
            TranscriptionResult o None si hubo error
        """
        if not self._ensure_model_loaded():
            return None

        sample_rate = sample_rate or settings.audio_sample_rate

        try:
            start = time.time()

            # Asegurar que el audio sea mono y float32
            if audio.ndim > 1:
                audio = audio.mean(axis=1)
            audio = audio.astype(np.float32)

            # Transcribir
            segments, info = self._model.transcribe(
                audio,
                language=self.language,
                beam_size=5,
                vad_filter=True,  # Filtrar silencios
            )

            # Concatenar segmentos
            text_parts = []
            confidences = []

            for segment in segments:
                text_parts.append(segment.text.strip())
                # avg_logprob es negativo, convertir a probabilidad
                if hasattr(segment, 'avg_logprob'):
                    confidences.append(np.exp(segment.avg_logprob))

            text = " ".join(text_parts)
            avg_confidence = np.mean(confidences) if confidences else 0.0

            elapsed = time.time() - start
            duration = len(audio) / sample_rate

            result = TranscriptionResult(
                text=text,
                language=info.language,
                duration_s=duration,
                transcription_time_s=elapsed,
                confidence=float(avg_confidence),
            )

            logger.info(
                f"Transcribed {duration:.1f}s audio in {elapsed:.1f}s: "
                f"'{text[:50]}{'...' if len(text) > 50 else ''}'"
            )

            return result

        except Exception as e:
            logger.error(f"Transcription error: {e}")
            return None

    def transcribe_file(self, file_path: str | Path) -> TranscriptionResult | None:
        """
        Transcribe un archivo de audio.

        Args:
            file_path: Ruta al archivo (wav, mp3, etc.)

        Returns:
            TranscriptionResult o None si hubo error
        """
        if not self._ensure_model_loaded():
            return None

        try:
            start = time.time()

            segments, info = self._model.transcribe(
                str(file_path),
                language=self.language,
                beam_size=5,
                vad_filter=True,
            )

            text_parts = []
            confidences = []

            for segment in segments:
                text_parts.append(segment.text.strip())
                if hasattr(segment, 'avg_logprob'):
                    confidences.append(np.exp(segment.avg_logprob))

            text = " ".join(text_parts)
            avg_confidence = np.mean(confidences) if confidences else 0.0
            elapsed = time.time() - start

            result = TranscriptionResult(
                text=text,
                language=info.language,
                duration_s=info.duration,
                transcription_time_s=elapsed,
                confidence=float(avg_confidence),
            )

            logger.info(f"Transcribed file: '{text[:50]}...'")
            return result

        except Exception as e:
            logger.error(f"File transcription error: {e}")
            return None


class VoiceMode:
    """
    Orquestador de Voice Mode.

    Combina AudioRecorder y VoiceTranscriber para proveer
    una API simple de grabación + transcripción.

    Ejemplo:
    --------
    ```python
    voice = VoiceMode()

    # Callback cuando hay transcripción
    voice.on_transcription(lambda r: print(f"Dijiste: {r.text}"))

    # Iniciar grabación (cuando usuario hace ✋)
    voice.start_recording()

    # Detener y transcribir (cuando usuario hace ✊)
    result = voice.stop_and_transcribe()
    print(result.text)  # "Crea una función que sume dos números"
    ```
    """

    def __init__(
        self,
        model_name: str | None = None,
        language: str | None = None,
        preload_model: bool = False,
    ):
        """
        Inicializa VoiceMode.

        Args:
            model_name: Modelo de Whisper a usar
            language: Idioma para transcripción
            preload_model: Si True, carga el modelo inmediatamente
        """
        self._recorder = AudioRecorder()
        self._transcriber = VoiceTranscriber(
            model_name=model_name,
            language=language,
        )

        self._status = VoiceModeStatus.IDLE
        self._callbacks: list[TranscriptionCallback] = []
        self._last_result: TranscriptionResult | None = None

        if preload_model:
            self._transcriber._ensure_model_loaded()

        logger.info("VoiceMode initialized")

    @property
    def status(self) -> VoiceModeStatus:
        """Estado actual del VoiceMode."""
        return self._status

    @property
    def is_recording(self) -> bool:
        """True si está grabando."""
        return self._status == VoiceModeStatus.RECORDING

    @property
    def recording_duration(self) -> float:
        """Duración actual de grabación en segundos."""
        return self._recorder.duration

    @property
    def last_result(self) -> TranscriptionResult | None:
        """Último resultado de transcripción."""
        return self._last_result

    def on_transcription(self, callback: TranscriptionCallback) -> None:
        """
        Registra callback para cuando hay nueva transcripción.

        Args:
            callback: Función(TranscriptionResult)
        """
        self._callbacks.append(callback)

    def _notify_transcription(self, result: TranscriptionResult) -> None:
        """Notifica a todos los callbacks."""
        for cb in self._callbacks:
            try:
                cb(result)
            except Exception as e:
                logger.error(f"Error in transcription callback: {e}")

    def start_recording(self) -> bool:
        """
        Inicia grabación de audio.

        Returns:
            True si inició correctamente
        """
        if self._status != VoiceModeStatus.IDLE:
            logger.warning(f"Cannot start recording in status {self._status.name}")
            return False

        if self._recorder.start():
            self._status = VoiceModeStatus.RECORDING
            return True

        self._status = VoiceModeStatus.ERROR
        return False

    def stop_recording(self) -> np.ndarray | None:
        """
        Detiene grabación sin transcribir.

        Returns:
            Audio grabado o None
        """
        if self._status != VoiceModeStatus.RECORDING:
            logger.warning("Not recording")
            return None

        audio = self._recorder.stop()
        self._status = VoiceModeStatus.IDLE
        return audio

    def stop_and_transcribe(self) -> TranscriptionResult | None:
        """
        Detiene grabación y transcribe.

        Returns:
            TranscriptionResult o None si hubo error
        """
        if self._status != VoiceModeStatus.RECORDING:
            logger.warning("Not recording")
            return None

        # Detener grabación
        audio = self._recorder.stop()

        if audio is None or len(audio) < self._recorder.sample_rate * 0.5:
            # Menos de 0.5 segundos de audio
            logger.warning("Audio too short to transcribe")
            self._status = VoiceModeStatus.IDLE
            return None

        # Transcribir
        self._status = VoiceModeStatus.TRANSCRIBING
        result = self._transcriber.transcribe(audio)

        if result:
            self._last_result = result
            self._notify_transcription(result)

        self._status = VoiceModeStatus.IDLE
        return result

    def transcribe_audio(self, audio: np.ndarray) -> TranscriptionResult | None:
        """
        Transcribe audio sin grabar.

        Args:
            audio: numpy array con audio

        Returns:
            TranscriptionResult o None
        """
        if self._status == VoiceModeStatus.RECORDING:
            logger.warning("Cannot transcribe while recording")
            return None

        self._status = VoiceModeStatus.TRANSCRIBING
        result = self._transcriber.transcribe(audio)
        self._status = VoiceModeStatus.IDLE

        if result:
            self._last_result = result

        return result

    def preload_model(self) -> bool:
        """
        Pre-carga el modelo de Whisper.

        Útil para evitar el delay en la primera transcripción.

        Returns:
            True si se cargó correctamente
        """
        return self._transcriber._ensure_model_loaded()

    def to_dict(self) -> dict:
        """Convierte el estado a diccionario."""
        return {
            "status": self._status.name,
            "is_recording": self.is_recording,
            "recording_duration": round(self.recording_duration, 1),
            "model": self._transcriber.model_name,
            "language": self._transcriber.language,
            "last_result": {
                "text": self._last_result.text,
                "duration_s": self._last_result.duration_s,
                "confidence": round(self._last_result.confidence, 2),
            } if self._last_result else None,
        }
