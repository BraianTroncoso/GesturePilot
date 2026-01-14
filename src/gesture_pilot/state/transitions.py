"""
Definición de transiciones entre estados.

Una transición es una regla que dice:
"Si estoy en estado X y ocurre evento Y, voy al estado Z"

Ejemplo:
    (IDLE, OPEN_PALM) → LISTENING
    (LISTENING, CLOSED_FIST) → PROCESSING

Este módulo define:
1. Tipos de eventos que causan transiciones
2. Tabla de transiciones válidas
3. Funciones para validar y ejecutar transiciones
"""

from dataclasses import dataclass
from enum import Enum, auto
from typing import Callable

from gesture_pilot.gesture.gestures import GestureType
from gesture_pilot.state.states import State


class EventType(Enum):
    """
    Tipos de eventos que pueden causar transiciones.

    No solo gestos - también timeouts, errores, y eventos del sistema.
    """

    # === Eventos de Gestos ===
    GESTURE_OPEN_PALM = auto()    # ✋ Usuario abrió la mano
    GESTURE_CLOSED_FIST = auto()  # ✊ Usuario cerró el puño
    GESTURE_THUMBS_UP = auto()    # 👍 Usuario confirmó
    GESTURE_THUMBS_DOWN = auto()  # 👎 Usuario canceló
    GESTURE_PEACE = auto()        # ✌️ Usuario pausó/resumió

    # === Eventos de Sistema ===
    TIMEOUT = auto()              # Timeout del estado actual
    PROCESSING_COMPLETE = auto()  # Transcripción terminada
    EXECUTION_COMPLETE = auto()   # Comando ejecutado
    ERROR = auto()                # Ocurrió un error
    RESET = auto()                # Reset manual del sistema


# Mapeo de GestureType a EventType
GESTURE_TO_EVENT: dict[GestureType, EventType] = {
    GestureType.OPEN_PALM: EventType.GESTURE_OPEN_PALM,
    GestureType.CLOSED_FIST: EventType.GESTURE_CLOSED_FIST,
    GestureType.THUMBS_UP: EventType.GESTURE_THUMBS_UP,
    GestureType.THUMBS_DOWN: EventType.GESTURE_THUMBS_DOWN,
    GestureType.PEACE: EventType.GESTURE_PEACE,
}


def gesture_to_event(gesture: GestureType) -> EventType | None:
    """
    Convierte un GestureType a EventType.

    Args:
        gesture: El tipo de gesto

    Returns:
        EventType correspondiente, o None si el gesto no tiene evento
    """
    return GESTURE_TO_EVENT.get(gesture)


@dataclass(frozen=True)
class Transition:
    """
    Define una transición válida.

    frozen=True hace la clase inmutable (no modificable).
    Esto es importante porque las transiciones son reglas fijas.

    Attributes:
        from_state: Estado de origen
        event: Evento que causa la transición
        to_state: Estado de destino
        description: Descripción legible de la transición
    """

    from_state: State
    event: EventType
    to_state: State
    description: str = ""


# =============================================================================
# Tabla de Transiciones
# =============================================================================
# Esta es la "tabla de verdad" de nuestra máquina de estados.
# Define TODAS las transiciones válidas del sistema.

TRANSITIONS: list[Transition] = [
    # === Desde IDLE ===
    Transition(
        from_state=State.IDLE,
        event=EventType.GESTURE_OPEN_PALM,
        to_state=State.LISTENING,
        description="Usuario levanta mano abierta → empezar a escuchar",
    ),

    # === Desde LISTENING ===
    Transition(
        from_state=State.LISTENING,
        event=EventType.GESTURE_CLOSED_FIST,
        to_state=State.PROCESSING,
        description="Usuario cierra puño → procesar audio",
    ),
    Transition(
        from_state=State.LISTENING,
        event=EventType.GESTURE_PEACE,
        to_state=State.PAUSED,
        description="Usuario hace paz → pausar",
    ),
    Transition(
        from_state=State.LISTENING,
        event=EventType.TIMEOUT,
        to_state=State.IDLE,
        description="Timeout sin actividad → volver a idle",
    ),
    Transition(
        from_state=State.LISTENING,
        event=EventType.ERROR,
        to_state=State.ERROR,
        description="Error durante escucha",
    ),

    # === Desde PAUSED ===
    Transition(
        from_state=State.PAUSED,
        event=EventType.GESTURE_PEACE,
        to_state=State.LISTENING,
        description="Usuario hace paz de nuevo → resumir",
    ),
    Transition(
        from_state=State.PAUSED,
        event=EventType.GESTURE_CLOSED_FIST,
        to_state=State.IDLE,
        description="Usuario cierra puño en pausa → cancelar",
    ),
    Transition(
        from_state=State.PAUSED,
        event=EventType.TIMEOUT,
        to_state=State.IDLE,
        description="Timeout en pausa → volver a idle",
    ),

    # === Desde PROCESSING ===
    Transition(
        from_state=State.PROCESSING,
        event=EventType.PROCESSING_COMPLETE,
        to_state=State.PREVIEW,
        description="Procesamiento terminado → mostrar preview",
    ),
    Transition(
        from_state=State.PROCESSING,
        event=EventType.ERROR,
        to_state=State.ERROR,
        description="Error durante procesamiento",
    ),

    # === Desde PREVIEW ===
    Transition(
        from_state=State.PREVIEW,
        event=EventType.GESTURE_THUMBS_UP,
        to_state=State.EXECUTING,
        description="Usuario confirma → ejecutar",
    ),
    Transition(
        from_state=State.PREVIEW,
        event=EventType.GESTURE_THUMBS_DOWN,
        to_state=State.LISTENING,
        description="Usuario cancela → volver a escuchar",
    ),
    Transition(
        from_state=State.PREVIEW,
        event=EventType.TIMEOUT,
        to_state=State.IDLE,
        description="Timeout en preview → volver a idle",
    ),

    # === Desde EXECUTING ===
    Transition(
        from_state=State.EXECUTING,
        event=EventType.EXECUTION_COMPLETE,
        to_state=State.IDLE,
        description="Ejecución completada → volver a idle",
    ),
    Transition(
        from_state=State.EXECUTING,
        event=EventType.ERROR,
        to_state=State.ERROR,
        description="Error durante ejecución",
    ),

    # === Desde ERROR ===
    Transition(
        from_state=State.ERROR,
        event=EventType.RESET,
        to_state=State.IDLE,
        description="Reset desde error → volver a idle",
    ),
    Transition(
        from_state=State.ERROR,
        event=EventType.GESTURE_OPEN_PALM,
        to_state=State.IDLE,
        description="Usuario hace gesto de reset → volver a idle",
    ),

    # === Reset global (desde cualquier estado excepto ERROR) ===
    # Estos se manejan especialmente en la máquina de estados
]


# Crear un índice para búsqueda rápida: (from_state, event) → Transition
TRANSITION_MAP: dict[tuple[State, EventType], Transition] = {
    (t.from_state, t.event): t for t in TRANSITIONS
}


def get_transition(from_state: State, event: EventType) -> Transition | None:
    """
    Busca una transición válida.

    Args:
        from_state: Estado actual
        event: Evento que ocurrió

    Returns:
        Transition si es válida, None si no existe
    """
    return TRANSITION_MAP.get((from_state, event))


def is_valid_transition(from_state: State, event: EventType) -> bool:
    """
    Verifica si una transición es válida.

    Args:
        from_state: Estado actual
        event: Evento que ocurrió

    Returns:
        True si la transición es válida
    """
    return (from_state, event) in TRANSITION_MAP


def get_valid_events(from_state: State) -> list[EventType]:
    """
    Obtiene todos los eventos válidos desde un estado.

    Útil para saber qué gestos son relevantes en el estado actual.

    Args:
        from_state: Estado actual

    Returns:
        Lista de eventos que causan transiciones válidas
    """
    return [
        event
        for (state, event) in TRANSITION_MAP.keys()
        if state == from_state
    ]


def get_valid_gestures(from_state: State) -> list[GestureType]:
    """
    Obtiene los gestos que causan transiciones desde un estado.

    Args:
        from_state: Estado actual

    Returns:
        Lista de GestureType que son relevantes
    """
    valid_events = get_valid_events(from_state)
    gestures = []

    for gesture, event in GESTURE_TO_EVENT.items():
        if event in valid_events:
            gestures.append(gesture)

    return gestures
