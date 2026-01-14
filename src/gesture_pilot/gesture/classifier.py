"""
Clasificador de gestos basado en dedos extendidos.

Este módulo toma una detección de mano (HandDetection) y determina
qué gesto está haciendo el usuario.

Método de clasificación:
-----------------------
Usamos una tabla de "patrones de dedos" para cada gesto.
Cada gesto tiene un patrón de 5 booleanos [thumb, index, middle, ring, pinky]
que indica qué dedos deben estar extendidos.

| Gesto        | Pulgar | Índice | Medio | Anular | Meñique |
|--------------|--------|--------|-------|--------|---------|
| ✋ Open Palm  |   ✓    |   ✓    |   ✓   |   ✓    |    ✓    |
| ✊ Closed Fist|   ✗    |   ✗    |   ✗   |   ✗    |    ✗    |
| 👍 Thumbs Up |   ✓    |   ✗    |   ✗   |   ✗    |    ✗    |
| 👎 Thumbs Dn |   ✓    |   ✗    |   ✗   |   ✗    |    ✗    | (+ orientación)
| ✌️ Peace     |   ✗    |   ✓    |   ✓   |   ✗    |    ✗    |

Nota: Thumbs Up y Thumbs Down tienen el mismo patrón de dedos,
      se diferencian por la orientación del pulgar (arriba/abajo).
"""

from dataclasses import dataclass
from typing import Optional

import numpy as np
from loguru import logger

from gesture_pilot.gesture.detector import HandDetection, HandLandmark
from gesture_pilot.gesture.gestures import GestureType


@dataclass
class GestureClassification:
    """
    Resultado de clasificar un gesto.

    Attributes:
        gesture_type: El tipo de gesto detectado
        confidence: Qué tan seguro está el clasificador (0.0 a 1.0)
        fingers_extended: Lista de booleanos [thumb, index, middle, ring, pinky]
        debug_info: Información adicional para debug
    """

    gesture_type: GestureType
    confidence: float
    fingers_extended: list[bool]
    debug_info: dict | None = None


# =============================================================================
# Patrones de gestos
# =============================================================================
# Cada patrón es [thumb, index, middle, ring, pinky]
# True = dedo extendido, False = dedo cerrado
# None = no importa (cualquier valor es válido)

GESTURE_PATTERNS: dict[GestureType, list[bool | None]] = {
    # ✋ Mano abierta: todos los dedos extendidos
    GestureType.OPEN_PALM: [True, True, True, True, True],

    # ✊ Puño cerrado: ningún dedo extendido
    GestureType.CLOSED_FIST: [False, False, False, False, False],

    # 👍👎 Pulgar arriba/abajo: solo pulgar extendido
    # Se diferencian por orientación, no por patrón
    GestureType.THUMBS_UP: [True, False, False, False, False],
    GestureType.THUMBS_DOWN: [True, False, False, False, False],

    # ✌️ Paz: índice y medio extendidos
    GestureType.PEACE: [False, True, True, False, False],

    # 👆 Apuntar arriba: solo índice extendido
    GestureType.POINT_UP: [False, True, False, False, False],

    # 👇 Apuntar abajo: solo índice extendido (se diferencia por orientación)
    GestureType.POINT_DOWN: [False, True, False, False, False],
}


class GestureClassifier:
    """
    Clasifica gestos basándose en la detección de manos.

    Uso:
    ----
    ```python
    classifier = GestureClassifier()
    detection = detector.detect(frame)[0]
    result = classifier.classify(detection)
    print(f"Gesto: {result.gesture_type.name}")
    ```
    """

    def __init__(self, strict_mode: bool = False):
        """
        Inicializa el clasificador.

        Args:
            strict_mode: Si True, requiere coincidencia exacta de patrón.
                        Si False, permite un dedo de diferencia.
        """
        self.strict_mode = strict_mode
        logger.info(f"GestureClassifier initialized (strict_mode={strict_mode})")

    def classify(self, detection: HandDetection) -> GestureClassification:
        """
        Clasifica el gesto de una mano detectada.

        Args:
            detection: Detección de mano de MediaPipe

        Returns:
            GestureClassification con el resultado
        """
        # Obtener qué dedos están extendidos
        fingers = detection.get_extended_fingers()

        # Buscar el mejor match
        best_gesture = GestureType.UNKNOWN
        best_confidence = 0.0
        best_match_count = -1

        for gesture_type, pattern in GESTURE_PATTERNS.items():
            match_count, total = self._match_pattern(fingers, pattern)
            confidence = match_count / total if total > 0 else 0

            # En modo estricto, necesitamos match perfecto
            if self.strict_mode and match_count < total:
                continue

            # En modo relajado, permitimos 1 dedo de diferencia
            if not self.strict_mode and match_count < total - 1:
                continue

            # ¿Es mejor que el match actual?
            if match_count > best_match_count:
                best_match_count = match_count
                best_confidence = confidence

                # Resolver ambigüedad thumbs_up vs thumbs_down
                if gesture_type in (GestureType.THUMBS_UP, GestureType.THUMBS_DOWN):
                    best_gesture = self._classify_thumb_direction(detection)
                # Resolver ambigüedad point_up vs point_down
                elif gesture_type in (GestureType.POINT_UP, GestureType.POINT_DOWN):
                    best_gesture = self._classify_point_direction(detection)
                else:
                    best_gesture = gesture_type

        # Si no hay mano o muy baja confianza
        if best_confidence < 0.5:
            best_gesture = GestureType.UNKNOWN

        return GestureClassification(
            gesture_type=best_gesture,
            confidence=best_confidence,
            fingers_extended=fingers,
            debug_info={
                "extended_count": sum(fingers),
                "pattern_match": best_match_count,
            },
        )

    def _match_pattern(
        self, fingers: list[bool], pattern: list[bool | None]
    ) -> tuple[int, int]:
        """
        Compara los dedos extendidos con un patrón.

        Args:
            fingers: Estado actual de los dedos [thumb, index, middle, ring, pinky]
            pattern: Patrón esperado (None = cualquier valor)

        Returns:
            (matches, total): Cuántos coinciden y cuántos se compararon
        """
        matches = 0
        total = 0

        for finger, expected in zip(fingers, pattern):
            if expected is None:
                continue  # No importa este dedo
            total += 1
            if finger == expected:
                matches += 1

        return matches, total

    def _classify_thumb_direction(self, detection: HandDetection) -> GestureType:
        """
        Determina si el pulgar está arriba o abajo.

        Compara la posición Y del pulgar con la muñeca.
        En coordenadas de imagen: Y pequeño = arriba, Y grande = abajo.
        """
        thumb_tip = detection.get_landmark(HandLandmark.THUMB_TIP)
        wrist = detection.get_landmark(HandLandmark.WRIST)

        # Si el pulgar está más arriba que la muñeca (Y menor)
        if thumb_tip.y < wrist.y:
            return GestureType.THUMBS_UP
        else:
            return GestureType.THUMBS_DOWN

    def _classify_point_direction(self, detection: HandDetection) -> GestureType:
        """
        Determina si el índice apunta arriba o abajo.

        Similar a _classify_thumb_direction pero para el índice.
        """
        index_tip = detection.get_landmark(HandLandmark.INDEX_TIP)
        index_mcp = detection.get_landmark(HandLandmark.INDEX_MCP)

        # Si la punta está más arriba que el nudillo
        if index_tip.y < index_mcp.y:
            return GestureType.POINT_UP
        else:
            return GestureType.POINT_DOWN


# =============================================================================
# Gestor de gestos con "hold time"
# =============================================================================


@dataclass
class GestureState:
    """
    Estado actual del gesto detectado, con tracking temporal.

    Attributes:
        current_gesture: Gesto detectado actualmente
        held_gesture: Gesto que se ha mantenido el tiempo suficiente
        hold_start_time: Cuándo empezó el hold actual
        hold_duration_ms: Cuánto tiempo lleva mantenido
    """

    current_gesture: GestureType = GestureType.NONE
    held_gesture: GestureType = GestureType.NONE
    hold_start_time: float = 0.0
    hold_duration_ms: float = 0.0
    confidence: float = 0.0


class GestureTracker:
    """
    Trackea gestos a través del tiempo y aplica "hold time".

    El "hold time" evita activaciones accidentales: el usuario debe
    mantener un gesto por X milisegundos antes de que se active.

    Uso:
    ----
    ```python
    tracker = GestureTracker(hold_time_ms=500)

    for frame in camera.stream():
        detection = detector.detect(frame)[0]
        classification = classifier.classify(detection)
        state = tracker.update(classification)

        if state.held_gesture != GestureType.NONE:
            print(f"Gesto activado: {state.held_gesture.name}")
    ```
    """

    def __init__(self, hold_time_ms: int | None = None):
        """
        Inicializa el tracker.

        Args:
            hold_time_ms: Tiempo mínimo que debe mantenerse un gesto.
                         Si None, usa settings.gesture_hold_time_ms
        """
        from gesture_pilot.config import settings

        self.hold_time_ms = hold_time_ms if hold_time_ms is not None else settings.gesture_hold_time_ms
        self._current_gesture = GestureType.NONE
        self._hold_start_time: float | None = None
        self._last_held_gesture = GestureType.NONE

        logger.info(f"GestureTracker initialized (hold_time={self.hold_time_ms}ms)")

    def update(self, classification: GestureClassification, current_time_ms: float) -> GestureState:
        """
        Actualiza el estado con una nueva clasificación.

        Args:
            classification: Resultado del clasificador
            current_time_ms: Timestamp actual en milisegundos

        Returns:
            GestureState con el estado actualizado
        """
        new_gesture = classification.gesture_type

        # Si el gesto cambió, reiniciar el contador
        if new_gesture != self._current_gesture:
            self._current_gesture = new_gesture
            self._hold_start_time = current_time_ms
            hold_duration = 0.0
        else:
            # Mismo gesto, calcular duración
            hold_duration = current_time_ms - (self._hold_start_time or current_time_ms)

        # ¿Se mantuvo el tiempo suficiente?
        held_gesture = GestureType.NONE
        if hold_duration >= self.hold_time_ms and new_gesture not in (
            GestureType.NONE,
            GestureType.UNKNOWN,
        ):
            held_gesture = new_gesture

            # Solo loggear cuando cambia el gesto held
            if held_gesture != self._last_held_gesture:
                logger.info(f"Gesture held: {held_gesture.name} (after {hold_duration:.0f}ms)")
                self._last_held_gesture = held_gesture

        return GestureState(
            current_gesture=self._current_gesture,
            held_gesture=held_gesture,
            hold_start_time=self._hold_start_time or 0,
            hold_duration_ms=hold_duration,
            confidence=classification.confidence,
        )

    def reset(self) -> None:
        """Reinicia el tracker."""
        self._current_gesture = GestureType.NONE
        self._hold_start_time = None
        self._last_held_gesture = GestureType.NONE

    def get_hold_progress(self, current_time_ms: float) -> float:
        """
        Obtiene el progreso del hold time actual (0.0 a 1.0).

        Args:
            current_time_ms: Timestamp actual en milisegundos

        Returns:
            Progreso del hold time (0.0 a 1.0, donde 1.0 = completo)
        """
        if self._hold_start_time is None or self._current_gesture == GestureType.NONE:
            return 0.0

        hold_duration = current_time_ms - self._hold_start_time
        progress = min(1.0, hold_duration / self.hold_time_ms)
        return progress
