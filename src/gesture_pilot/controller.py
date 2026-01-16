"""
GesturePilot Controller - El orquestador principal.

Este módulo es el "director de orquesta" que integra todos los componentes:
- Camera: Captura de video
- HandDetector: Detección de manos
- GestureClassifier: Clasificación de gestos
- GestureTracker: Tracking con hold time
- StateMachine: Máquina de estados

¿Por qué un Controller?
-----------------------
Sin un controller, tendríamos que coordinar manualmente todos estos
componentes en cada lugar donde los usemos. El controller:

1. Encapsula la complejidad
2. Corre en un thread separado (no bloquea)
3. Expone una API simple: start(), stop(), get_state()
4. Maneja errores y reconexión de cámara

Patrón usado: Facade + Observer
- Facade: Interfaz simple para sistema complejo
- Observer: Callbacks para notificar cambios
"""

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Any, Callable

import cv2
import numpy as np
from loguru import logger

from gesture_pilot.config import settings
from gesture_pilot.gesture import (
    Camera,
    CameraError,
    GestureClassifier,
    GestureTracker,
    GestureType,
    HandDetector,
    HandDetection,
)
from gesture_pilot.integration.tts import get_jarvis
from gesture_pilot.state import (
    State,
    StateMachine,
    StateMachineConfig,
    EventType,
)
from gesture_pilot.integration import (
    VoiceMode,
    VoiceModeStatus,
    TranscriptionResult,
)


class ControllerStatus(Enum):
    """
    Estado del controller (no confundir con State de la máquina).

    Esto indica si el controller está corriendo, no el estado del flujo.
    """
    STOPPED = auto()      # Controller detenido
    STARTING = auto()     # Iniciando cámara/detector
    RUNNING = auto()      # Corriendo normalmente
    PAUSED = auto()       # Pausado temporalmente
    ERROR = auto()        # Error (cámara desconectada, etc.)


# Tipo para callbacks
StateChangeCallback = Callable[[State, State], None]
GestureCallback = Callable[[GestureType], None]
StatusChangeCallback = Callable[[ControllerStatus, ControllerStatus], None]
TranscriptionCallback = Callable[[TranscriptionResult], None]


@dataclass
class ControllerStats:
    """
    Estadísticas del controller.

    Útil para debugging y monitoreo.
    """
    frames_processed: int = 0
    gestures_detected: int = 0
    hands_detected: int = 0
    fps: float = 0.0
    started_at: datetime | None = None
    last_gesture: GestureType = GestureType.NONE
    last_gesture_at: datetime | None = None
    last_transcription: str | None = None
    last_transcription_at: datetime | None = None
    # Prompt pendiente de enviar a Claude Code
    pending_prompt: str | None = None
    pending_prompt_at: datetime | None = None


class GesturePilotController:
    """
    Controller principal de GesturePilot.

    Uso básico:
    -----------
    ```python
    controller = GesturePilotController()

    # Suscribirse a cambios de estado
    controller.on_state_change(lambda old, new: print(f"{old} → {new}"))

    # Iniciar detección
    controller.start()

    # ... el controller corre en background ...

    # Obtener estado actual
    print(controller.state)  # State.IDLE

    # Detener
    controller.stop()
    ```

    Threading:
    ----------
    El controller corre en un thread separado. Esto significa que:
    - start() retorna inmediatamente
    - La detección ocurre en background
    - Los callbacks se llaman desde el thread del controller

    Si necesitas actualizar UI desde un callback, usa queue o similar.
    """

    def __init__(
        self,
        camera_index: int | None = None,
        hold_time_ms: int | None = None,
        state_machine_config: StateMachineConfig | None = None,
        voice_enabled: bool | None = None,
        show_preview: bool | None = None,
        camera_mirror: bool | None = None,
        enable_hotkey: bool = True,  # Habilitar Ctrl+Shift+G
    ):
        """
        Inicializa el controller.

        Args:
            camera_index: Índice de cámara (default: settings.camera_index)
            hold_time_ms: Tiempo de hold para gestos (default: settings.gesture_hold_time_ms)
            state_machine_config: Configuración de máquina de estados
            voice_enabled: Habilitar grabación/transcripción de voz
            show_preview: Mostrar ventana de preview (default: settings.show_preview)
            camera_mirror: Aplicar espejo horizontal (default: settings.camera_mirror)
            enable_hotkey: Habilitar Ctrl+Shift+G para activar grabación
        """
        # Configuración
        self._camera_index = camera_index or settings.camera_index
        self._hold_time_ms = hold_time_ms or settings.gesture_hold_time_ms
        self._sm_config = state_machine_config
        self._voice_enabled = voice_enabled if voice_enabled is not None else settings.voice_enabled
        self._show_preview = show_preview if show_preview is not None else settings.show_preview
        self._camera_mirror = camera_mirror if camera_mirror is not None else settings.camera_mirror
        self._enable_hotkey = enable_hotkey

        # Componentes (se inicializan en start())
        self._camera: Camera | None = None
        self._detector: HandDetector | None = None
        self._classifier: GestureClassifier | None = None
        self._tracker: GestureTracker | None = None
        self._state_machine: StateMachine | None = None

        # Voice Mode
        self._voice_mode: VoiceMode | None = None
        if self._voice_enabled:
            self._voice_mode = VoiceMode()

        # Hotkey Manager
        self._hotkey_manager = None
        if self._enable_hotkey:
            try:
                from gesture_pilot.integration.hotkey import HotkeyManager
                self._hotkey_manager = HotkeyManager()
                self._hotkey_manager.on_toggle_recording = self._on_hotkey_toggle
                self._hotkey_manager.on_cancel = self._on_hotkey_cancel
                logger.info("Hotkey support enabled (Ctrl+Shift+G)")
            except Exception as e:
                logger.warning(f"Hotkey support disabled: {e}")

        # Estado del controller
        self._status = ControllerStatus.STOPPED
        self._stats = ControllerStats()

        # Threading
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

        # Callbacks
        self._state_callbacks: list[StateChangeCallback] = []
        self._gesture_callbacks: list[GestureCallback] = []
        self._status_callbacks: list[StatusChangeCallback] = []
        self._transcription_callbacks: list[TranscriptionCallback] = []

        # Último gesto procesado (para evitar repeticiones)
        self._last_held_gesture = GestureType.NONE

        # Para el preview
        self._current_frame: np.ndarray | None = None
        self._current_gesture = GestureType.NONE

        # Jarvis TTS - saludo inicial
        self._first_greeting = True  # Para saludar solo la primera vez
        self._jarvis = get_jarvis()

        logger.info(
            f"GesturePilotController initialized "
            f"(voice={self._voice_enabled}, preview={self._show_preview}, "
            f"mirror={self._camera_mirror}, hotkey={self._enable_hotkey})"
        )

    # =========================================================================
    # Propiedades
    # =========================================================================

    @property
    def status(self) -> ControllerStatus:
        """Estado del controller (STOPPED, RUNNING, etc.)."""
        return self._status

    @property
    def is_running(self) -> bool:
        """True si el controller está corriendo."""
        return self._status == ControllerStatus.RUNNING

    @property
    def state(self) -> State:
        """Estado actual de la máquina de estados."""
        if self._state_machine is None:
            return State.IDLE
        return self._state_machine.state

    @property
    def state_machine(self) -> StateMachine | None:
        """Acceso a la máquina de estados (puede ser None si no está corriendo)."""
        return self._state_machine

    @property
    def valid_gestures(self) -> list[GestureType]:
        """Gestos válidos en el estado actual."""
        if self._state_machine is None:
            return []
        return self._state_machine.valid_gestures

    @property
    def stats(self) -> ControllerStats:
        """Estadísticas del controller."""
        return self._stats

    @property
    def voice_mode(self) -> VoiceMode | None:
        """Acceso al módulo de voz (None si no está habilitado)."""
        return self._voice_mode

    @property
    def voice_enabled(self) -> bool:
        """True si el modo de voz está habilitado."""
        return self._voice_enabled and self._voice_mode is not None

    @property
    def last_transcription(self) -> str | None:
        """Última transcripción de voz."""
        return self._stats.last_transcription

    @property
    def pending_prompt(self) -> str | None:
        """Prompt pendiente de enviar a Claude Code (confirmado con 👍)."""
        return self._stats.pending_prompt

    @property
    def has_pending_prompt(self) -> bool:
        """True si hay un prompt pendiente de enviar."""
        return self._stats.pending_prompt is not None

    def get_and_clear_pending_prompt(self) -> str | None:
        """
        Obtiene el prompt pendiente y lo limpia.

        Returns:
            El prompt pendiente o None si no hay ninguno.
        """
        prompt = self._stats.pending_prompt
        if prompt:
            self._stats.pending_prompt = None
            self._stats.pending_prompt_at = None
            logger.info("Pending prompt retrieved and cleared")
        return prompt

    # =========================================================================
    # Callbacks
    # =========================================================================

    def on_state_change(self, callback: StateChangeCallback) -> None:
        """
        Registra callback para cambios de estado de la máquina.

        Args:
            callback: Función(old_state, new_state)
        """
        self._state_callbacks.append(callback)

    def on_gesture(self, callback: GestureCallback) -> None:
        """
        Registra callback para gestos detectados (held).

        Args:
            callback: Función(gesture_type)
        """
        self._gesture_callbacks.append(callback)

    def on_status_change(self, callback: StatusChangeCallback) -> None:
        """
        Registra callback para cambios de status del controller.

        Args:
            callback: Función(old_status, new_status)
        """
        self._status_callbacks.append(callback)

    def on_transcription(self, callback: TranscriptionCallback) -> None:
        """
        Registra callback para transcripciones de voz.

        Args:
            callback: Función(TranscriptionResult)
        """
        self._transcription_callbacks.append(callback)

    def _notify_state_change(self, old: State, new: State, context) -> None:
        """Notifica cambio de estado a todos los callbacks."""
        # Manejar Voice Mode según transiciones
        self._handle_voice_on_state_change(old, new)

        for cb in self._state_callbacks:
            try:
                cb(old, new)
            except Exception as e:
                logger.error(f"Error in state callback: {e}")

    def _notify_gesture(self, gesture: GestureType) -> None:
        """Notifica gesto detectado a todos los callbacks."""
        for cb in self._gesture_callbacks:
            try:
                cb(gesture)
            except Exception as e:
                logger.error(f"Error in gesture callback: {e}")

    def _set_status(self, new_status: ControllerStatus) -> None:
        """Cambia el status y notifica."""
        if new_status == self._status:
            return

        old_status = self._status
        self._status = new_status
        logger.info(f"Controller status: {old_status.name} → {new_status.name}")

        for cb in self._status_callbacks:
            try:
                cb(old_status, new_status)
            except Exception as e:
                logger.error(f"Error in status callback: {e}")

    def _notify_transcription(self, result: TranscriptionResult) -> None:
        """Notifica transcripción a todos los callbacks."""
        # Guardar en stats
        self._stats.last_transcription = result.text
        self._stats.last_transcription_at = datetime.now()

        for cb in self._transcription_callbacks:
            try:
                cb(result)
            except Exception as e:
                logger.error(f"Error in transcription callback: {e}")

    def _handle_voice_on_state_change(self, old: State, new: State) -> None:
        """
        Maneja Voice Mode según cambios de estado.

        FLUJO SIMPLIFICADO:
        - IDLE → LISTENING: Iniciar grabación con VAD
        - Silencio 3s: Auto-procesar y enviar
        - Cancelar con ✊ si es necesario
        """
        if not self._voice_mode:
            return

        # Iniciar grabación cuando entramos a LISTENING
        if new == State.LISTENING and old != State.PAUSED:
            logger.info("🎤 Starting voice recording with VAD...")

            # Saludo de Jarvis la primera vez (en thread separado)
            if self._first_greeting:
                self._first_greeting = False
                def _greet():
                    try:
                        logger.info("🎩 Jarvis greeting...")
                        self._jarvis.speak("Hola señor Stark, en qué puedo ayudarlo", block=True)
                    except Exception as e:
                        logger.error(f"Jarvis greeting failed: {e}")
                threading.Thread(target=_greet, daemon=True).start()
                time.sleep(0.1)  # Pequeña pausa para que el audio inicie

            # Configurar callback de silencio para auto-procesar
            self._voice_mode._recorder.on_silence = self._on_silence_detected
            self._voice_mode.start_recording()

        # Si volvemos a IDLE, cancelar grabación
        elif new == State.IDLE and self._voice_mode.is_recording:
            logger.info("Canceling voice recording...")
            self._voice_mode._recorder.on_silence = None
            self._voice_mode.stop_recording()

    def _on_silence_detected(self) -> None:
        """
        Callback cuando VAD detecta silencio de 3 segundos.
        Auto-procesa y envía la transcripción a Claude Code.
        """
        if not self._voice_mode or not self._voice_mode.is_recording:
            return

        logger.info("🔇 Silence detected - auto-processing...")

        # Detener y transcribir
        result = self._voice_mode.stop_and_transcribe()

        if result and result.text and result.text.strip():
            logger.info(f"📝 Transcribed: '{result.text}'")
            self._notify_transcription(result)

            # Guardar como prompt pendiente
            self._stats.last_transcription = result.text
            self._stats.last_transcription_at = datetime.now()
            self._stats.pending_prompt = result.text
            self._stats.pending_prompt_at = datetime.now()

            # Escribir a archivo para envío automático
            self._write_prompt_file(result.text)

            logger.info(f"✅ Prompt ready: '{result.text[:50]}...'")
        else:
            logger.warning("No speech detected")

        # Volver a IDLE
        if self._state_machine:
            self._state_machine.reset()

    def _write_prompt_file(self, prompt: str) -> None:
        """
        Guarda el prompt para que Claude lo obtenga via submit_voice_prompt.

        En modo /jarvis, Claude llama submit_voice_prompt automáticamente
        después de cada respuesta. No necesitamos pyautogui ni clipboard.

        El prompt ya está en self._stats.pending_prompt.
        Claude lo obtendrá llamando submit_voice_prompt.
        """
        import os

        # Escribir a archivo (backup, útil para debug)
        prompt_file = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            "gesture_prompt.txt"
        )
        try:
            with open(prompt_file, "w", encoding="utf-8") as f:
                f.write(prompt)
        except Exception as e:
            logger.error(f"Failed to write prompt file: {e}")

        # El prompt está listo - Claude lo obtendrá via MCP
        logger.info(f"📋 Prompt ready for Claude: '{prompt[:50]}...'")
        logger.info("   → Use /jarvis mode or call submit_voice_prompt to retrieve")

    # =========================================================================
    # Hotkey Handlers
    # =========================================================================

    def _on_hotkey_toggle(self) -> None:
        """Callback cuando se presiona Ctrl+Shift+G."""
        if not self._voice_mode:
            logger.warning("Voice mode not enabled")
            return

        current_state = self._state_machine.current_state if self._state_machine else State.IDLE

        if current_state == State.IDLE:
            # Activar grabación
            logger.info("🎤 Hotkey: Starting voice recording...")
            if self._state_machine:
                self._state_machine.handle_gesture(GestureType.OPEN_PALM)
            self._start_voice_recording()
        elif current_state == State.LISTENING:
            # Detener grabación manualmente (procesar)
            logger.info("🎤 Hotkey: Stopping voice recording...")
            self._on_silence_detected()

    def _on_hotkey_cancel(self) -> None:
        """Callback cuando se presiona Escape."""
        current_state = self._state_machine.current_state if self._state_machine else State.IDLE

        if current_state == State.LISTENING:
            logger.info("❌ Hotkey: Canceling recording...")
            if self._voice_mode and self._voice_mode.is_recording:
                self._voice_mode._recorder.on_silence = None
                self._voice_mode.stop_recording()
            if self._state_machine:
                self._state_machine.reset()

    # =========================================================================
    # Control
    # =========================================================================

    def start(self) -> bool:
        """
        Inicia el controller.

        Retorna inmediatamente - la detección corre en background.

        Returns:
            True si inició correctamente, False si ya estaba corriendo o hubo error
        """
        if self._status == ControllerStatus.RUNNING:
            logger.warning("Controller already running")
            return False

        logger.info("Starting GesturePilot controller...")
        self._set_status(ControllerStatus.STARTING)

        try:
            # Inicializar componentes
            self._init_components()

            # Resetear stats
            self._stats = ControllerStats(started_at=datetime.now())

            # Iniciar thread
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="GesturePilot-Controller",
                daemon=True,  # Se detiene cuando el programa principal termina
            )
            self._thread.start()

            # Iniciar hotkey manager si está habilitado
            if self._hotkey_manager:
                self._hotkey_manager.start()

            self._set_status(ControllerStatus.RUNNING)
            logger.info("Controller started successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to start controller: {e}")
            self._set_status(ControllerStatus.ERROR)
            self._cleanup()
            return False

    def stop(self) -> None:
        """
        Detiene el controller.

        Espera a que el thread termine limpiamente.
        """
        if self._status == ControllerStatus.STOPPED:
            return

        logger.info("Stopping controller...")

        # Señalar al thread que debe parar
        self._stop_event.set()

        # Esperar a que termine
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

        self._cleanup()
        self._set_status(ControllerStatus.STOPPED)
        logger.info("Controller stopped")

    def reset(self) -> None:
        """Resetea la máquina de estados a IDLE."""
        if self._state_machine:
            self._state_machine.reset()
            self._last_held_gesture = GestureType.NONE

    # =========================================================================
    # Internos
    # =========================================================================

    def _init_components(self) -> None:
        """Inicializa todos los componentes."""
        logger.debug("Initializing components...")

        # Detector de manos
        self._detector = HandDetector(
            min_detection_confidence=settings.min_detection_confidence,
            min_tracking_confidence=settings.min_tracking_confidence,
        )

        # Clasificador y tracker
        self._classifier = GestureClassifier()
        self._tracker = GestureTracker(hold_time_ms=self._hold_time_ms)

        # Máquina de estados
        self._state_machine = StateMachine(config=self._sm_config)
        self._state_machine.on_state_change(self._notify_state_change)

        # Cámara (se abre en el loop)
        self._camera = Camera(
            camera_index=self._camera_index,
            width=settings.camera_width,
            height=settings.camera_height,
        )

        logger.debug("Components initialized")

    def _cleanup(self) -> None:
        """Limpia recursos."""
        # Detener hotkey manager
        if self._hotkey_manager:
            self._hotkey_manager.stop()

        if self._detector:
            self._detector.close()
            self._detector = None

        if self._camera:
            # Camera se cierra sola al salir del context manager
            self._camera = None

        self._classifier = None
        self._tracker = None
        self._state_machine = None
        self._thread = None

    def _run_loop(self) -> None:
        """
        Loop principal de detección.

        Corre en un thread separado.
        """
        logger.debug("Detection loop started")

        frame_count = 0
        start_time = time.time()

        # Colores para cada estado
        STATE_COLORS = {
            State.IDLE: (128, 128, 128),      # Gris
            State.LISTENING: (0, 255, 0),      # Verde
            State.PROCESSING: (0, 165, 255),   # Naranja
            State.PAUSED: (255, 255, 0),       # Cyan
            State.PREVIEW: (255, 0, 255),      # Magenta
            State.EXECUTING: (0, 0, 255),      # Rojo
            State.ERROR: (0, 0, 200),          # Rojo oscuro
        }

        try:
            with self._camera as cam:
                for frame in cam.stream():
                    # Verificar si debemos parar
                    if self._stop_event.is_set():
                        break

                    frame_count += 1

                    # Obtener imagen y aplicar espejo (siempre activo)
                    img = cv2.flip(frame.image.copy(), 1)

                    h, w = img.shape[:2]

                    # Crear frame modificado para detección
                    from gesture_pilot.gesture.camera import Frame as CamFrame
                    detection_frame = CamFrame(
                        image=img,
                        width=w,
                        height=h,
                        timestamp=frame.timestamp,
                    )

                    # Detectar manos
                    hands = self._detector.detect(detection_frame)

                    gesture = GestureType.NONE
                    if hands:
                        self._stats.hands_detected += 1
                        hand = hands[0]

                        # Dibujar landmarks en el preview
                        if self._show_preview:
                            for lm in hand.landmarks:
                                cv2.circle(img, (int(lm.x * w), int(lm.y * h)), 3, (0, 255, 0), -1)

                        # Clasificar gesto
                        classification = self._classifier.classify(hand)
                        gesture = classification.gesture_type

                        self._process_hand(hand, frame.timestamp)
                    else:
                        # Sin mano, resetear último gesto
                        self._last_held_gesture = GestureType.NONE

                    self._current_gesture = gesture

                    # Actualizar stats
                    self._stats.frames_processed = frame_count
                    elapsed = time.time() - start_time
                    if elapsed > 0:
                        self._stats.fps = frame_count / elapsed

                    # Manejar transiciones automáticas
                    self._handle_auto_transitions()

                    # Calcular progreso del hold time
                    hold_progress = 0.0
                    if self._tracker:
                        hold_progress = self._tracker.get_hold_progress(frame.timestamp)

                    # Mostrar preview si está habilitado
                    if self._show_preview:
                        self._draw_preview(img, gesture, STATE_COLORS, hold_progress)

        except CameraError as e:
            logger.error(f"Camera error in loop: {e}")
            self._set_status(ControllerStatus.ERROR)
        except Exception as e:
            logger.error(f"Error in detection loop: {e}")
            self._set_status(ControllerStatus.ERROR)
        finally:
            if self._show_preview:
                cv2.destroyAllWindows()

        logger.debug(f"Detection loop ended: {frame_count} frames")

    def _process_hand(self, hand: HandDetection, timestamp: float) -> None:
        """
        Procesa una mano detectada.

        Args:
            hand: Detección de mano
            timestamp: Timestamp del frame
        """
        # Clasificar gesto
        classification = self._classifier.classify(hand)

        # Actualizar tracker
        state = self._tracker.update(classification, timestamp)

        # Si hay un gesto held y es diferente al último
        if (state.held_gesture != GestureType.NONE and
            state.held_gesture != self._last_held_gesture):

            self._last_held_gesture = state.held_gesture
            self._stats.gestures_detected += 1
            self._stats.last_gesture = state.held_gesture
            self._stats.last_gesture_at = datetime.now()

            # Notificar gesto
            self._notify_gesture(state.held_gesture)

            # THUMBS_DOWN = Cancelar todo (desde cualquier estado)
            if state.held_gesture == GestureType.THUMBS_DOWN:
                logger.info("👎 THUMBS DOWN - Canceling operation...")
                if self._voice_mode and self._voice_mode.is_recording:
                    self._voice_mode._recorder.on_silence = None
                    self._voice_mode.stop_recording()
                self._jarvis.cancelled()
                self._state_machine.reset()
                return

            # Procesar en máquina de estados si es válido
            if state.held_gesture in self._state_machine.valid_gestures:
                self._state_machine.process_gesture(state.held_gesture)
            else:
                logger.debug(
                    f"Gesture {state.held_gesture.name} ignored "
                    f"in state {self._state_machine.state.name}"
                )

    def _handle_auto_transitions(self) -> None:
        """
        Maneja transiciones automáticas.

        Algunos estados transicionan automáticamente:
        - PROCESSING → PREVIEW (cuando termina procesamiento)
        - EXECUTING → IDLE (cuando termina ejecución)

        En producción, estas transiciones serían disparadas por
        eventos reales (STT completado, comando ejecutado, etc.).
        Para demo, usamos timeouts.
        """
        if self._state_machine is None:
            return

        state = self._state_machine.state
        context = self._state_machine.context

        # PROCESSING → PREVIEW después de 1 segundo (simulado)
        if state == State.PROCESSING:
            if context.time_in_state_ms > 1000:
                self._state_machine.send_event(EventType.PROCESSING_COMPLETE)

        # EXECUTING → IDLE después de 500ms (simulado)
        elif state == State.EXECUTING:
            if context.time_in_state_ms > 500:
                self._state_machine.send_event(EventType.EXECUTION_COMPLETE)

    def _draw_preview(self, img: np.ndarray, gesture: GestureType, state_colors: dict, hold_progress: float = 0.0) -> None:
        """
        Dibuja la interfaz de preview con estado actual, grabación y gestos válidos.

        Args:
            img: Imagen a modificar (in-place)
            gesture: Gesto actual detectado
            state_colors: Diccionario de colores por estado
            hold_progress: Progreso del hold time (0.0 a 1.0)
        """
        h, w = img.shape[:2]
        state = self.state
        col = state_colors.get(state, (255, 255, 255))

        # =====================================================================
        # BARRA SUPERIOR - Estado principal
        # =====================================================================
        cv2.rectangle(img, (0, 0), (w, 90), (20, 20, 20), -1)

        # Estado con emoji
        state_emoji = {
            State.IDLE: "IDLE",
            State.LISTENING: "LISTENING [REC]",
            State.PROCESSING: "PROCESSING...",
            State.PAUSED: "PAUSED",
            State.PREVIEW: "PREVIEW",
            State.EXECUTING: "EXECUTING",
            State.ERROR: "ERROR",
        }
        state_text = state_emoji.get(state, state.name)
        cv2.putText(img, state_text, (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, col, 2)

        # Indicador de grabación pulsante
        if state == State.LISTENING and self._voice_mode and self._voice_mode.is_recording:
            # Círculo rojo pulsante
            pulse = int((time.time() * 3) % 2)  # Parpadea
            if pulse:
                cv2.circle(img, (w - 30, 35), 15, (0, 0, 255), -1)
            cv2.putText(img, "REC", (w - 70, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)

            # Tiempo de grabación
            if self._voice_mode._recorder and self._voice_mode._recorder._start_time:
                rec_time = time.time() - self._voice_mode._recorder._start_time
                cv2.putText(img, f"{rec_time:.1f}s", (w - 70, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)

        # Info secundaria
        info_text = f"Gesto: {gesture.name} | FPS: {self._stats.fps:.0f}"
        cv2.putText(img, info_text, (10, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (180, 180, 180), 1)

        # =====================================================================
        # BARRA DE PROGRESO DEL HOLD TIME
        # =====================================================================
        if hold_progress > 0 and gesture != GestureType.NONE:
            bar_y = 85
            bar_height = 5
            bar_width = int(w * hold_progress)
            # Fondo gris
            cv2.rectangle(img, (0, bar_y), (w, bar_y + bar_height), (60, 60, 60), -1)
            # Progreso en verde/amarillo
            progress_color = (0, 255, 0) if hold_progress < 0.8 else (0, 255, 255)
            cv2.rectangle(img, (0, bar_y), (bar_width, bar_y + bar_height), progress_color, -1)

        # =====================================================================
        # ÁREA CENTRAL - Transcripción
        # =====================================================================
        if self._stats.last_transcription:
            # Fondo semi-transparente para transcripción
            overlay = img.copy()
            cv2.rectangle(overlay, (10, h - 120), (w - 10, h - 50), (0, 0, 0), -1)
            cv2.addWeighted(overlay, 0.7, img, 0.3, 0, img)

            # Título
            cv2.putText(img, "Transcripcion:", (15, h - 100), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (100, 100, 100), 1)

            # Texto (truncar si es muy largo)
            text = self._stats.last_transcription
            if len(text) > 60:
                text = text[:57] + "..."
            cv2.putText(img, text, (15, h - 75), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 1)

            # Tiempo
            if self._stats.last_transcription_at:
                ago = (datetime.now() - self._stats.last_transcription_at).seconds
                cv2.putText(img, f"hace {ago}s", (w - 80, h - 100), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (100, 100, 100), 1)

        # =====================================================================
        # BARRA INFERIOR - Gestos válidos
        # =====================================================================
        cv2.rectangle(img, (0, h - 45), (w, h), col, -1)

        # Gestos válidos con emojis
        gesture_emojis = {
            GestureType.OPEN_PALM: "PALM",
            GestureType.CLOSED_FIST: "FIST",
            GestureType.THUMBS_UP: "UP",
            GestureType.THUMBS_DOWN: "DOWN",
            GestureType.PEACE: "PEACE",
        }
        valid_names = [gesture_emojis.get(g, g.name) for g in self.valid_gestures]
        valid_text = "Gestos validos: " + ", ".join(valid_names) if valid_names else "Ninguno"
        cv2.putText(img, valid_text, (10, h - 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)

        # Hint de teclado
        cv2.putText(img, "[Q] Salir  [R] Reset", (w - 150, h - 18), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)

        # Mostrar ventana
        cv2.imshow("GesturePilot", img)

        # Procesar eventos de teclado
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            self._stop_event.set()
        elif key == ord('r'):
            self.reset()

    # =========================================================================
    # API para MCP
    # =========================================================================

    def to_dict(self) -> dict[str, Any]:
        """
        Convierte el estado completo a diccionario.

        Útil para exponer via MCP tools.
        """
        return {
            "status": self._status.name,
            "is_running": self.is_running,
            "state": self.state.name,
            "valid_gestures": [g.name for g in self.valid_gestures],
            "stats": {
                "frames_processed": self._stats.frames_processed,
                "gestures_detected": self._stats.gestures_detected,
                "hands_detected": self._stats.hands_detected,
                "fps": round(self._stats.fps, 1),
                "started_at": self._stats.started_at.isoformat() if self._stats.started_at else None,
                "last_gesture": self._stats.last_gesture.name,
                "last_gesture_at": self._stats.last_gesture_at.isoformat() if self._stats.last_gesture_at else None,
                "last_transcription": self._stats.last_transcription,
                "last_transcription_at": self._stats.last_transcription_at.isoformat() if self._stats.last_transcription_at else None,
            },
            "voice_mode": self._voice_mode.to_dict() if self._voice_mode else None,
            "state_machine": self._state_machine.to_dict() if self._state_machine else None,
        }

    def send_event(self, event: EventType) -> bool:
        """
        Envía un evento manualmente a la máquina de estados.

        Útil para testing o control externo.

        Args:
            event: El evento a enviar

        Returns:
            True si causó una transición
        """
        if self._state_machine is None:
            return False
        return self._state_machine.send_event(event)
