"""
GesturePilot - Control Claude Code with hand gestures.

Este archivo __init__.py hace dos cosas importantes:
1. Convierte la carpeta gesture_pilot/ en un "paquete" importable
2. Define qué se exporta cuando alguien hace "import gesture_pilot"

¿Por qué definir __version__ aquí?
- Es la convención de Python para exponer la versión del paquete
- Permite hacer: import gesture_pilot; print(gesture_pilot.__version__)
- Herramientas como pip pueden leerla
"""

# La versión del paquete - mantenla sincronizada con pyproject.toml
__version__ = "0.1.0"

# Importar el Controller para fácil acceso
from gesture_pilot.controller import (
    GesturePilotController,
    ControllerStatus,
    ControllerStats,
)

# __all__ define qué se exporta cuando alguien hace "from gesture_pilot import *"
# Es buena práctica definirlo explícitamente
__all__ = [
    "__version__",
    "GesturePilotController",
    "ControllerStatus",
    "ControllerStats",
]
