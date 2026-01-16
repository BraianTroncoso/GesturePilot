"""
Jarvis Assistant - Control de voz simplificado para Claude Code.

Este módulo implementa el flujo simplificado de GesturePilot:
1. Cámara detecta presencia → Sistema activo
2. "Hey Jarvis" o Ctrl+Shift+G → Activa grabación
3. Silencio (3s) → Transcribe y envía a Claude

Es una alternativa más simple al Controller original basado en gestos.
"""

import threading
import time
from dataclasses import dataclass
from datetime import datetime
from enum import Enum, auto
from typing import Callable, Optional

import cv2
import numpy as np
from loguru import logger

from gesture_pilot.config import settings
from gesture_pilot.gesture import Camera, CameraError
from gesture_pilot.gesture.camera import Frame
from gesture_pilot.integration import (
    VoiceMode,
    TranscriptionResult,
    PresenceChecker,
    HotkeyManager,
    HotkeyAction,
    WakeWordDetector,
    WakeWordResult,
)
from gesture_pilot.integration.tts import get_jarvis


class JarvisState(Enum):
    """Estados del asistente Jarvis."""
    INACTIVE = auto()    # Sin usuario presente
    IDLE = auto()        # Usuario presente, esperando activación
    LISTENING = auto()   # Grabando voz
    PROCESSING = auto()  # Transcribiendo
    ERROR = auto()


# Frases específicas para terminar el modo conversación
# Deben ser intencionales para evitar falsos positivos
EXIT_PHRASES = [
    "eso es todo jarvis",
    "hasta luego jarvis",
    "adiós jarvis",
    "adios jarvis",
    "chao jarvis",
    "jarvis salir",
    "jarvis stop",
    "jarvis detener",
]


@dataclass
class JarvisStats:
    """Estadísticas del asistente."""
    started_at: Optional[datetime] = None
    prompts_sent: int = 0
    last_prompt: Optional[str] = None
    last_prompt_at: Optional[datetime] = None
    presence_detected: bool = False
    fps: float = 0.0


class JarvisAssistant:
    """
    Asistente de voz Jarvis para Claude Code.

    Flujo:
    ------
    1. Cámara detecta presencia → Estado IDLE
    2. "Hey Jarvis" o Ctrl+Shift+G → Estado LISTENING
    3. Usuario habla → Grabando audio
    4. 3s de silencio → Estado PROCESSING → Transcribe
    5. Envía a Claude → Vuelve a IDLE

    Uso:
    ----
    ```python
    jarvis = JarvisAssistant()
    jarvis.start()

    # Ahora:
    # - Di "Hey Jarvis" o presiona Ctrl+Shift+G
    # - Habla tu comando
    # - El sistema transcribe y envía automáticamente

    jarvis.stop()
    ```
    """

    def __init__(
        self,
        enable_wake_word: bool = True,
        enable_hotkey: bool = True,
        enable_presence: bool = True,
        show_preview: bool = False,
    ):
        """
        Inicializa Jarvis.

        Args:
            enable_wake_word: Habilitar "Hey Jarvis"
            enable_hotkey: Habilitar Ctrl+Shift+G
            enable_presence: Habilitar detección de presencia
            show_preview: Mostrar ventana de preview
        """
        self._enable_wake_word = enable_wake_word
        self._enable_hotkey = enable_hotkey
        self._enable_presence = enable_presence
        self._show_preview = show_preview

        # Estado
        self._state = JarvisState.INACTIVE
        self._stats = JarvisStats()
        self._running = False
        self._stop_event = threading.Event()

        # Componentes
        self._camera: Optional[Camera] = None
        self._presence_checker: Optional[PresenceChecker] = None
        self._hotkey_manager: Optional[HotkeyManager] = None
        self._wake_word: Optional[WakeWordDetector] = None
        self._voice_mode: Optional[VoiceMode] = None
        self._jarvis_tts = get_jarvis()

        # Threads
        self._main_thread: Optional[threading.Thread] = None

        # Prompt pendiente
        self._pending_prompt: Optional[str] = None
        self._pending_prompt_at: Optional[datetime] = None

        # Modo conversación (escucha continua sin wake word)
        self._conversation_mode: bool = False
        self._conversation_timeout: float = 30.0  # segundos sin hablar para salir
        self._last_interaction_at: Optional[datetime] = None

        # Callbacks
        self._on_state_change: list[Callable[[JarvisState, JarvisState], None]] = []
        self._on_transcription: list[Callable[[str], None]] = []

        # Lock para estado
        self._state_lock = threading.Lock()

        logger.info(
            f"JarvisAssistant initialized "
            f"(wake_word={enable_wake_word}, hotkey={enable_hotkey}, "
            f"presence={enable_presence}, preview={show_preview})"
        )

    # =========================================================================
    # Propiedades
    # =========================================================================

    @property
    def state(self) -> JarvisState:
        """Estado actual."""
        return self._state

    @property
    def is_running(self) -> bool:
        """True si está corriendo."""
        return self._running

    @property
    def is_user_present(self) -> bool:
        """True si se detecta un usuario."""
        if self._presence_checker:
            return self._presence_checker.is_present
        return True  # Si presencia deshabilitada, asumir presente

    @property
    def pending_prompt(self) -> Optional[str]:
        """Prompt pendiente de enviar."""
        return self._pending_prompt

    @property
    def in_conversation_mode(self) -> bool:
        """True si está en modo conversación (escucha continua)."""
        return self._conversation_mode

    @property
    def stats(self) -> JarvisStats:
        """Estadísticas."""
        return self._stats

    # =========================================================================
    # Callbacks
    # =========================================================================

    def on_state_change(self, callback: Callable[[JarvisState, JarvisState], None]) -> None:
        """Registra callback para cambios de estado."""
        self._on_state_change.append(callback)

    def on_transcription(self, callback: Callable[[str], None]) -> None:
        """Registra callback para transcripciones."""
        self._on_transcription.append(callback)

    def _set_state(self, new_state: JarvisState) -> None:
        """Cambia el estado y notifica."""
        with self._state_lock:
            if new_state == self._state:
                return

            old_state = self._state
            self._state = new_state
            logger.info(f"Jarvis state: {old_state.name} → {new_state.name}")

            for cb in self._on_state_change:
                try:
                    cb(old_state, new_state)
                except Exception as e:
                    logger.error(f"State change callback error: {e}")

    # =========================================================================
    # Control
    # =========================================================================

    def start(self) -> bool:
        """Inicia el asistente."""
        if self._running:
            logger.warning("JarvisAssistant already running")
            return True

        logger.info("Starting JarvisAssistant...")

        try:
            # Inicializar componentes
            self._init_components()

            # Iniciar thread principal
            self._stop_event.clear()
            self._running = True
            self._stats.started_at = datetime.now()

            self._main_thread = threading.Thread(
                target=self._main_loop,
                name="Jarvis-Main",
                daemon=True,
            )
            self._main_thread.start()

            logger.info("JarvisAssistant started successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to start JarvisAssistant: {e}")
            self._cleanup()
            return False

    def stop(self) -> None:
        """Detiene el asistente."""
        if not self._running:
            return

        logger.info("Stopping JarvisAssistant...")

        self._stop_event.set()

        if self._main_thread:
            self._main_thread.join(timeout=3.0)

        self._cleanup()
        self._running = False
        self._set_state(JarvisState.INACTIVE)

        logger.info("JarvisAssistant stopped")

    def activate_recording(self, from_conversation: bool = False) -> None:
        """
        Activa la grabación de voz.

        Args:
            from_conversation: True si viene del modo conversación (no saluda)
        """
        if self._state != JarvisState.IDLE:
            logger.warning(f"Cannot activate recording in state {self._state.name}")
            return

        if not self.is_user_present:
            logger.info("Cannot activate: no user present")
            return

        # Interrumpir TTS si está hablando
        if self._jarvis_tts.is_speaking:
            logger.info("🔇 Interrupting TTS - user is speaking")
            self._jarvis_tts.stop()

        logger.info("🎤 Activating voice recording...")
        self._set_state(JarvisState.LISTENING)

        # Activar modo conversación y actualizar timestamp
        if not from_conversation:
            self._conversation_mode = True
            logger.info("🔄 Conversation mode activated (timeout: 30s)")
        self._last_interaction_at = datetime.now()

        # Saludo de Jarvis (solo primera vez, no en modo conversación)
        if not from_conversation:
            threading.Thread(
                target=lambda: self._jarvis_tts.speak("Te escucho", block=True),
                daemon=True,
            ).start()

        # Iniciar grabación con VAD
        if self._voice_mode:
            self._voice_mode._recorder.on_silence = self._on_silence_detected
            self._voice_mode.start_recording()

    def cancel_recording(self) -> None:
        """Cancela la grabación actual y sale del modo conversación."""
        if self._state != JarvisState.LISTENING:
            return

        logger.info("Canceling recording...")

        if self._voice_mode and self._voice_mode.is_recording:
            self._voice_mode._recorder.on_silence = None
            self._voice_mode.stop_recording()

        # Salir del modo conversación
        self._exit_conversation_mode()
        self._jarvis_tts.cancelled()
        self._set_state(JarvisState.IDLE)

    def _exit_conversation_mode(self) -> None:
        """Sale del modo conversación."""
        if self._conversation_mode:
            self._conversation_mode = False
            self._last_interaction_at = None
            logger.info("🔄 Conversation mode deactivated")

    def _check_conversation_timeout(self) -> None:
        """Verifica si el modo conversación ha expirado por timeout."""
        if not self._conversation_mode or not self._last_interaction_at:
            return

        # Solo verificar en estado IDLE (no mientras escucha o procesa)
        if self._state != JarvisState.IDLE:
            return

        elapsed = (datetime.now() - self._last_interaction_at).total_seconds()
        if elapsed >= self._conversation_timeout:
            logger.info(f"⏰ Conversation timeout ({self._conversation_timeout}s) - deactivating")
            self._exit_conversation_mode()
            self._jarvis_tts.speak("Modo conversación finalizado", block=False)

    def get_and_clear_pending_prompt(self) -> Optional[str]:
        """Obtiene y limpia el prompt pendiente."""
        prompt = self._pending_prompt
        if prompt:
            self._pending_prompt = None
            self._pending_prompt_at = None
            logger.info("Pending prompt retrieved and cleared")
        return prompt

    # =========================================================================
    # Internos
    # =========================================================================

    def _init_components(self) -> None:
        """Inicializa todos los componentes."""
        logger.debug("Initializing Jarvis components...")

        # Cámara (para presencia y preview)
        if self._enable_presence or self._show_preview:
            self._camera = Camera(
                camera_index=settings.camera_index,
                width=settings.camera_width,
                height=settings.camera_height,
            )

        # Presence checker
        if self._enable_presence:
            self._presence_checker = PresenceChecker(
                min_detection_confidence=0.5,
                absence_timeout=5.0,
            )

        # Hotkey manager
        if self._enable_hotkey:
            self._hotkey_manager = HotkeyManager()
            self._hotkey_manager.on_toggle_recording = self._on_hotkey_toggle
            self._hotkey_manager.on_cancel = self.cancel_recording
            self._hotkey_manager.on_stop = self.stop
            self._hotkey_manager.start()

        # Wake word detector
        if self._enable_wake_word:
            self._wake_word = WakeWordDetector()
            self._wake_word.on_wake_word(self._on_wake_word_detected)
            # NO iniciamos wake word aquí - lo iniciamos cuando hay presencia

        # Voice mode
        self._voice_mode = VoiceMode()

        logger.debug("Jarvis components initialized")

    def _cleanup(self) -> None:
        """Limpia recursos."""
        if self._hotkey_manager:
            self._hotkey_manager.stop()
            self._hotkey_manager = None

        if self._wake_word:
            self._wake_word.stop()
            self._wake_word = None

        if self._voice_mode and self._voice_mode.is_recording:
            self._voice_mode.stop_recording()
        self._voice_mode = None

        if self._presence_checker:
            self._presence_checker.close()
            self._presence_checker = None

        self._camera = None

    def _main_loop(self) -> None:
        """Loop principal."""
        logger.debug("Jarvis main loop started")

        frame_count = 0
        start_time = time.time()
        last_presence_state = False

        try:
            if self._camera:
                with self._camera as cam:
                    for frame in cam.stream():
                        if self._stop_event.is_set():
                            break

                        frame_count += 1

                        # Aplicar espejo
                        img = cv2.flip(frame.image.copy(), 1)
                        h, w = img.shape[:2]

                        # Crear frame para detección
                        detection_frame = Frame(
                            image=img,
                            width=w,
                            height=h,
                            timestamp=frame.timestamp,
                        )

                        # Verificar presencia
                        if self._presence_checker:
                            is_present = self._presence_checker.check(detection_frame)
                            self._stats.presence_detected = is_present

                            # Cambio de presencia
                            if is_present != last_presence_state:
                                last_presence_state = is_present
                                self._on_presence_change(is_present)

                        # Check timeout del modo conversación
                        self._check_conversation_timeout()

                        # Actualizar FPS
                        elapsed = time.time() - start_time
                        if elapsed > 0:
                            self._stats.fps = frame_count / elapsed

                        # Preview
                        if self._show_preview:
                            self._draw_preview(img)

            else:
                # Sin cámara, solo esperar
                while not self._stop_event.is_set():
                    time.sleep(0.1)

        except CameraError as e:
            logger.error(f"Camera error: {e}")
            self._set_state(JarvisState.ERROR)
        except Exception as e:
            logger.error(f"Error in main loop: {e}")
            self._set_state(JarvisState.ERROR)
        finally:
            if self._show_preview:
                cv2.destroyAllWindows()

        logger.debug("Jarvis main loop ended")

    def _on_presence_change(self, is_present: bool) -> None:
        """Callback cuando cambia la presencia."""
        if is_present:
            logger.info("👤 User detected - activating system")
            self._set_state(JarvisState.IDLE)

            # Iniciar wake word si está habilitado
            if self._wake_word and not self._wake_word.is_listening:
                self._wake_word.start()

            # Saludo inicial
            self._jarvis_tts.speak("Sistema activo", block=False)
        else:
            logger.info("👻 User left - deactivating system")
            self._set_state(JarvisState.INACTIVE)

            # Detener wake word
            if self._wake_word and self._wake_word.is_listening:
                self._wake_word.stop()

            # Cancelar grabación si hay
            if self._state == JarvisState.LISTENING:
                self.cancel_recording()

    def _on_hotkey_toggle(self) -> None:
        """Callback cuando se presiona el hotkey de toggle."""
        if self._state == JarvisState.IDLE:
            self.activate_recording()
        elif self._state == JarvisState.LISTENING:
            self.cancel_recording()

    def _on_wake_word_detected(self, result: WakeWordResult) -> None:
        """Callback cuando se detecta el wake word."""
        logger.info(f"🎯 Wake word detected: {result.word} (confidence={result.confidence:.2f})")

        if self._state == JarvisState.IDLE:
            # Pequeña pausa para que el wake word no se grabe
            time.sleep(0.3)
            self.activate_recording()

    def _is_exit_phrase(self, text: str) -> bool:
        """Verifica si el texto es una frase de salida."""
        text_lower = text.lower().strip()
        for phrase in EXIT_PHRASES:
            if phrase in text_lower:
                return True
        return False

    def _on_silence_detected(self) -> None:
        """Callback cuando VAD detecta silencio (3s)."""
        if self._state != JarvisState.LISTENING:
            return

        logger.info("🔇 Silence detected - processing...")
        self._set_state(JarvisState.PROCESSING)

        if not self._voice_mode:
            self._set_state(JarvisState.IDLE)
            return

        # Transcribir
        result = self._voice_mode.stop_and_transcribe()

        if result and result.text and result.text.strip():
            text = result.text.strip()
            logger.info(f"📝 Transcribed: '{text}'")

            # Verificar si es frase de salida
            if self._is_exit_phrase(text):
                logger.info("👋 Exit phrase detected - ending conversation")
                self._exit_conversation_mode()
                self._jarvis_tts.speak("Hasta luego señor", block=False)
                self._set_state(JarvisState.IDLE)
                return

            # Actualizar timestamp de interacción
            self._last_interaction_at = datetime.now()

            # Guardar como prompt pendiente
            self._pending_prompt = text
            self._pending_prompt_at = datetime.now()
            self._stats.last_prompt = text
            self._stats.last_prompt_at = datetime.now()
            self._stats.prompts_sent += 1

            # Notificar callbacks
            for cb in self._on_transcription:
                try:
                    cb(text)
                except Exception as e:
                    logger.error(f"Transcription callback error: {e}")

            # Enviar a Claude
            self._send_prompt(text)

            # Confirmar con voz
            self._jarvis_tts.speak("Entendido", block=False)

            # En modo conversación: volver a escuchar automáticamente después de un delay
            # El delay permite que Claude procese y responda primero
            if self._conversation_mode:
                logger.info("🔄 Conversation mode: will listen again after response")
                # No activamos inmediatamente - el MCP server lo hará después de que Claude responda
        else:
            logger.warning("No speech detected")
            self._jarvis_tts.speak("No escuché nada", block=False)

            # En modo conversación, igual volvemos a escuchar
            if self._conversation_mode:
                self._schedule_next_listen()

        self._set_state(JarvisState.IDLE)

    def _schedule_next_listen(self, delay: float = 1.0) -> None:
        """Programa la siguiente escucha en modo conversación."""
        def _delayed_listen():
            time.sleep(delay)
            if self._conversation_mode and self._state == JarvisState.IDLE:
                self.activate_recording(from_conversation=True)

        threading.Thread(target=_delayed_listen, daemon=True).start()

    def _send_prompt(self, prompt: str) -> None:
        """
        Guarda el prompt para que Claude lo obtenga via submit_voice_prompt.

        En modo /jarvis, Claude llama submit_voice_prompt automáticamente
        después de cada respuesta, obteniendo el prompt sin necesidad de
        pyautogui ni clipboard.

        El prompt ya está guardado en self._pending_prompt por _on_silence_detected.
        Esta función solo loguea y opcionalmente notifica.
        """
        logger.info(f"📋 Prompt ready for Claude: '{prompt[:50]}...'")
        logger.info("   → Claude will get it via submit_voice_prompt MCP tool")

        # El prompt ya está en self._pending_prompt
        # Claude lo obtendrá llamando submit_voice_prompt

    def _draw_preview(self, img: np.ndarray) -> None:
        """Dibuja la ventana de preview."""
        h, w = img.shape[:2]

        # Colores por estado
        state_colors = {
            JarvisState.INACTIVE: (100, 100, 100),
            JarvisState.IDLE: (0, 200, 0),
            JarvisState.LISTENING: (0, 100, 255),
            JarvisState.PROCESSING: (0, 200, 255),
            JarvisState.ERROR: (0, 0, 200),
        }
        color = state_colors.get(self._state, (255, 255, 255))

        # Barra superior
        cv2.rectangle(img, (0, 0), (w, 60), (20, 20, 20), -1)

        # Estado
        state_text = self._state.name
        if self._state == JarvisState.LISTENING:
            # Indicador REC pulsante
            if int(time.time() * 3) % 2:
                cv2.circle(img, (w - 25, 30), 10, (0, 0, 255), -1)
            state_text = "LISTENING [REC]"

        cv2.putText(img, state_text, (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, color, 2)

        # Presencia
        presence_text = "👤" if self._stats.presence_detected else "👻"
        cv2.putText(img, presence_text, (w - 60, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)

        # Último prompt
        if self._stats.last_prompt:
            text = self._stats.last_prompt
            if len(text) > 50:
                text = text[:47] + "..."
            cv2.putText(img, f"Last: {text}", (10, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)

        # Instrucciones
        cv2.putText(
            img,
            "Ctrl+Shift+G o 'Hey Jarvis' para activar | Esc para cancelar",
            (10, h - 5),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.4,
            (150, 150, 150),
            1,
        )

        cv2.imshow("Jarvis", img)

        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            self._stop_event.set()
        elif key == 27:  # Escape
            self.cancel_recording()

    # =========================================================================
    # API para MCP
    # =========================================================================

    def to_dict(self) -> dict:
        """Convierte el estado a diccionario."""
        return {
            "state": self._state.name,
            "is_running": self._running,
            "user_present": self.is_user_present,
            "pending_prompt": self._pending_prompt,
            "conversation_mode": self._conversation_mode,
            "stats": {
                "prompts_sent": self._stats.prompts_sent,
                "last_prompt": self._stats.last_prompt,
                "last_prompt_at": self._stats.last_prompt_at.isoformat() if self._stats.last_prompt_at else None,
                "fps": round(self._stats.fps, 1),
            },
        }

    def continue_listening(self) -> None:
        """Reactiva la escucha en modo conversación (llamado después de que Claude responde)."""
        if not self._conversation_mode:
            logger.debug("Not in conversation mode, skipping continue_listening")
            return

        if self._state != JarvisState.IDLE:
            logger.debug(f"Cannot continue listening in state {self._state.name}")
            return

        logger.info("🔄 Continuing conversation - listening again...")
        self._schedule_next_listen(delay=0.5)
