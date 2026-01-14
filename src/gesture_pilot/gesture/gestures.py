"""
Definición de gestos soportados por GesturePilot.

Este módulo define:
1. GestureType: Enum con todos los gestos posibles
2. GestureInfo: Información detallada de cada gesto
3. GESTURE_REGISTRY: Diccionario con la configuración de cada gesto

¿Por qué usar Enum?
-------------------
Un Enum es mejor que strings sueltos porque:
- Autocompletado en el IDE
- Errores de typo se detectan al escribir, no al ejecutar
- Documentación implícita de valores válidos

Ejemplo:
    gesture = GestureType.OPEN_PALM  # ✓ El IDE te ayuda
    gesture = "open_palmm"           # ✗ Typo no detectado hasta runtime
"""

from dataclasses import dataclass
from enum import Enum, auto


class GestureType(Enum):
    """
    Tipos de gestos que el sistema puede detectar.

    Usamos Enum para tener un conjunto cerrado de gestos válidos.
    auto() genera valores numéricos automáticamente (1, 2, 3...).
    """

    # === Gestos MVP ===
    OPEN_PALM = auto()      # ✋ Mano abierta - Activar escucha
    CLOSED_FIST = auto()    # ✊ Puño cerrado - Detener/Enviar
    THUMBS_UP = auto()      # 👍 Pulgar arriba - Confirmar
    THUMBS_DOWN = auto()    # 👎 Pulgar abajo - Cancelar
    PEACE = auto()          # ✌️ Dos dedos en V - Pausar

    # === Gestos Futuros (Post-MVP) ===
    POINT_UP = auto()       # 👆 Índice arriba - Scroll up
    POINT_DOWN = auto()     # 👇 Índice abajo - Scroll down
    # CALL_ME = auto()      # 🤙 Descomentar cuando se implemente

    # === Estado especial ===
    NONE = auto()           # No se detectó ningún gesto
    UNKNOWN = auto()        # Mano detectada pero gesto no reconocido


class GestureAction(Enum):
    """
    Acciones que pueden disparar los gestos.

    Separamos GestureType de GestureAction porque:
    - Un gesto puede cambiar de acción según el contexto
    - Múltiples gestos podrían disparar la misma acción
    """

    START_LISTENING = auto()    # Activar micrófono
    STOP_AND_SEND = auto()      # Parar grabación y procesar
    CONFIRM = auto()            # Confirmar comando
    CANCEL = auto()             # Cancelar/rehacer
    PAUSE = auto()              # Pausar detección
    SCROLL_UP = auto()          # Scroll hacia arriba
    SCROLL_DOWN = auto()        # Scroll hacia abajo
    NONE = auto()               # Sin acción


@dataclass(frozen=True)
class GestureInfo:
    """
    Información completa sobre un gesto.

    frozen=True hace la clase inmutable (no puedes cambiar los valores
    después de crearla). Esto es bueno para datos de configuración.

    Attributes:
        gesture_type: El tipo de gesto (enum)
        name: Nombre legible del gesto
        emoji: Emoji representativo
        action: Acción que dispara
        description: Descripción para el usuario
        enabled: Si el gesto está habilitado
        hold_time_ms: Tiempo mínimo que debe mantenerse el gesto
    """

    gesture_type: GestureType
    name: str
    emoji: str
    action: GestureAction
    description: str
    enabled: bool = True
    hold_time_ms: int = 500  # Medio segundo por defecto

    def to_dict(self) -> dict:
        """Convierte a diccionario para respuestas JSON."""
        return {
            "type": self.gesture_type.name,
            "name": self.name,
            "emoji": self.emoji,
            "action": self.action.name.lower(),
            "description": self.description,
            "enabled": self.enabled,
        }


# =============================================================================
# Registro de Gestos
# =============================================================================
# Este diccionario contiene toda la configuración de los gestos.
# Es el "source of truth" para qué gestos existen y qué hacen.

GESTURE_REGISTRY: dict[GestureType, GestureInfo] = {
    GestureType.OPEN_PALM: GestureInfo(
        gesture_type=GestureType.OPEN_PALM,
        name="Open Palm",
        emoji="✋",
        action=GestureAction.START_LISTENING,
        description="Mano abierta con 5 dedos visibles. Activa el micrófono.",
    ),
    GestureType.CLOSED_FIST: GestureInfo(
        gesture_type=GestureType.CLOSED_FIST,
        name="Closed Fist",
        emoji="✊",
        action=GestureAction.STOP_AND_SEND,
        description="Puño cerrado. Detiene grabación y procesa el comando.",
    ),
    GestureType.THUMBS_UP: GestureInfo(
        gesture_type=GestureType.THUMBS_UP,
        name="Thumbs Up",
        emoji="👍",
        action=GestureAction.CONFIRM,
        description="Pulgar arriba. Confirma y ejecuta el comando.",
    ),
    GestureType.THUMBS_DOWN: GestureInfo(
        gesture_type=GestureType.THUMBS_DOWN,
        name="Thumbs Down",
        emoji="👎",
        action=GestureAction.CANCEL,
        description="Pulgar abajo. Cancela y permite re-grabar.",
    ),
    GestureType.PEACE: GestureInfo(
        gesture_type=GestureType.PEACE,
        name="Peace Sign",
        emoji="✌️",
        action=GestureAction.PAUSE,
        description="Dos dedos en V. Pausa/resume la detección.",
    ),
    GestureType.POINT_UP: GestureInfo(
        gesture_type=GestureType.POINT_UP,
        name="Point Up",
        emoji="👆",
        action=GestureAction.SCROLL_UP,
        description="Índice apuntando arriba. Scroll hacia arriba.",
        enabled=False,  # Deshabilitado hasta post-MVP
    ),
    GestureType.POINT_DOWN: GestureInfo(
        gesture_type=GestureType.POINT_DOWN,
        name="Point Down",
        emoji="👇",
        action=GestureAction.SCROLL_DOWN,
        description="Índice apuntando abajo. Scroll hacia abajo.",
        enabled=False,  # Deshabilitado hasta post-MVP
    ),
    GestureType.NONE: GestureInfo(
        gesture_type=GestureType.NONE,
        name="None",
        emoji="❌",
        action=GestureAction.NONE,
        description="No se detectó ningún gesto.",
        enabled=True,
    ),
    GestureType.UNKNOWN: GestureInfo(
        gesture_type=GestureType.UNKNOWN,
        name="Unknown",
        emoji="❓",
        action=GestureAction.NONE,
        description="Mano detectada pero gesto no reconocido.",
        enabled=True,
    ),
}


def get_gesture_info(gesture_type: GestureType) -> GestureInfo:
    """
    Obtiene la información de un gesto.

    Args:
        gesture_type: El tipo de gesto

    Returns:
        GestureInfo con todos los datos del gesto
    """
    return GESTURE_REGISTRY.get(gesture_type, GESTURE_REGISTRY[GestureType.UNKNOWN])


def get_enabled_gestures() -> list[GestureInfo]:
    """
    Retorna solo los gestos habilitados.

    Útil para mostrar al usuario qué gestos puede usar.
    """
    return [info for info in GESTURE_REGISTRY.values() if info.enabled]


def get_mvp_gestures() -> list[GestureInfo]:
    """
    Retorna los gestos del MVP (los 5 principales).

    Excluye NONE, UNKNOWN y gestos futuros deshabilitados.
    """
    mvp_types = {
        GestureType.OPEN_PALM,
        GestureType.CLOSED_FIST,
        GestureType.THUMBS_UP,
        GestureType.THUMBS_DOWN,
        GestureType.PEACE,
    }
    return [GESTURE_REGISTRY[gt] for gt in mvp_types]
