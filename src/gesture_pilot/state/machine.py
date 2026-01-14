"""
Máquina de estados principal de GesturePilot.

Esta clase es el "cerebro" del sistema:
1. Mantiene el estado actual
2. Recibe eventos (gestos, timeouts, etc.)
3. Ejecuta transiciones válidas
4. Notifica cambios via callbacks

Patrón Observer:
----------------
La máquina usa callbacks para notificar cambios de estado.
Otros componentes pueden "suscribirse" a estos eventos:

    machine = StateMachine()
    machine.on_state_change(lambda old, new: print(f"{old} → {new}"))

Esto desacopla la máquina de estados de la lógica de UI/audio/etc.
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from loguru import logger

from gesture_pilot.config import settings
from gesture_pilot.gesture.gestures import GestureType
from gesture_pilot.state.states import State, StateContext
from gesture_pilot.state.transitions import (
    EventType,
    Transition,
    get_transition,
    get_valid_events,
    get_valid_gestures,
    gesture_to_event,
)


# Tipo para callbacks de cambio de estado
StateChangeCallback = Callable[[State, State, StateContext], None]

# Tipo para callbacks de eventos
EventCallback = Callable[[EventType, StateContext], None]


@dataclass
class StateMachineConfig:
    """
    Configuración de la máquina de estados.

    Attributes:
        listening_timeout_ms: Timeout en LISTENING antes de volver a IDLE
        preview_timeout_ms: Timeout en PREVIEW antes de volver a IDLE
        paused_timeout_ms: Timeout en PAUSED antes de volver a IDLE
        auto_reset_on_error: Si True, resetea automáticamente desde ERROR
    """

    listening_timeout_ms: int = 30000   # 30 segundos
    preview_timeout_ms: int = 10000     # 10 segundos
    paused_timeout_ms: int = 60000      # 1 minuto
    auto_reset_on_error: bool = True
    error_reset_delay_ms: int = 3000    # 3 segundos antes de reset


class StateMachine:
    """
    Máquina de estados principal.

    Uso básico:
    -----------
    ```python
    machine = StateMachine()

    # Suscribirse a cambios de estado
    machine.on_state_change(lambda old, new, ctx: print(f"{old} → {new}"))

    # Procesar un gesto
    machine.process_gesture(GestureType.OPEN_PALM)

    # O enviar evento directamente
    machine.send_event(EventType.TIMEOUT)
    ```
    """

    def __init__(self, config: StateMachineConfig | None = None):
        """
        Inicializa la máquina de estados.

        Args:
            config: Configuración opcional. Si None, usa defaults.
        """
        self.config = config or StateMachineConfig(
            listening_timeout_ms=settings.listening_timeout_s * 1000,
            preview_timeout_ms=settings.preview_timeout_s * 1000,
        )

        # Estado actual
        self._context = StateContext(state=State.IDLE)

        # Callbacks
        self._state_change_callbacks: list[StateChangeCallback] = []
        self._event_callbacks: list[EventCallback] = []

        # Historial de estados (útil para debug)
        self._history: list[tuple[datetime, State, EventType | None]] = []
        self._max_history = 100

        # Tarea de timeout
        self._timeout_task: asyncio.Task | None = None

        logger.info(f"StateMachine initialized in state: {self._context.state.name}")

    # =========================================================================
    # Propiedades
    # =========================================================================

    @property
    def state(self) -> State:
        """Estado actual."""
        return self._context.state

    @property
    def context(self) -> StateContext:
        """Contexto completo del estado actual."""
        return self._context

    @property
    def valid_events(self) -> list[EventType]:
        """Eventos válidos en el estado actual."""
        return get_valid_events(self.state)

    @property
    def valid_gestures(self) -> list[GestureType]:
        """Gestos que causan transiciones en el estado actual."""
        return get_valid_gestures(self.state)

    # =========================================================================
    # Callbacks / Observers
    # =========================================================================

    def on_state_change(self, callback: StateChangeCallback) -> None:
        """
        Registra un callback para cambios de estado.

        El callback recibe: (old_state, new_state, new_context)

        Args:
            callback: Función a llamar cuando cambie el estado
        """
        self._state_change_callbacks.append(callback)

    def on_event(self, callback: EventCallback) -> None:
        """
        Registra un callback para todos los eventos.

        El callback recibe: (event, context)

        Args:
            callback: Función a llamar cuando se reciba un evento
        """
        self._event_callbacks.append(callback)

    def _notify_state_change(self, old_state: State, new_state: State) -> None:
        """Notifica a todos los callbacks de cambio de estado."""
        for callback in self._state_change_callbacks:
            try:
                callback(old_state, new_state, self._context)
            except Exception as e:
                logger.error(f"Error in state change callback: {e}")

    def _notify_event(self, event: EventType) -> None:
        """Notifica a todos los callbacks de eventos."""
        for callback in self._event_callbacks:
            try:
                callback(event, self._context)
            except Exception as e:
                logger.error(f"Error in event callback: {e}")

    # =========================================================================
    # Procesamiento de eventos
    # =========================================================================

    def send_event(self, event: EventType, data: dict[str, Any] | None = None) -> bool:
        """
        Envía un evento a la máquina de estados.

        Args:
            event: El evento a procesar
            data: Datos adicionales para pasar al nuevo estado

        Returns:
            True si se ejecutó una transición, False si el evento fue ignorado
        """
        logger.debug(f"Event received: {event.name} in state {self.state.name}")

        # Notificar el evento
        self._notify_event(event)

        # Buscar transición válida
        transition = get_transition(self.state, event)

        if transition is None:
            logger.debug(f"No transition for {event.name} in state {self.state.name}")
            return False

        # Ejecutar transición
        self._execute_transition(transition, data)
        return True

    def process_gesture(self, gesture: GestureType, data: dict[str, Any] | None = None) -> bool:
        """
        Procesa un gesto detectado.

        Convierte el gesto a evento y lo envía a la máquina.

        Args:
            gesture: El tipo de gesto detectado
            data: Datos adicionales

        Returns:
            True si el gesto causó una transición
        """
        event = gesture_to_event(gesture)

        if event is None:
            logger.debug(f"Gesture {gesture.name} has no associated event")
            return False

        return self.send_event(event, data)

    def _execute_transition(
        self, transition: Transition, data: dict[str, Any] | None = None
    ) -> None:
        """
        Ejecuta una transición.

        Args:
            transition: La transición a ejecutar
            data: Datos para el nuevo estado
        """
        old_state = self.state
        new_state = transition.to_state

        logger.info(
            f"Transition: {old_state.name} → {new_state.name} "
            f"(event: {transition.event.name})"
        )

        # Guardar en historial
        self._add_to_history(old_state, transition.event)

        # Crear nuevo contexto
        self._context = StateContext(
            state=new_state,
            entered_at=datetime.now(),
            data=data or {},
            previous_state=old_state,
        )

        # Cancelar timeout anterior
        self._cancel_timeout()

        # Configurar nuevo timeout si aplica
        self._setup_timeout()

        # Notificar cambio
        self._notify_state_change(old_state, new_state)

    # =========================================================================
    # Timeouts
    # =========================================================================

    def _setup_timeout(self) -> None:
        """Configura timeout para el estado actual si aplica."""
        timeout_ms = self._get_timeout_for_state(self.state)

        if timeout_ms is None:
            return

        # Solo configurar si hay un event loop corriendo
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            # No hay event loop, no podemos usar asyncio
            logger.debug("No event loop, timeout not set")
            return

        async def timeout_handler():
            await asyncio.sleep(timeout_ms / 1000)
            logger.info(f"Timeout in state {self.state.name}")
            self.send_event(EventType.TIMEOUT)

        self._timeout_task = loop.create_task(timeout_handler())
        logger.debug(f"Timeout set: {timeout_ms}ms for state {self.state.name}")

    def _cancel_timeout(self) -> None:
        """Cancela el timeout actual si existe."""
        if self._timeout_task and not self._timeout_task.done():
            self._timeout_task.cancel()
            self._timeout_task = None

    def _get_timeout_for_state(self, state: State) -> int | None:
        """Obtiene el timeout en ms para un estado, o None si no tiene."""
        timeouts = {
            State.LISTENING: self.config.listening_timeout_ms,
            State.PAUSED: self.config.paused_timeout_ms,
            State.PREVIEW: self.config.preview_timeout_ms,
        }
        return timeouts.get(state)

    # =========================================================================
    # Historial
    # =========================================================================

    def _add_to_history(self, state: State, event: EventType | None) -> None:
        """Agrega una entrada al historial."""
        self._history.append((datetime.now(), state, event))

        # Limitar tamaño del historial
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]

    def get_history(self) -> list[dict[str, Any]]:
        """Obtiene el historial de estados."""
        return [
            {
                "timestamp": ts.isoformat(),
                "state": state.name,
                "event": event.name if event else None,
            }
            for ts, state, event in self._history
        ]

    # =========================================================================
    # Control manual
    # =========================================================================

    def reset(self) -> None:
        """
        Resetea la máquina al estado IDLE.

        Útil para recuperación de errores o reset manual.
        """
        logger.info("StateMachine reset to IDLE")
        self._cancel_timeout()

        old_state = self.state
        self._context = StateContext(
            state=State.IDLE,
            entered_at=datetime.now(),
            previous_state=old_state,
        )

        if old_state != State.IDLE:
            self._notify_state_change(old_state, State.IDLE)

    def set_error(self, message: str) -> None:
        """
        Pone la máquina en estado de error.

        Args:
            message: Mensaje de error
        """
        logger.error(f"StateMachine error: {message}")

        old_state = self.state
        self._context = StateContext(
            state=State.ERROR,
            entered_at=datetime.now(),
            previous_state=old_state,
            error_message=message,
        )

        self._notify_state_change(old_state, State.ERROR)

        # Auto-reset si está configurado
        if self.config.auto_reset_on_error:
            self._schedule_auto_reset()

    def _schedule_auto_reset(self) -> None:
        """Programa un reset automático después de un error."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return

        async def auto_reset():
            await asyncio.sleep(self.config.error_reset_delay_ms / 1000)
            if self.state == State.ERROR:
                logger.info("Auto-reset from ERROR state")
                self.reset()

        loop.create_task(auto_reset())

    # =========================================================================
    # Datos del estado
    # =========================================================================

    def set_data(self, key: str, value: Any) -> None:
        """Guarda un dato en el contexto del estado actual."""
        self._context.data[key] = value

    def get_data(self, key: str, default: Any = None) -> Any:
        """Obtiene un dato del contexto del estado actual."""
        return self._context.data.get(key, default)

    def to_dict(self) -> dict[str, Any]:
        """Convierte el estado completo a diccionario para JSON."""
        return {
            "state": self.state.name,
            "context": self._context.to_dict(),
            "valid_events": [e.name for e in self.valid_events],
            "valid_gestures": [g.name for g in self.valid_gestures],
        }
