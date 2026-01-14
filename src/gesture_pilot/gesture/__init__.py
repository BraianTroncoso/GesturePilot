"""
Módulo de detección y clasificación de gestos.

Este módulo contiene todo lo necesario para:
1. Capturar video de la cámara
2. Detectar manos con MediaPipe
3. Clasificar qué gesto está haciendo el usuario

Uso típico:
-----------
```python
from gesture_pilot.gesture import Camera, HandDetector, GestureClassifier, GestureTracker

detector = HandDetector()
classifier = GestureClassifier()
tracker = GestureTracker()

with Camera() as cam:
    for frame in cam.stream():
        hands = detector.detect(frame)
        if hands:
            classification = classifier.classify(hands[0])
            state = tracker.update(classification, frame.timestamp)

            if state.held_gesture != GestureType.NONE:
                print(f"Gesto: {state.held_gesture.name}")
```
"""

# Cámara
from gesture_pilot.gesture.camera import Camera, CameraError, Frame

# Gestos
from gesture_pilot.gesture.gestures import (
    GESTURE_REGISTRY,
    GestureAction,
    GestureInfo,
    GestureType,
    get_enabled_gestures,
    get_gesture_info,
    get_mvp_gestures,
)

# Detector
from gesture_pilot.gesture.detector import (
    HandDetection,
    HandDetector,
    HandLandmark,
    Landmark,
)

# Clasificador
from gesture_pilot.gesture.classifier import (
    GestureClassification,
    GestureClassifier,
    GestureState,
    GestureTracker,
)

__all__ = [
    # Cámara
    "Camera",
    "CameraError",
    "Frame",
    # Gestos
    "GestureType",
    "GestureAction",
    "GestureInfo",
    "GESTURE_REGISTRY",
    "get_gesture_info",
    "get_enabled_gestures",
    "get_mvp_gestures",
    # Detector
    "HandDetector",
    "HandDetection",
    "HandLandmark",
    "Landmark",
    # Clasificador
    "GestureClassifier",
    "GestureClassification",
    "GestureTracker",
    "GestureState",
]
