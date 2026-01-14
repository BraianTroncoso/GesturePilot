"""
Definición de estados del sistema GesturePilot.

Una máquina de estados (State Machine) es un patrón donde:
1. El sistema solo puede estar en UN estado a la vez
2. Solo puede cambiar a ciertos estados (transiciones válidas)
3. Los cambios ocurren por eventos (gestos, timeouts, etc.)

Diagrama de estados:
-------------------

                                    START
                                      │
                                      ▼
                              ┌───────────────┐
                              │     IDLE      │◄──────────────────┐
                              │  (esperando)  │                   │
                              └───────┬───────┘                   │
                                      │                           │
                              detecta ✋ OPEN_PALM                │
                                      │                           │
                                      ▼                           │
                              ┌───────────────┐                   │
              ┌───────────────│   LISTENING   │───────────────┐   │
              │               │  (grabando)   │               │   │
              │               └───────┬───────┘               │   │
              │                       │                       │   │
      detecta ✌️ PEACE         detecta ✊ FIST          timeout 30s
              │                       │                       │   │
              ▼                       ▼                       │   │
      ┌───────────────┐       ┌───────────────┐              │   │
      │    PAUSED     │       │  PROCESSING   │              │   │
      │  (en pausa)   │       │ (transcribe)  │              │   │
      └───────┬───────┘       └───────┬───────┘              │   │
              │                       │                       │   │
      detecta ✌️ PEACE                ▼                       │   │
              │               ┌───────────────┐              │   │
              │               │    PREVIEW    │──────────────┤   │
              │               │  (mostrando)  │   timeout    │   │
              │               └───────┬───────┘              │   │
              │                       │                       │   │
              │               detecta 👍 o 👎                 │   │
              │                       │                       │   │
              │                       ▼                       │   │
              │               ┌───────────────┐              │   │
              │               │   EXECUTING   │──────────────┘   │
              │               │   (enviando)  │                   │
              │               └───────────────┘                   │
              │                                                   │
              └───────────────────────────────────────────────────┘

Estados:
--------
- IDLE: Esperando que el usuario haga un gesto
- LISTENING: Grabando audio (micrófono activo)
- PAUSED: Detección pausada temporalmente
- PROCESSING: Procesando/transcribiendo audio
- PREVIEW: Mostrando transcripción, esperando confirmación
- EXECUTING: Enviando comando a Claude
- ERROR: Estado de error (recuperable)
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Any


class State(Enum):
    """
    Estados posibles del sistema.

    Usamos Enum para garantizar que solo existan estos estados.
    auto() genera valores numéricos únicos automáticamente.
    """

    IDLE = auto()        # Esperando, listo para recibir gesto
    LISTENING = auto()   # Grabando audio del usuario
    PAUSED = auto()      # Detección pausada (usuario hizo ✌️)
    PROCESSING = auto()  # Procesando audio (transcribiendo)
    PREVIEW = auto()     # Mostrando preview, esperando 👍/👎
    EXECUTING = auto()   # Enviando a Claude, ejecutando
    ERROR = auto()       # Error recuperable


# Descripciones legibles de cada estado
STATE_DESCRIPTIONS: dict[State, str] = {
    State.IDLE: "Esperando gesto ✋ para comenzar",
    State.LISTENING: "🎤 Escuchando... habla tu comando",
    State.PAUSED: "⏸️ Pausado - haz ✌️ para continuar",
    State.PROCESSING: "⏳ Procesando audio...",
    State.PREVIEW: "📝 Revisa el comando - 👍 confirmar, 👎 cancelar",
    State.EXECUTING: "🚀 Ejecutando comando...",
    State.ERROR: "❌ Error - intentando recuperar...",
}

# Emojis para mostrar en UI
STATE_EMOJIS: dict[State, str] = {
    State.IDLE: "💤",
    State.LISTENING: "🎤",
    State.PAUSED: "⏸️",
    State.PROCESSING: "⏳",
    State.PREVIEW: "📝",
    State.EXECUTING: "🚀",
    State.ERROR: "❌",
}

# Colores para indicadores visuales (BGR para OpenCV)
STATE_COLORS: dict[State, tuple[int, int, int]] = {
    State.IDLE: (128, 128, 128),      # Gris
    State.LISTENING: (255, 165, 0),    # Naranja
    State.PAUSED: (255, 255, 0),       # Amarillo
    State.PROCESSING: (0, 255, 255),   # Cyan
    State.PREVIEW: (255, 0, 255),      # Magenta
    State.EXECUTING: (0, 255, 0),      # Verde
    State.ERROR: (0, 0, 255),          # Rojo
}


@dataclass
class StateContext:
    """
    Contexto asociado a un estado.

    Guarda información adicional que el estado necesita,
    como cuándo entró, datos temporales, etc.

    Attributes:
        state: El estado actual
        entered_at: Cuándo se entró a este estado
        data: Datos arbitrarios asociados al estado
        previous_state: El estado anterior (para volver atrás)
        error_message: Mensaje de error si state == ERROR
    """

    state: State
    entered_at: datetime = field(default_factory=datetime.now)
    data: dict[str, Any] = field(default_factory=dict)
    previous_state: State | None = None
    error_message: str | None = None

    @property
    def time_in_state_ms(self) -> float:
        """Tiempo en milisegundos desde que se entró al estado."""
        delta = datetime.now() - self.entered_at
        return delta.total_seconds() * 1000

    @property
    def description(self) -> str:
        """Descripción legible del estado."""
        return STATE_DESCRIPTIONS.get(self.state, "Estado desconocido")

    @property
    def emoji(self) -> str:
        """Emoji del estado."""
        return STATE_EMOJIS.get(self.state, "❓")

    @property
    def color(self) -> tuple[int, int, int]:
        """Color BGR del estado."""
        return STATE_COLORS.get(self.state, (128, 128, 128))

    def to_dict(self) -> dict[str, Any]:
        """Convierte a diccionario para JSON."""
        return {
            "state": self.state.name,
            "description": self.description,
            "emoji": self.emoji,
            "time_in_state_ms": self.time_in_state_ms,
            "entered_at": self.entered_at.isoformat(),
            "previous_state": self.previous_state.name if self.previous_state else None,
            "error_message": self.error_message,
            "data": self.data,
        }


def get_state_info(state: State) -> dict[str, str]:
    """
    Obtiene información de un estado.

    Args:
        state: El estado

    Returns:
        Diccionario con description, emoji, etc.
    """
    return {
        "name": state.name,
        "description": STATE_DESCRIPTIONS.get(state, ""),
        "emoji": STATE_EMOJIS.get(state, ""),
    }
