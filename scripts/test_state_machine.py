#!/usr/bin/env python3
"""
Script de prueba para la máquina de estados con gestos.

Uso:
    python scripts/test_state_machine.py

Este script:
1. Abre la cámara
2. Detecta gestos
3. Alimenta los gestos a la máquina de estados
4. Muestra el estado actual en pantalla

Flujo esperado:
- Estado inicial: IDLE (gris)
- ✋ Open Palm → LISTENING (naranja)
- ✊ Closed Fist → PROCESSING → PREVIEW (magenta)
- 👍 Thumbs Up → EXECUTING → IDLE
- 👎 Thumbs Down → LISTENING (re-grabar)
- ✌️ Peace → PAUSED (amarillo)

Controles:
- 'q': Salir
- 'r': Reset a IDLE
- 'd': Toggle debug
"""

import sys
import time

import cv2
from loguru import logger

# Agregar el path del proyecto
sys.path.insert(0, "src")

from gesture_pilot.gesture import (
    Camera,
    CameraError,
    GestureClassifier,
    GestureTracker,
    GestureType,
    HandDetector,
    get_gesture_info,
)
from gesture_pilot.state import (
    State,
    StateMachine,
    EventType,
    get_valid_gestures,
    STATE_COLORS,
    STATE_EMOJIS,
)


def on_state_change(old_state: State, new_state: State, context) -> None:
    """Callback cuando cambia el estado."""
    old_emoji = STATE_EMOJIS.get(old_state, "")
    new_emoji = STATE_EMOJIS.get(new_state, "")
    logger.info(f"State: {old_emoji} {old_state.name} → {new_emoji} {new_state.name}")


def main():
    """Función principal."""
    logger.info("=" * 60)
    logger.info("GesturePilot State Machine Test")
    logger.info("=" * 60)
    logger.info("Controls: 'q' quit, 'r' reset, 'd' toggle debug")
    logger.info("")
    logger.info("Gestures to try:")
    logger.info("  ✋ Open Palm  → Start listening")
    logger.info("  ✊ Closed Fist → Stop/Process")
    logger.info("  👍 Thumbs Up  → Confirm")
    logger.info("  👎 Thumbs Down → Cancel/Redo")
    logger.info("  ✌️ Peace      → Pause/Resume")
    logger.info("=" * 60)

    # Inicializar componentes
    try:
        detector = HandDetector()
        classifier = GestureClassifier()
        tracker = GestureTracker(hold_time_ms=500)
        machine = StateMachine()

        # Registrar callback de cambio de estado
        machine.on_state_change(on_state_change)

    except Exception as e:
        logger.error(f"Failed to initialize: {e}")
        return 1

    show_debug = True
    frame_count = 0
    start_time = time.time()
    last_held_gesture = GestureType.NONE

    try:
        with Camera() as cam:
            logger.info("Camera ready. Show your hand!")

            for frame in cam.stream():
                frame_count += 1
                current_time = frame.timestamp

                # Detectar manos
                hands = detector.detect(frame)

                # Preparar imagen
                if show_debug and hands:
                    display_image = detector.draw_landmarks(frame, hands)
                else:
                    display_image = frame.image.copy()

                # Variables para mostrar
                gesture_text = "No hand"
                gesture_emoji = "❌"
                fingers_text = ""

                if hands:
                    hand = hands[0]
                    classification = classifier.classify(hand)
                    state = tracker.update(classification, current_time)

                    gesture_info = get_gesture_info(state.current_gesture)
                    gesture_emoji = gesture_info.emoji
                    gesture_text = gesture_info.name

                    # Mostrar dedos
                    fingers = classification.fingers_extended
                    fingers_text = " ".join(["█" if f else "░" for f in fingers])

                    # Si el gesto está "held" y es diferente al último procesado
                    if (state.held_gesture != GestureType.NONE and
                        state.held_gesture != last_held_gesture):

                        last_held_gesture = state.held_gesture

                        # Verificar si el gesto es válido en el estado actual
                        valid = machine.valid_gestures
                        if state.held_gesture in valid:
                            # Procesar el gesto en la máquina de estados
                            machine.process_gesture(state.held_gesture)
                        else:
                            logger.debug(
                                f"Gesture {state.held_gesture.name} ignored "
                                f"in state {machine.state.name}"
                            )

                    # Mostrar barra de hold
                    hold_progress = min(state.hold_duration_ms / tracker.hold_time_ms, 1.0)
                    bar_width = 20
                    filled = int(hold_progress * bar_width)
                    hold_bar = "█" * filled + "░" * (bar_width - filled)

                    # Dibujar barra de hold
                    cv2.putText(
                        display_image,
                        f"Hold: [{hold_bar}]",
                        (10, 130),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        (200, 200, 200),
                        1,
                    )

                else:
                    # Sin mano, resetear último gesto
                    last_held_gesture = GestureType.NONE

                # === Dibujar UI ===

                # Obtener color del estado actual
                state_color = STATE_COLORS.get(machine.state, (128, 128, 128))
                state_emoji = STATE_EMOJIS.get(machine.state, "")

                # Barra de estado en la parte superior
                cv2.rectangle(display_image, (0, 0), (frame.width, 50), state_color, -1)

                # Texto del estado
                cv2.putText(
                    display_image,
                    f"{state_emoji} {machine.state.name}",
                    (10, 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1.0,
                    (255, 255, 255),
                    2,
                )

                # Gestos válidos en este estado
                valid_gestures = machine.valid_gestures
                valid_str = " ".join([get_gesture_info(g).emoji for g in valid_gestures])
                cv2.putText(
                    display_image,
                    f"Valid: {valid_str}",
                    (frame.width - 200, 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (255, 255, 255),
                    1,
                )

                # Gesto actual detectado
                cv2.putText(
                    display_image,
                    f"Gesture: {gesture_emoji} {gesture_text}",
                    (10, 80),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (255, 255, 255),
                    2,
                )

                # Dedos
                if fingers_text:
                    cv2.putText(
                        display_image,
                        f"Fingers: {fingers_text}",
                        (10, 105),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        (200, 200, 200),
                        1,
                    )

                # FPS
                elapsed = time.time() - start_time
                fps = frame_count / elapsed if elapsed > 0 else 0
                cv2.putText(
                    display_image,
                    f"FPS: {fps:.1f}",
                    (frame.width - 80, frame.height - 10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 255, 0),
                    1,
                )

                # Instrucciones en la parte inferior
                cv2.putText(
                    display_image,
                    "Q=quit  R=reset  D=debug",
                    (10, frame.height - 10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.4,
                    (150, 150, 150),
                    1,
                )

                # Mostrar imagen
                cv2.imshow("GesturePilot - State Machine", display_image)

                # Manejar teclas
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    logger.info("Exiting...")
                    break
                elif key == ord("r"):
                    machine.reset()
                    last_held_gesture = GestureType.NONE
                    logger.info("Reset to IDLE")
                elif key == ord("d"):
                    show_debug = not show_debug
                    logger.info(f"Debug: {'ON' if show_debug else 'OFF'}")

                # Simular transiciones automáticas para demo
                # En producción, PROCESSING → PREVIEW sería cuando termine el STT
                if machine.state == State.PROCESSING:
                    # Simular que el procesamiento tarda 1 segundo
                    if machine.context.time_in_state_ms > 1000:
                        machine.send_event(EventType.PROCESSING_COMPLETE)

                # EXECUTING → IDLE automáticamente
                if machine.state == State.EXECUTING:
                    if machine.context.time_in_state_ms > 500:
                        machine.send_event(EventType.EXECUTION_COMPLETE)

    except CameraError as e:
        logger.error(f"Camera error: {e}")
        return 1
    except KeyboardInterrupt:
        logger.info("Interrupted")
    finally:
        detector.close()
        cv2.destroyAllWindows()

    elapsed = time.time() - start_time
    logger.info(f"Done: {frame_count} frames in {elapsed:.1f}s ({frame_count/elapsed:.1f} FPS)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
