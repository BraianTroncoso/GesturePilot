#!/usr/bin/env python3
"""
Script de prueba para el GesturePilotController.

Uso:
    python scripts/test_controller.py

Este script:
1. Crea un Controller
2. Registra callbacks para ver los cambios
3. Inicia la detección
4. Corre por un tiempo o hasta Ctrl+C
5. Muestra estadísticas al final

Es diferente a test_state_machine.py porque:
- No muestra ventana de video (headless)
- Usa el Controller como lo usaría el MCP server
- Ideal para probar la integración completa
"""

import sys
import time
import signal

from loguru import logger

# Agregar el path del proyecto
sys.path.insert(0, "src")

from gesture_pilot import GesturePilotController, ControllerStatus
from gesture_pilot.gesture import GestureType, get_gesture_info
from gesture_pilot.state import State, STATE_EMOJIS


# Configurar logging
logger.remove()
logger.add(
    sys.stderr,
    level="INFO",
    format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
)


def on_state_change(old_state: State, new_state: State) -> None:
    """Callback cuando cambia el estado de la máquina."""
    old_emoji = STATE_EMOJIS.get(old_state, "")
    new_emoji = STATE_EMOJIS.get(new_state, "")
    logger.info(f"State: {old_emoji} {old_state.name} → {new_emoji} {new_state.name}")


def on_gesture(gesture: GestureType) -> None:
    """Callback cuando se detecta un gesto (held)."""
    info = get_gesture_info(gesture)
    logger.info(f"Gesture detected: {info.emoji} {gesture.name}")


def on_status_change(old: ControllerStatus, new: ControllerStatus) -> None:
    """Callback cuando cambia el status del controller."""
    logger.debug(f"Controller: {old.name} → {new.name}")


def main():
    """Función principal."""
    logger.info("=" * 60)
    logger.info("GesturePilot Controller Test")
    logger.info("=" * 60)
    logger.info("This test runs the controller in headless mode")
    logger.info("(no video window, just logging)")
    logger.info("")
    logger.info("Press Ctrl+C to stop")
    logger.info("=" * 60)

    # Crear controller
    controller = GesturePilotController()

    # Registrar callbacks
    controller.on_state_change(on_state_change)
    controller.on_gesture(on_gesture)
    controller.on_status_change(on_status_change)

    # Manejar Ctrl+C
    stop_requested = False

    def signal_handler(sig, frame):
        nonlocal stop_requested
        if stop_requested:
            logger.warning("Force exit...")
            sys.exit(1)
        stop_requested = True
        logger.info("Stopping... (press Ctrl+C again to force)")

    signal.signal(signal.SIGINT, signal_handler)

    # Iniciar
    logger.info("Starting controller...")
    success = controller.start()

    if not success:
        logger.error("Failed to start controller!")
        logger.error("Make sure camera is available and not in use")
        return 1

    logger.info(f"Controller started! Status: {controller.status.name}")
    logger.info(f"Initial state: {STATE_EMOJIS.get(controller.state, '')} {controller.state.name}")
    logger.info("")
    logger.info("Show your hand to the camera!")
    logger.info("Valid gestures: " + " ".join([
        get_gesture_info(g).emoji for g in controller.valid_gestures
    ]))

    # Loop principal - solo espera y muestra stats
    try:
        last_fps = 0
        while not stop_requested and controller.is_running:
            time.sleep(1.0)

            # Mostrar stats periódicamente
            stats = controller.stats
            if stats.fps != last_fps:
                last_fps = stats.fps
                logger.debug(
                    f"Stats: {stats.fps:.1f} FPS | "
                    f"{stats.frames_processed} frames | "
                    f"{stats.gestures_detected} gestures"
                )

            # Mostrar gestos válidos cuando cambia el estado
            valid = " ".join([
                get_gesture_info(g).emoji for g in controller.valid_gestures
            ])
            logger.debug(f"Valid now: {valid}")

    except Exception as e:
        logger.error(f"Error in main loop: {e}")

    finally:
        # Detener controller
        logger.info("Stopping controller...")
        controller.stop()

        # Mostrar estadísticas finales
        stats = controller.stats
        logger.info("")
        logger.info("=" * 60)
        logger.info("Final Statistics")
        logger.info("=" * 60)
        logger.info(f"Frames processed: {stats.frames_processed}")
        logger.info(f"Hands detected: {stats.hands_detected}")
        logger.info(f"Gestures detected: {stats.gestures_detected}")
        logger.info(f"Average FPS: {stats.fps:.1f}")
        if stats.last_gesture != GestureType.NONE:
            logger.info(f"Last gesture: {stats.last_gesture.name}")
        logger.info("=" * 60)

    return 0


if __name__ == "__main__":
    sys.exit(main())
