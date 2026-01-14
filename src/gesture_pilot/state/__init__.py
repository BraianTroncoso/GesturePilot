"""
Módulo de máquina de estados.

Este módulo implementa el flujo de control de GesturePilot:
IDLE → LISTENING → PROCESSING → PREVIEW → EXECUTING → IDLE

Uso:
----
```python
from gesture_pilot.state import StateMachine, State, EventType

# Crear máquina
machine = StateMachine()

# Suscribirse a cambios
machine.on_state_change(lambda old, new, ctx: print(f"{old} → {new}"))

# Procesar gesto
machine.process_gesture(GestureType.OPEN_PALM)
# Output: IDLE → LISTENING
```
"""

from gesture_pilot.state.states import (
    State,
    StateContext,
    STATE_DESCRIPTIONS,
    STATE_EMOJIS,
    STATE_COLORS,
    get_state_info,
)

from gesture_pilot.state.transitions import (
    EventType,
    Transition,
    TRANSITIONS,
    GESTURE_TO_EVENT,
    get_transition,
    is_valid_transition,
    get_valid_events,
    get_valid_gestures,
    gesture_to_event,
)

from gesture_pilot.state.machine import (
    StateMachine,
    StateMachineConfig,
)

__all__ = [
    # Estados
    "State",
    "StateContext",
    "STATE_DESCRIPTIONS",
    "STATE_EMOJIS",
    "STATE_COLORS",
    "get_state_info",
    # Transiciones
    "EventType",
    "Transition",
    "TRANSITIONS",
    "GESTURE_TO_EVENT",
    "get_transition",
    "is_valid_transition",
    "get_valid_events",
    "get_valid_gestures",
    "gesture_to_event",
    # Máquina
    "StateMachine",
    "StateMachineConfig",
]
