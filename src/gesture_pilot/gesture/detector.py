"""
Detector de manos usando MediaPipe.

MediaPipe es una librería de Google para detección de cuerpo/manos/cara.
Para manos, detecta 21 "landmarks" (puntos de referencia):

    Índices de landmarks:
    ---------------------
          8   12  16  20    ← Puntas de dedos (tips)
          |   |   |   |
          7   11  15  19    ← DIP (articulación distal)
          |   |   |   |
          6   10  14  18    ← PIP (articulación proximal)
          |   |   |   |
          5---9---13--17    ← MCP (nudillos)
               \\  |  //
                \\ | //
                 \\|//
           4      0        ← Muñeca (WRIST=0)
          /
         3                  ← Pulgar (THUMB)
        /
       2
      /
     1

Cada landmark tiene:
- x, y: Coordenadas normalizadas (0.0 a 1.0)
- z: Profundidad relativa (negativo = más cerca de la cámara)

NOTA: Este módulo soporta dos versiones de MediaPipe:
- Legacy (< 0.10.14): usa mp.solutions.hands
- Nueva (>= 0.10.14): usa mp.tasks.vision
"""

import os
import urllib.request
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path

import cv2
import numpy as np
from loguru import logger

from gesture_pilot.config import settings
from gesture_pilot.gesture.camera import Frame

# =============================================================================
# Detectar qué versión de MediaPipe tenemos
# =============================================================================
import mediapipe as mp

# Verificar si tenemos la API legacy (mp.solutions) o la nueva (mp.tasks)
HAS_LEGACY_API = hasattr(mp, "solutions") and hasattr(mp.solutions, "hands")
HAS_TASKS_API = hasattr(mp, "tasks")

logger.info(f"MediaPipe version: {mp.__version__}")
logger.info(f"Legacy API (mp.solutions): {HAS_LEGACY_API}")
logger.info(f"Tasks API (mp.tasks): {HAS_TASKS_API}")


class HandLandmark(IntEnum):
    """
    Índices de los 21 landmarks de la mano según MediaPipe.

    Usamos IntEnum para poder usar estos valores como índices de array.
    IntEnum hereda de int, así que puedes hacer: landmarks[HandLandmark.WRIST]
    """

    # Muñeca
    WRIST = 0

    # Pulgar (THUMB)
    THUMB_CMC = 1   # Carpometacarpal joint
    THUMB_MCP = 2   # Metacarpophalangeal joint
    THUMB_IP = 3    # Interphalangeal joint
    THUMB_TIP = 4   # Punta del pulgar

    # Índice (INDEX)
    INDEX_MCP = 5   # Nudillo
    INDEX_PIP = 6   # Primera articulación
    INDEX_DIP = 7   # Segunda articulación
    INDEX_TIP = 8   # Punta del índice

    # Medio (MIDDLE)
    MIDDLE_MCP = 9
    MIDDLE_PIP = 10
    MIDDLE_DIP = 11
    MIDDLE_TIP = 12

    # Anular (RING)
    RING_MCP = 13
    RING_PIP = 14
    RING_DIP = 15
    RING_TIP = 16

    # Meñique (PINKY)
    PINKY_MCP = 17
    PINKY_PIP = 18
    PINKY_DIP = 19
    PINKY_TIP = 20


# Grupos de landmarks útiles para clasificación
FINGER_TIPS = [
    HandLandmark.THUMB_TIP,
    HandLandmark.INDEX_TIP,
    HandLandmark.MIDDLE_TIP,
    HandLandmark.RING_TIP,
    HandLandmark.PINKY_TIP,
]

FINGER_PIPS = [
    HandLandmark.THUMB_IP,  # El pulgar no tiene PIP, usamos IP
    HandLandmark.INDEX_PIP,
    HandLandmark.MIDDLE_PIP,
    HandLandmark.RING_PIP,
    HandLandmark.PINKY_PIP,
]

FINGER_MCPS = [
    HandLandmark.THUMB_MCP,
    HandLandmark.INDEX_MCP,
    HandLandmark.MIDDLE_MCP,
    HandLandmark.RING_MCP,
    HandLandmark.PINKY_MCP,
]


@dataclass
class Landmark:
    """
    Un punto de referencia (landmark) en la mano.

    Attributes:
        x: Coordenada X normalizada (0.0 = izquierda, 1.0 = derecha)
        y: Coordenada Y normalizada (0.0 = arriba, 1.0 = abajo)
        z: Profundidad relativa (negativo = más cerca de cámara)
        visibility: Qué tan visible es (0.0 a 1.0), no siempre disponible
    """

    x: float
    y: float
    z: float
    visibility: float = 1.0

    def to_pixel(self, width: int, height: int) -> tuple[int, int]:
        """
        Convierte coordenadas normalizadas a píxeles.

        Args:
            width: Ancho de la imagen en píxeles
            height: Alto de la imagen en píxeles

        Returns:
            Tupla (x, y) en píxeles
        """
        return (int(self.x * width), int(self.y * height))

    def distance_to(self, other: "Landmark") -> float:
        """
        Calcula distancia euclidiana a otro landmark.

        Útil para comparar posiciones relativas de dedos.
        """
        return np.sqrt((self.x - other.x) ** 2 + (self.y - other.y) ** 2 + (self.z - other.z) ** 2)


@dataclass
class HandDetection:
    """
    Resultado de detectar una mano en un frame.

    Attributes:
        landmarks: Lista de 21 landmarks
        handedness: "Left" o "Right"
        confidence: Confianza de la detección (0.0 a 1.0)
    """

    landmarks: list[Landmark] = field(default_factory=list)
    handedness: str = "Unknown"
    confidence: float = 0.0

    def __post_init__(self):
        """Validación después de crear el objeto."""
        if self.landmarks and len(self.landmarks) != 21:
            raise ValueError(f"Expected 21 landmarks, got {len(self.landmarks)}")

    def get_landmark(self, landmark_id: HandLandmark) -> Landmark:
        """
        Obtiene un landmark específico por su ID.

        Args:
            landmark_id: ID del landmark (usar HandLandmark enum)

        Returns:
            El Landmark correspondiente
        """
        return self.landmarks[landmark_id]

    def get_finger_tips(self) -> list[Landmark]:
        """Retorna los landmarks de las puntas de los dedos."""
        return [self.landmarks[tip] for tip in FINGER_TIPS]

    def is_finger_extended(self, finger_tip: HandLandmark, finger_pip: HandLandmark) -> bool:
        """
        Determina si un dedo está extendido.

        Un dedo está extendido si su punta (TIP) está más arriba
        que su articulación PIP (en coordenadas Y, menor = más arriba).

        Nota: Esto funciona para la mano vista de frente.
        Para el pulgar se usa lógica diferente.

        Args:
            finger_tip: HandLandmark de la punta del dedo
            finger_pip: HandLandmark de la articulación PIP

        Returns:
            True si el dedo está extendido
        """
        tip = self.landmarks[finger_tip]
        pip = self.landmarks[finger_pip]

        # El pulgar es especial: comparamos X en vez de Y
        if finger_tip == HandLandmark.THUMB_TIP:
            # Para mano derecha: pulgar extendido si tip.x < mcp.x
            # Para mano izquierda: pulgar extendido si tip.x > mcp.x
            mcp = self.landmarks[HandLandmark.THUMB_MCP]
            if self.handedness == "Right":
                return tip.x < mcp.x
            else:
                return tip.x > mcp.x

        # Para otros dedos: extendido si la punta está más arriba que PIP
        return tip.y < pip.y

    def get_extended_fingers(self) -> list[bool]:
        """
        Retorna lista de 5 booleanos indicando qué dedos están extendidos.

        Returns:
            [thumb, index, middle, ring, pinky] como booleanos
        """
        return [
            self.is_finger_extended(HandLandmark.THUMB_TIP, HandLandmark.THUMB_IP),
            self.is_finger_extended(HandLandmark.INDEX_TIP, HandLandmark.INDEX_PIP),
            self.is_finger_extended(HandLandmark.MIDDLE_TIP, HandLandmark.MIDDLE_PIP),
            self.is_finger_extended(HandLandmark.RING_TIP, HandLandmark.RING_PIP),
            self.is_finger_extended(HandLandmark.PINKY_TIP, HandLandmark.PINKY_PIP),
        ]

    def count_extended_fingers(self) -> int:
        """Cuenta cuántos dedos están extendidos."""
        return sum(self.get_extended_fingers())


# =============================================================================
# Detector con API Legacy (mp.solutions)
# =============================================================================

class HandDetectorLegacy:
    """Detector usando la API legacy de MediaPipe (mp.solutions.hands)."""

    def __init__(
        self,
        max_hands: int = 1,
        min_detection_confidence: float = 0.7,
        min_tracking_confidence: float = 0.5,
    ):
        self.max_hands = max_hands
        self.min_detection_confidence = min_detection_confidence
        self.min_tracking_confidence = min_tracking_confidence

        self._mp_hands = mp.solutions.hands
        self._hands = self._mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=max_hands,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self._mp_draw = mp.solutions.drawing_utils

        logger.info("HandDetector initialized (Legacy API)")

    def detect(self, frame: Frame) -> list[HandDetection]:
        rgb_image = frame.rgb
        results = self._hands.process(rgb_image)

        detections: list[HandDetection] = []

        if results.multi_hand_landmarks is None:
            return detections

        for idx, hand_landmarks in enumerate(results.multi_hand_landmarks):
            handedness = "Unknown"
            confidence = 0.0
            if results.multi_handedness:
                hand_info = results.multi_handedness[idx]
                handedness = hand_info.classification[0].label
                confidence = hand_info.classification[0].score

            landmarks = [
                Landmark(
                    x=lm.x,
                    y=lm.y,
                    z=lm.z,
                    visibility=getattr(lm, "visibility", 1.0),
                )
                for lm in hand_landmarks.landmark
            ]

            detections.append(
                HandDetection(
                    landmarks=landmarks,
                    handedness=handedness,
                    confidence=confidence,
                )
            )

        return detections

    def draw_landmarks(self, frame: Frame, detections: list[HandDetection]) -> np.ndarray:
        annotated = frame.image.copy()

        for detection in detections:
            for i, lm in enumerate(detection.landmarks):
                px = lm.to_pixel(frame.width, frame.height)
                cv2.circle(annotated, px, 3, (0, 255, 0), -1)

            # Dibujar conexiones manualmente
            connections = [
                (0, 1), (1, 2), (2, 3), (3, 4),  # Pulgar
                (0, 5), (5, 6), (6, 7), (7, 8),  # Índice
                (0, 9), (9, 10), (10, 11), (11, 12),  # Medio
                (0, 13), (13, 14), (14, 15), (15, 16),  # Anular
                (0, 17), (17, 18), (18, 19), (19, 20),  # Meñique
                (5, 9), (9, 13), (13, 17),  # Palma
            ]
            for start, end in connections:
                pt1 = detection.landmarks[start].to_pixel(frame.width, frame.height)
                pt2 = detection.landmarks[end].to_pixel(frame.width, frame.height)
                cv2.line(annotated, pt1, pt2, (255, 0, 0), 2)

            wrist = detection.get_landmark(HandLandmark.WRIST)
            wrist_px = wrist.to_pixel(frame.width, frame.height)
            cv2.putText(
                annotated,
                f"{detection.handedness} ({detection.confidence:.2f})",
                (wrist_px[0], wrist_px[1] - 10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (255, 255, 255),
                1,
            )

        return annotated

    def close(self) -> None:
        self._hands.close()
        logger.info("HandDetector closed (Legacy)")


# =============================================================================
# Detector con API Nueva (mp.tasks)
# =============================================================================

# URL del modelo de manos de MediaPipe
HAND_LANDMARKER_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
MODEL_DIR = Path(__file__).parent / "models"
MODEL_PATH = MODEL_DIR / "hand_landmarker.task"


def download_model_if_needed() -> Path:
    """Descarga el modelo de MediaPipe si no existe."""
    if MODEL_PATH.exists():
        return MODEL_PATH

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    logger.info(f"Downloading hand landmarker model to {MODEL_PATH}...")

    try:
        urllib.request.urlretrieve(HAND_LANDMARKER_MODEL_URL, MODEL_PATH)
        logger.info("Model downloaded successfully")
    except Exception as e:
        logger.error(f"Failed to download model: {e}")
        raise

    return MODEL_PATH


class HandDetectorTasks:
    """Detector usando la API nueva de MediaPipe (mp.tasks.vision)."""

    def __init__(
        self,
        max_hands: int = 1,
        min_detection_confidence: float = 0.7,
        min_tracking_confidence: float = 0.5,
    ):
        self.max_hands = max_hands
        self.min_detection_confidence = min_detection_confidence
        self.min_tracking_confidence = min_tracking_confidence

        # Descargar modelo si es necesario
        model_path = download_model_if_needed()

        # Importar componentes de tasks
        from mediapipe.tasks import python as mp_tasks
        from mediapipe.tasks.python import vision

        # Configurar opciones
        base_options = mp_tasks.BaseOptions(model_asset_path=str(model_path))
        options = vision.HandLandmarkerOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.IMAGE,
            num_hands=max_hands,
            min_hand_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )

        self._landmarker = vision.HandLandmarker.create_from_options(options)
        logger.info("HandDetector initialized (Tasks API)")

    def detect(self, frame: Frame) -> list[HandDetection]:
        from mediapipe import Image, ImageFormat

        # Convertir frame a formato MediaPipe
        rgb_image = frame.rgb
        mp_image = Image(image_format=ImageFormat.SRGB, data=rgb_image)

        # Detectar
        results = self._landmarker.detect(mp_image)

        detections: list[HandDetection] = []

        if not results.hand_landmarks:
            return detections

        for idx, hand_landmarks in enumerate(results.hand_landmarks):
            # Obtener handedness
            handedness = "Unknown"
            confidence = 0.0
            if results.handedness and idx < len(results.handedness):
                hand_info = results.handedness[idx]
                if hand_info:
                    handedness = hand_info[0].category_name
                    confidence = hand_info[0].score

            # Convertir landmarks
            landmarks = [
                Landmark(
                    x=lm.x,
                    y=lm.y,
                    z=lm.z,
                    visibility=getattr(lm, "visibility", 1.0) if hasattr(lm, "visibility") else 1.0,
                )
                for lm in hand_landmarks
            ]

            detections.append(
                HandDetection(
                    landmarks=landmarks,
                    handedness=handedness,
                    confidence=confidence,
                )
            )

        return detections

    def draw_landmarks(self, frame: Frame, detections: list[HandDetection]) -> np.ndarray:
        annotated = frame.image.copy()

        for detection in detections:
            # Dibujar landmarks
            for lm in detection.landmarks:
                px = lm.to_pixel(frame.width, frame.height)
                cv2.circle(annotated, px, 3, (0, 255, 0), -1)

            # Dibujar conexiones
            connections = [
                (0, 1), (1, 2), (2, 3), (3, 4),
                (0, 5), (5, 6), (6, 7), (7, 8),
                (0, 9), (9, 10), (10, 11), (11, 12),
                (0, 13), (13, 14), (14, 15), (15, 16),
                (0, 17), (17, 18), (18, 19), (19, 20),
                (5, 9), (9, 13), (13, 17),
            ]
            for start, end in connections:
                pt1 = detection.landmarks[start].to_pixel(frame.width, frame.height)
                pt2 = detection.landmarks[end].to_pixel(frame.width, frame.height)
                cv2.line(annotated, pt1, pt2, (255, 0, 0), 2)

            wrist = detection.get_landmark(HandLandmark.WRIST)
            wrist_px = wrist.to_pixel(frame.width, frame.height)
            cv2.putText(
                annotated,
                f"{detection.handedness} ({detection.confidence:.2f})",
                (wrist_px[0], wrist_px[1] - 10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (255, 255, 255),
                1,
            )

        return annotated

    def close(self) -> None:
        self._landmarker.close()
        logger.info("HandDetector closed (Tasks)")


# =============================================================================
# Detector unificado - elige automáticamente la API correcta
# =============================================================================

class HandDetector:
    """
    Detector de manos usando MediaPipe.

    Automáticamente detecta qué versión de MediaPipe está instalada
    y usa la API correcta (legacy o tasks).

    Uso:
    ----
    ```python
    detector = HandDetector()

    with Camera() as cam:
        for frame in cam.stream():
            hands = detector.detect(frame)
            for hand in hands:
                print(f"Detected {hand.handedness} hand")
    ```
    """

    def __init__(
        self,
        max_hands: int = 1,
        min_detection_confidence: float | None = None,
        min_tracking_confidence: float | None = None,
    ):
        """
        Inicializa el detector.

        Args:
            max_hands: Máximo de manos a detectar (1 o 2)
            min_detection_confidence: Confianza mínima para detección inicial
            min_tracking_confidence: Confianza mínima para tracking continuo
        """
        self.max_hands = max_hands
        self.min_detection_confidence = (
            min_detection_confidence
            if min_detection_confidence is not None
            else settings.min_detection_confidence
        )
        self.min_tracking_confidence = (
            min_tracking_confidence
            if min_tracking_confidence is not None
            else settings.min_tracking_confidence
        )

        # Elegir implementación según API disponible
        if HAS_LEGACY_API:
            self._impl = HandDetectorLegacy(
                max_hands=max_hands,
                min_detection_confidence=self.min_detection_confidence,
                min_tracking_confidence=self.min_tracking_confidence,
            )
        elif HAS_TASKS_API:
            self._impl = HandDetectorTasks(
                max_hands=max_hands,
                min_detection_confidence=self.min_detection_confidence,
                min_tracking_confidence=self.min_tracking_confidence,
            )
        else:
            raise RuntimeError(
                "MediaPipe no tiene una API compatible. "
                "Instala mediapipe>=0.10.0"
            )

        logger.info(
            f"HandDetector ready: max_hands={max_hands}, "
            f"detection_conf={self.min_detection_confidence}, "
            f"tracking_conf={self.min_tracking_confidence}"
        )

    def detect(self, frame: Frame) -> list[HandDetection]:
        """Detecta manos en un frame."""
        return self._impl.detect(frame)

    def draw_landmarks(self, frame: Frame, detections: list[HandDetection]) -> np.ndarray:
        """Dibuja los landmarks en la imagen (útil para debug)."""
        return self._impl.draw_landmarks(frame, detections)

    def close(self) -> None:
        """Libera recursos de MediaPipe."""
        self._impl.close()
