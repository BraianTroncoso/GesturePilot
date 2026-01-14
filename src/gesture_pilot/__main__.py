"""
Entry point para ejecutar GesturePilot como módulo.

¿Cuándo se ejecuta este archivo?
- Cuando corres: python -m gesture_pilot
- El "-m" significa "ejecutar como módulo" y Python busca __main__.py

¿Por qué separar __main__.py de server.py?
- __main__.py solo maneja el "arranque" (parsing de argumentos, etc.)
- server.py contiene la lógica real del servidor
- Esta separación hace el código más testeable y organizado
"""

import sys

# Importamos la función main del servidor
from gesture_pilot.server import main

if __name__ == "__main__":
    # __name__ == "__main__" es True cuando este archivo se ejecuta directamente
    # (no cuando se importa desde otro módulo)
    #
    # sys.exit() pasa el código de retorno al sistema operativo:
    # - 0 = éxito
    # - 1+ = error
    sys.exit(main())
