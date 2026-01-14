#!/usr/bin/env python3
"""
Script de prueba para el sistema de detección de gestos.

Uso:
    python scripts/test_gestures.py

Este script:
1. Abre la cámara
2. Detecta manos en cada frame
3. Clasifica el gesto
4. Muestra el resultado en pantalla

Controles:
- 'q': Salir
- 'd': Toggle debug mode (mostrar landmarks)
- 'r': Reset tracker

Requiere:
- Cámara conectada y accesible
- Entorno virtual activado con dependencias instaladas
"""

import sys
import time

import cv2
from loguru import logger

# Agregar el path del proyecto para poder importar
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


def main():
    """Función principal del script de prueba."""
    logger.info("Starting gesture detection test...")
    logger.info("Controls: 'q' to quit, 'd' to toggle debug, 'r' to reset")

    # Inicializar componentes
    try:
        detector = HandDetector()
        classifier = GestureClassifier()
        tracker = GestureTracker(hold_time_ms=500)
    except Exception as e:
        logger.error(f"Failed to initialize components: {e}")
        return 1

    show_debug = True  # Mostrar landmarks
    frame_count = 0
    start_time = time.time()

    try:
        with Camera() as cam:
            logger.info("Camera opened successfully")
            logger.info("Show your hand to the camera!")

            for frame in cam.stream():
                frame_count += 1

                # Detectar manos
                hands = detector.detect(frame)

                # Preparar imagen para mostrar
                if show_debug and hands:
                    display_image = detector.draw_landmarks(frame, hands)
                else:
                    display_image = frame.image.copy()

                # Clasificar gesto si hay mano
                gesture_text = "No hand detected"
                gesture_emoji = "❌"
                hold_bar = ""

                if hands:
                    hand = hands[0]  # Tomar la primera mano
                    classification = classifier.classify(hand)
                    state = tracker.update(classification, frame.timestamp)

                    # Obtener info del gesto
                    gesture_info = get_gesture_info(state.current_gesture)
                    gesture_emoji = gesture_info.emoji
                    gesture_text = f"{gesture_info.name}"

                    # Barra de progreso del hold
                    hold_progress = min(state.hold_duration_ms / tracker.hold_time_ms, 1.0)
                    bar_width = 20
                    filled = int(hold_progress * bar_width)
                    hold_bar = f"[{'█' * filled}{'░' * (bar_width - filled)}]"

                    # Mostrar dedos extendidos
                    fingers = classification.fingers_extended
                    fingers_text = "".join(["█" if f else "░" for f in fingers])

                    # Si el gesto está "held", destacarlo
                    if state.held_gesture != GestureType.NONE:
                        gesture_text += " ✓ ACTIVE"
                        # Color verde para indicar gesto activo
                        cv2.rectangle(display_image, (0, 0), (frame.width, 40), (0, 200, 0), -1)

                    # Mostrar dedos en pantalla
                    cv2.putText(
                        display_image,
                        f"Fingers: {fingers_text}",
                        (10, 100),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        (255, 255, 255),
                        2,
                    )

                # Mostrar gesto detectado
                cv2.putText(
                    display_image,
                    f"{gesture_emoji} {gesture_text}",
                    (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (255, 255, 255),
                    2,
                )

                # Mostrar barra de hold
                if hold_bar:
                    cv2.putText(
                        display_image,
                        f"Hold: {hold_bar}",
                        (10, 70),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        (200, 200, 200),
                        1,
                    )

                # Calcular FPS
                elapsed = time.time() - start_time
                fps = frame_count / elapsed if elapsed > 0 else 0
                cv2.putText(
                    display_image,
                    f"FPS: {fps:.1f}",
                    (frame.width - 100, 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 0),
                    2,
                )

                # Mostrar modo debug
                if show_debug:
                    cv2.putText(
                        display_image,
                        "DEBUG ON",
                        (frame.width - 100, 60),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        (0, 255, 255),
                        1,
                    )

                # Mostrar imagen
                cv2.imshow("GesturePilot Test - Press Q to quit", display_image)

                # Manejar teclas
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    logger.info("User pressed 'q', exiting...")
                    break
                elif key == ord("d"):
                    show_debug = not show_debug
                    logger.info(f"Debug mode: {'ON' if show_debug else 'OFF'}")
                elif key == ord("r"):
                    tracker.reset()
                    logger.info("Tracker reset")

    except CameraError as e:
        logger.error(f"Camera error: {e}")
        return 1
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    finally:
        detector.close()
        cv2.destroyAllWindows()

    # Stats finales
    elapsed = time.time() - start_time
    logger.info(f"Test complete: {frame_count} frames in {elapsed:.1f}s ({frame_count/elapsed:.1f} FPS)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
