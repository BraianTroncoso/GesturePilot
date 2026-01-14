"""
Servidor MCP principal de GesturePilot.

MCP (Model Context Protocol) es el protocolo que permite a Claude Code
comunicarse con servidores externos. Este archivo define:

1. El servidor MCP
2. Las "tools" que Claude puede llamar
3. El ciclo de vida del servidor (inicio, ejecución, cierre)

¿Cómo funciona MCP?
- Claude Code inicia tu servidor como un subproceso
- Se comunican via stdin/stdout usando JSON-RPC
- Claude puede "llamar" las tools que defines aquí
- Tu servidor responde con datos

Ejemplo de flujo:
    Claude: "Quiero saber el estado de los gestos"
    Claude llama: get_gesture_state()
    Tu servidor: Devuelve {"state": "LISTENING", "hand_detected": true}
    Claude: Usa esa info para responder al usuario
"""

import asyncio
import json
from datetime import datetime
from typing import Any

from loguru import logger
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from gesture_pilot import __version__, GesturePilotController, ControllerStatus
from gesture_pilot.config import settings
from gesture_pilot.gesture import get_enabled_gestures, GestureType, get_gesture_info
from gesture_pilot.state import State, STATE_EMOJIS

# =============================================================================
# Configuración de Logging
# =============================================================================
# Loguru es más amigable que el logging estándar de Python.
# Configuramos el nivel basado en settings.
logger.remove()  # Quitar handler por defecto
logger.add(
    # stderr para que no interfiera con la comunicación MCP (que usa stdout)
    "gesture_pilot.log",
    level=settings.log_level,
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}",
    rotation="10 MB",  # Rotar cuando llegue a 10MB
)

# =============================================================================
# Crear el servidor MCP y el Controller
# =============================================================================
# Esta es la instancia principal del servidor.
# El nombre "gesture-pilot" es como Claude Code lo identificará.
mcp_server = Server("gesture-pilot")

# Controller global - se inicia/detiene via tools
# Usamos una variable global porque el servidor MCP es stateless entre llamadas
controller: GesturePilotController | None = None


def get_controller() -> GesturePilotController:
    """
    Obtiene o crea el controller.

    Patrón Singleton lazy: el controller se crea la primera vez que se necesita.
    """
    global controller
    if controller is None:
        controller = GesturePilotController()
        logger.info("Controller instance created")
    return controller


# =============================================================================
# Definición de Tools
# =============================================================================
# Las tools son funciones que Claude puede llamar.
# Cada tool tiene:
# - Nombre único
# - Descripción (Claude la lee para saber cuándo usarla)
# - Parámetros (qué datos necesita)
# - Handler (la función que se ejecuta)


@mcp_server.list_tools()
async def list_tools() -> list[Tool]:
    """
    Lista todas las tools disponibles.

    MCP llama esta función para saber qué tools ofrece tu servidor.
    Claude usa las descripciones para decidir cuándo llamar cada tool.

    Returns:
        Lista de Tool con nombre, descripción y esquema de parámetros
    """
    return [
        # === Control del Sistema ===
        Tool(
            name="gesture_health_check",
            description=(
                "Check if GesturePilot is running and get system status. "
                "Use this to verify the gesture detection system is operational."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="start_gesture_detection",
            description=(
                "Start the gesture detection system. "
                "This opens the camera and begins detecting hand gestures. "
                "Must be called before gesture detection will work. "
                "Returns status indicating if detection started successfully."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="stop_gesture_detection",
            description=(
                "Stop the gesture detection system. "
                "This closes the camera and stops all detection. "
                "Use this when done with gesture control."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="reset_gesture_state",
            description=(
                "Reset the gesture state machine to IDLE. "
                "Use this if the system gets into an unexpected state "
                "or to cancel the current operation."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),

        # === Estado del Sistema ===
        Tool(
            name="get_gesture_state",
            description=(
                "Get the current state of the gesture detection system. "
                "Returns the current state (IDLE, LISTENING, PROCESSING, etc.), "
                "whether detection is running, valid gestures for current state, "
                "and statistics like FPS and gesture counts."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="get_valid_gestures",
            description=(
                "Get the list of gestures that are valid in the current state. "
                "Only these gestures will trigger state transitions. "
                "Useful to know what gestures the user should make next."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),

        # === Información ===
        Tool(
            name="get_available_gestures",
            description=(
                "List all available gestures and their actions. "
                "Returns gesture names, emoji, descriptions, and what action each triggers. "
                "This is a reference of all supported gestures."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="get_state_flow",
            description=(
                "Get the state machine flow diagram showing all states and transitions. "
                "Useful for understanding how gestures control the system."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="submit_voice_prompt",
            description=(
                "Get the pending voice prompt that was confirmed with thumbs up gesture. "
                "Use this after the user confirms a voice command with 👍. "
                "Returns the transcribed text ready to be used as a prompt. "
                "The prompt is cleared after retrieval. "
                "IMPORTANT: After calling this, you should execute the returned prompt as if the user typed it."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="jarvis_speak",
            description=(
                "Make Jarvis speak a message aloud using text-to-speech. "
                "Use this to give voice responses to the user. "
                "The voice is a Spanish male voice similar to Jarvis from Iron Man. "
                "Keep messages concise (1-2 sentences) for best experience."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "message": {
                        "type": "string",
                        "description": "The message for Jarvis to speak aloud",
                    },
                },
                "required": ["message"],
            },
        ),
    ]


@mcp_server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """
    Ejecuta una tool cuando Claude la llama.

    Este es el "dispatcher" que recibe las llamadas de Claude
    y las dirige a la función correcta.

    Args:
        name: Nombre de la tool a ejecutar
        arguments: Diccionario con los argumentos que Claude pasó

    Returns:
        Lista de TextContent con la respuesta
    """
    logger.info(f"Tool called: {name} with args: {arguments}")

    try:
        # Mapeo de nombre a handler
        handlers = {
            "gesture_health_check": handle_health_check,
            "start_gesture_detection": handle_start_detection,
            "stop_gesture_detection": handle_stop_detection,
            "reset_gesture_state": handle_reset_state,
            "get_gesture_state": handle_get_gesture_state,
            "get_valid_gestures": handle_get_valid_gestures,
            "get_available_gestures": handle_get_available_gestures,
            "get_state_flow": handle_get_state_flow,
            "submit_voice_prompt": handle_submit_voice_prompt,
            "jarvis_speak": lambda: handle_jarvis_speak(arguments.get("message", "")),
        }

        handler = handlers.get(name)
        if handler is None:
            result = {"error": f"Unknown tool: {name}"}
            logger.warning(f"Unknown tool: {name}")
        else:
            result = await handler()

        # Convertir a JSON formateado para mejor legibilidad
        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    except Exception as e:
        error_msg = f"Error executing {name}: {e}"
        logger.exception(error_msg)
        return [TextContent(type="text", text=json.dumps({"error": error_msg}))]


# =============================================================================
# Handlers de Tools - Control
# =============================================================================


async def handle_health_check() -> dict[str, Any]:
    """
    Health check del sistema.

    Verifica que el servidor está corriendo y retorna info básica.
    """
    ctrl = get_controller()

    return {
        "status": "healthy",
        "version": __version__,
        "timestamp": datetime.now().isoformat(),
        "controller_status": ctrl.status.name,
        "detection_running": ctrl.is_running,
        "current_state": ctrl.state.name,
        "config": {
            "camera_index": settings.camera_index,
            "hold_time_ms": settings.gesture_hold_time_ms,
            "log_level": settings.log_level,
        },
    }


async def handle_start_detection() -> dict[str, Any]:
    """
    Inicia la detección de gestos.

    Abre la cámara y comienza a detectar manos/gestos en background.
    """
    ctrl = get_controller()

    if ctrl.is_running:
        return {
            "success": True,
            "message": "Detection already running",
            "status": ctrl.status.name,
        }

    success = ctrl.start()

    if success:
        return {
            "success": True,
            "message": "Gesture detection started",
            "status": ctrl.status.name,
            "hint": "Show ✋ (open palm) to start listening",
        }
    else:
        return {
            "success": False,
            "message": "Failed to start detection",
            "status": ctrl.status.name,
            "hint": "Check if camera is available and not in use",
        }


async def handle_stop_detection() -> dict[str, Any]:
    """
    Detiene la detección de gestos.

    Cierra la cámara y libera recursos.
    """
    ctrl = get_controller()

    if not ctrl.is_running:
        return {
            "success": True,
            "message": "Detection was not running",
            "status": ctrl.status.name,
        }

    ctrl.stop()

    return {
        "success": True,
        "message": "Gesture detection stopped",
        "status": ctrl.status.name,
        "stats": {
            "frames_processed": ctrl.stats.frames_processed,
            "gestures_detected": ctrl.stats.gestures_detected,
        },
    }


async def handle_reset_state() -> dict[str, Any]:
    """
    Resetea la máquina de estados a IDLE.
    """
    ctrl = get_controller()

    old_state = ctrl.state.name
    ctrl.reset()

    return {
        "success": True,
        "message": f"State reset from {old_state} to IDLE",
        "current_state": ctrl.state.name,
    }


# =============================================================================
# Handlers de Tools - Estado
# =============================================================================


async def handle_get_gesture_state() -> dict[str, Any]:
    """
    Obtiene el estado completo del sistema.
    """
    ctrl = get_controller()

    # Info del estado actual
    state = ctrl.state
    emoji = STATE_EMOJIS.get(state, "")

    # Gestos válidos con info
    valid = []
    for g in ctrl.valid_gestures:
        info = get_gesture_info(g)
        valid.append({
            "gesture": g.name,
            "emoji": info.emoji,
            "action": info.description,
        })

    result = {
        "detection_running": ctrl.is_running,
        "controller_status": ctrl.status.name,
        "state": {
            "name": state.name,
            "emoji": emoji,
        },
        "valid_gestures": valid,
        "stats": {
            "fps": round(ctrl.stats.fps, 1),
            "frames_processed": ctrl.stats.frames_processed,
            "gestures_detected": ctrl.stats.gestures_detected,
            "last_gesture": ctrl.stats.last_gesture.name,
        },
        "timestamp": datetime.now().isoformat(),
    }

    # Si hay máquina de estados activa, agregar más info
    if ctrl.state_machine:
        result["state_context"] = {
            "time_in_state_ms": ctrl.state_machine.context.time_in_state_ms,
            "previous_state": ctrl.state_machine.context.previous_state.name if ctrl.state_machine.context.previous_state else None,
        }

    return result


async def handle_get_valid_gestures() -> dict[str, Any]:
    """
    Obtiene los gestos válidos en el estado actual.
    """
    ctrl = get_controller()

    gestures = []
    for g in ctrl.valid_gestures:
        info = get_gesture_info(g)
        gestures.append({
            "gesture": g.name,
            "emoji": info.emoji,
            "description": info.description,
        })

    return {
        "current_state": ctrl.state.name,
        "valid_gestures": gestures,
        "hint": "Only these gestures will cause state transitions right now",
    }


# =============================================================================
# Handlers de Tools - Información
# =============================================================================


async def handle_get_available_gestures() -> list[dict[str, str]]:
    """
    Lista todos los gestos disponibles.
    """
    gestures = get_enabled_gestures()
    return [
        gesture.to_dict()
        for gesture in gestures
        if gesture.gesture_type not in (GestureType.NONE, GestureType.UNKNOWN)
    ]


async def handle_get_state_flow() -> dict[str, Any]:
    """
    Retorna el diagrama de flujo de estados.
    """
    return {
        "description": "GesturePilot State Flow",
        "states": [
            {"name": "IDLE", "emoji": "💤", "description": "Waiting for activation"},
            {"name": "LISTENING", "emoji": "🎤", "description": "Recording/listening for commands"},
            {"name": "PAUSED", "emoji": "⏸️", "description": "Temporarily paused"},
            {"name": "PROCESSING", "emoji": "⏳", "description": "Processing voice/command"},
            {"name": "PREVIEW", "emoji": "📝", "description": "Showing preview for confirmation"},
            {"name": "EXECUTING", "emoji": "🚀", "description": "Executing command"},
            {"name": "ERROR", "emoji": "❌", "description": "Error state"},
        ],
        "transitions": [
            {"from": "IDLE", "gesture": "✋ Open Palm", "to": "LISTENING"},
            {"from": "LISTENING", "gesture": "✊ Closed Fist", "to": "PROCESSING"},
            {"from": "LISTENING", "gesture": "✌️ Peace", "to": "PAUSED"},
            {"from": "PAUSED", "gesture": "✌️ Peace", "to": "LISTENING"},
            {"from": "PROCESSING", "gesture": "(auto)", "to": "PREVIEW"},
            {"from": "PREVIEW", "gesture": "👍 Thumbs Up", "to": "EXECUTING"},
            {"from": "PREVIEW", "gesture": "👎 Thumbs Down", "to": "LISTENING"},
            {"from": "EXECUTING", "gesture": "(auto)", "to": "IDLE"},
        ],
        "flow_diagram": """
IDLE (💤)
  │ ✋ Open Palm
  ▼
LISTENING (🎤) ←──────────┐
  │ ✊ Fist      ✌️ Peace  │
  ▼               ▼        │
PROCESSING (⏳)  PAUSED (⏸️) │
  │ (auto)       ✌️ Peace──┘
  ▼
PREVIEW (📝)
  │ 👍 Up    👎 Down
  ▼           │
EXECUTING (🚀) │
  │ (auto)    │
  ▼           │
IDLE ←────────┘
""",
    }


async def handle_submit_voice_prompt() -> dict[str, Any]:
    """
    Obtiene el prompt de voz pendiente confirmado con 👍.

    Este es el mecanismo principal para que GesturePilot envíe
    comandos de voz a Claude Code.
    """
    ctrl = get_controller()

    if not ctrl.has_pending_prompt:
        return {
            "success": False,
            "has_prompt": False,
            "message": "No pending voice prompt. Complete the gesture flow first: ✋→🎤→✊→👍",
            "current_state": ctrl.state.name,
            "hint": "Show ✋ to start recording, ✊ to stop, 👍 to confirm",
        }

    # Obtener y limpiar el prompt
    prompt = ctrl.get_and_clear_pending_prompt()

    return {
        "success": True,
        "has_prompt": True,
        "prompt": prompt,
        "message": "Voice prompt retrieved successfully",
        "instruction": "Execute this prompt as if the user typed it directly",
    }


async def handle_jarvis_speak(message: str) -> dict[str, Any]:
    """
    Hace que Jarvis hable un mensaje en voz alta.
    """
    if not message or not message.strip():
        return {
            "success": False,
            "error": "No message provided",
        }

    try:
        from gesture_pilot.integration.tts import get_jarvis

        jarvis = get_jarvis()
        # Hablar en un thread separado para no bloquear
        import threading

        def _speak():
            jarvis.speak(message, block=True)

        thread = threading.Thread(target=_speak, daemon=True)
        thread.start()

        return {
            "success": True,
            "message": message,
            "status": "speaking",
        }
    except Exception as e:
        logger.error(f"Jarvis speak error: {e}")
        return {
            "success": False,
            "error": str(e),
        }


# =============================================================================
# Función principal
# =============================================================================


def _start_parent_watchdog() -> None:
    """
    Inicia un thread que monitorea si el proceso padre sigue vivo.
    Si el padre muere (Claude Code cerrado), termina este proceso.
    """
    import os
    import threading
    import time
    import sys

    parent_pid = os.getppid()
    logger.info(f"👁️ Watchdog started - monitoring parent PID: {parent_pid}")

    def watchdog():
        while True:
            time.sleep(2)  # Verificar cada 2 segundos
            try:
                # En Windows, verificar si el proceso padre existe
                os.kill(parent_pid, 0)
            except OSError:
                # Proceso padre terminó
                logger.info("🛑 Parent process terminated - shutting down GesturePilot")
                if controller and controller.is_running:
                    controller.stop()
                os._exit(0)

    thread = threading.Thread(target=watchdog, daemon=True)
    thread.start()


def main() -> int:
    """
    Punto de entrada principal del servidor.

    Esta función:
    1. Configura el servidor MCP
    2. Lo conecta a stdin/stdout (así Claude Code se comunica con él)
    3. Corre el loop de eventos hasta que se cierre

    Returns:
        Código de salida (0 = éxito, 1+ = error)
    """
    # Watchdog desactivado temporalmente para debug
    # _start_parent_watchdog()

    logger.info(f"Starting GesturePilot v{__version__}")
    logger.info(f"Camera index: {settings.camera_index}")

    try:
        # asyncio.run() ejecuta una función async hasta que termine
        asyncio.run(run_server())
        return 0
    except KeyboardInterrupt:
        logger.info("Server stopped by user (Ctrl+C)")
        return 0
    except Exception as e:
        logger.exception(f"Server crashed: {e}")
        return 1
    finally:
        # Asegurar que el controller se detenga
        if controller and controller.is_running:
            controller.stop()


async def run_server() -> None:
    """
    Corre el servidor MCP usando comunicación stdio.

    stdio_server() configura la comunicación via stdin/stdout,
    que es como Claude Code habla con los servidores MCP.

    El servidor corre indefinidamente hasta que:
    - Claude Code lo cierra
    - El usuario hace Ctrl+C
    - Ocurre un error
    """
    logger.info("MCP server starting on stdio...")

    # stdio_server es un context manager async que maneja la conexión
    async with stdio_server() as (read_stream, write_stream):
        # Inicialización del servidor con los streams de comunicación
        await mcp_server.run(
            read_stream,
            write_stream,
            # Opciones de inicialización (capabilities del servidor)
            mcp_server.create_initialization_options(),
        )

    logger.info("MCP server stopped")
