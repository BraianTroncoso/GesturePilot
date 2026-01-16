"""
Servidor MCP de GesturePilot - Jarvis Voice Control.

Control de Claude Code mediante voz:
- "Hey Jarvis" para activar
- Ctrl+Shift+G como alternativa
- Detección de presencia (solo activo cuando estás)
"""

import asyncio
import atexit
import json
import os
import signal
import sys
from datetime import datetime
from typing import Any

from loguru import logger
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from gesture_pilot import __version__
from gesture_pilot.config import settings

# Logging a archivo (no stdout que usa MCP)
logger.remove()
logger.add(
    "gesture_pilot.log",
    level=settings.log_level,
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}",
    rotation="10 MB",
)

# Servidor MCP
mcp_server = Server("gesture-pilot")

# JarvisAssistant global
jarvis = None
_cleanup_done = False


def cleanup():
    """Limpia recursos al cerrar."""
    global jarvis, _cleanup_done

    if _cleanup_done:
        return
    _cleanup_done = True

    logger.info("Cleanup: stopping Jarvis...")

    if jarvis is not None:
        try:
            if jarvis.is_running:
                jarvis.stop()
            logger.info("Cleanup: Jarvis stopped")
        except Exception as e:
            logger.error(f"Cleanup error: {e}")

    logger.info("Cleanup complete")


def signal_handler(signum, frame):
    """Maneja señales de terminación."""
    sig_name = signal.Signals(signum).name if hasattr(signal, 'Signals') else signum
    logger.info(f"Received signal {sig_name}, shutting down...")
    cleanup()
    sys.exit(0)


# Registrar handlers de señales
signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

# En Windows, también SIGBREAK
if hasattr(signal, 'SIGBREAK'):
    signal.signal(signal.SIGBREAK, signal_handler)

# Registrar cleanup con atexit como backup
atexit.register(cleanup)


def get_jarvis():
    """Obtiene o crea el JarvisAssistant."""
    global jarvis
    if jarvis is None:
        from gesture_pilot.jarvis import JarvisAssistant
        jarvis = JarvisAssistant(
            enable_wake_word=True,    # "Hey Jarvis"
            enable_hotkey=True,       # Ctrl+Shift+G
            enable_presence=True,     # Solo activo si estás presente
            show_preview=False,       # Sin ventana de preview
        )
        logger.info("JarvisAssistant created")
    return jarvis


# =============================================================================
# Tools MCP
# =============================================================================

@mcp_server.list_tools()
async def list_tools() -> list[Tool]:
    """Lista las tools disponibles."""
    return [
        Tool(
            name="gesture_health_check",
            description="Check if GesturePilot is running and get system status.",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="start_gesture_detection",
            description=(
                "Start Jarvis voice control. This enables 'Hey Jarvis' wake word "
                "and Ctrl+Shift+G hotkey for voice commands. Also enables presence "
                "detection - Jarvis only listens when you're in front of the camera."
            ),
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="stop_gesture_detection",
            description="Stop Jarvis voice control and release camera.",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="reset_gesture_state",
            description="Reset Jarvis to idle state. Use if something goes wrong.",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="get_gesture_state",
            description="Get current Jarvis state (IDLE, LISTENING, PROCESSING, etc.)",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="get_valid_gestures",
            description="Get list of valid activation methods (wake word, hotkey).",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="get_available_gestures",
            description="List all available activation methods and their descriptions.",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="get_state_flow",
            description="Get the state machine flow diagram.",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="submit_voice_prompt",
            description=(
                "Get the pending voice prompt. Call this after user speaks to Jarvis. "
                "Returns the transcribed text. IMPORTANT: Execute the returned prompt "
                "as if the user typed it directly."
            ),
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="jarvis_speak",
            description=(
                "Make Jarvis speak a message using text-to-speech. "
                "Keep messages concise (1-2 sentences)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "message": {"type": "string", "description": "Message to speak"},
                },
                "required": ["message"],
            },
        ),
    ]


@mcp_server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Ejecuta una tool."""
    logger.info(f"Tool called: {name}")

    try:
        handlers = {
            "gesture_health_check": handle_health_check,
            "start_gesture_detection": handle_start,
            "stop_gesture_detection": handle_stop,
            "reset_gesture_state": handle_reset,
            "get_gesture_state": handle_get_state,
            "get_valid_gestures": handle_get_valid,
            "get_available_gestures": handle_get_available,
            "get_state_flow": handle_get_flow,
            "submit_voice_prompt": handle_submit_prompt,
            "jarvis_speak": lambda: handle_speak(arguments.get("message", "")),
        }

        handler = handlers.get(name)
        if handler is None:
            result = {"error": f"Unknown tool: {name}"}
        else:
            result = await handler()

        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    except Exception as e:
        logger.exception(f"Error in {name}: {e}")
        return [TextContent(type="text", text=json.dumps({"error": str(e)}))]


# =============================================================================
# Handlers
# =============================================================================

async def handle_health_check() -> dict:
    """Health check."""
    j = get_jarvis()
    return {
        "status": "healthy",
        "version": __version__,
        "timestamp": datetime.now().isoformat(),
        "jarvis_running": j.is_running,
        "jarvis_state": j.state.name,
        "user_present": j.is_user_present,
    }


async def handle_start() -> dict:
    """Inicia Jarvis."""
    j = get_jarvis()

    if j.is_running:
        return {
            "success": True,
            "message": "Jarvis already running",
            "state": j.state.name,
        }

    success = j.start()

    if success:
        return {
            "success": True,
            "message": "Jarvis activated",
            "state": j.state.name,
            "activation_methods": [
                "Say 'Hey Jarvis' to activate voice recording",
                "Press Ctrl+Shift+G to activate voice recording",
            ],
            "hint": "Jarvis will only listen when you're in front of the camera",
        }
    else:
        return {
            "success": False,
            "message": "Failed to start Jarvis",
            "hint": "Check if camera is available",
        }


async def handle_stop() -> dict:
    """Detiene Jarvis."""
    j = get_jarvis()

    if not j.is_running:
        return {"success": True, "message": "Jarvis was not running"}

    j.stop()
    return {
        "success": True,
        "message": "Jarvis deactivated",
        "stats": {
            "prompts_sent": j.stats.prompts_sent,
        },
    }


async def handle_reset() -> dict:
    """Reset a IDLE."""
    j = get_jarvis()
    from gesture_pilot.jarvis import JarvisState

    old_state = j.state.name
    j._set_state(JarvisState.IDLE)

    return {
        "success": True,
        "message": f"Reset from {old_state} to IDLE",
    }


async def handle_get_state() -> dict:
    """Obtiene el estado actual."""
    j = get_jarvis()

    return {
        "running": j.is_running,
        "state": j.state.name,
        "user_present": j.is_user_present,
        "has_pending_prompt": j.pending_prompt is not None,
        "conversation_mode": j.in_conversation_mode,
        "stats": {
            "prompts_sent": j.stats.prompts_sent,
            "last_prompt": j.stats.last_prompt,
            "fps": round(j.stats.fps, 1),
        },
        "timestamp": datetime.now().isoformat(),
    }


async def handle_get_valid() -> dict:
    """Métodos de activación válidos."""
    return {
        "activation_methods": [
            {"method": "wake_word", "trigger": "Hey Jarvis", "description": "Say 'Hey Jarvis' to activate"},
            {"method": "hotkey", "trigger": "Ctrl+Shift+G", "description": "Press hotkey to activate"},
        ],
        "hint": "Both methods start voice recording. Speak your command, then wait 3 seconds of silence.",
    }


async def handle_get_available() -> list:
    """Lista todos los métodos de activación."""
    return [
        {"name": "hey_jarvis", "emoji": "🎤", "description": "Say 'Hey Jarvis' to start recording"},
        {"name": "hotkey", "emoji": "⌨️", "description": "Press Ctrl+Shift+G to start recording"},
        {"name": "presence", "emoji": "👤", "description": "Camera detects if you're present"},
    ]


async def handle_get_flow() -> dict:
    """Diagrama de flujo."""
    return {
        "description": "Jarvis Voice Control Flow",
        "states": [
            {"name": "INACTIVE", "emoji": "💤", "description": "No user present"},
            {"name": "IDLE", "emoji": "✅", "description": "Ready, waiting for activation"},
            {"name": "LISTENING", "emoji": "🎤", "description": "Recording voice"},
            {"name": "PROCESSING", "emoji": "⏳", "description": "Transcribing"},
        ],
        "flow": """
👤 User detected by camera
         │
         ▼
    ✅ IDLE (ready)
         │
    ┌────┴────┐
    ▼         ▼
"Hey Jarvis"  Ctrl+Shift+G
    │         │
    └────┬────┘
         ▼
    🎤 LISTENING (recording)
         │
    🔇 3s silence
         ▼
    ⏳ PROCESSING (transcribing)
         │
         ▼
    📝 Prompt ready (call submit_voice_prompt)
         │
         ▼
    ✅ IDLE (ready for next command)
""",
    }


async def handle_submit_prompt() -> dict:
    """Obtiene el prompt pendiente."""
    j = get_jarvis()

    if not j.pending_prompt:
        return {
            "success": False,
            "has_prompt": False,
            "message": "No pending prompt. Activate with 'Hey Jarvis' or Ctrl+Shift+G first.",
            "state": j.state.name,
            "conversation_mode": j.in_conversation_mode,
        }

    prompt = j.get_and_clear_pending_prompt()

    # En modo conversación, programar la siguiente escucha
    # Se activa después de un pequeño delay para permitir que Claude procese
    if j.in_conversation_mode:
        j.continue_listening()

    return {
        "success": True,
        "has_prompt": True,
        "prompt": prompt,
        "conversation_mode": j.in_conversation_mode,
        "instruction": "Execute this prompt as if the user typed it directly",
    }


async def handle_speak(message: str) -> dict:
    """Hace que Jarvis hable."""
    if not message or not message.strip():
        return {"success": False, "error": "No message provided"}

    try:
        from gesture_pilot.integration.tts import get_jarvis as get_tts
        import threading

        tts = get_tts()
        thread = threading.Thread(target=lambda: tts.speak(message, block=True), daemon=True)
        thread.start()

        return {"success": True, "message": message, "status": "speaking"}

    except Exception as e:
        logger.error(f"TTS error: {e}")
        return {"success": False, "error": str(e)}


# =============================================================================
# Main
# =============================================================================

def main() -> int:
    """Entry point."""
    logger.info(f"Starting GesturePilot v{__version__} (PID: {os.getpid()})")

    try:
        asyncio.run(run_server())
        return 0
    except KeyboardInterrupt:
        logger.info("Stopped by user")
        return 0
    except Exception as e:
        logger.exception(f"Server crashed: {e}")
        return 1
    finally:
        cleanup()


async def run_server() -> None:
    """Corre el servidor MCP."""
    logger.info("MCP server starting...")

    async with stdio_server() as (read_stream, write_stream):
        await mcp_server.run(
            read_stream,
            write_stream,
            mcp_server.create_initialization_options(),
        )

    logger.info("MCP server stopped")
