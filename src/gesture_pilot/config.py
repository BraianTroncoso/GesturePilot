"""
Configuración de GesturePilot usando Pydantic.

Pydantic nos permite:
1. Definir configuración como clases con tipos
2. Validar automáticamente los valores
3. Cargar desde variables de entorno
4. Tener valores por defecto sensatos

Ejemplo de uso:
    from gesture_pilot.config import settings
    print(settings.camera_index)  # 0
    print(settings.log_level)     # INFO
"""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class GestureSettings(BaseSettings):
    """
    Configuración principal de GesturePilot.

    Los valores se cargan en este orden de prioridad (menor a mayor):
    1. Valores por defecto definidos aquí
    2. Archivo .env (si existe)
    3. Variables de entorno del sistema

    Ejemplo: Si defines GESTURE_CAMERA_INDEX=1 en tu terminal,
    eso sobreescribe el default de 0.
    """

    # =========================================================================
    # model_config le dice a Pydantic cómo comportarse
    # =========================================================================
    model_config = SettingsConfigDict(
        # Prefijo para variables de entorno: GESTURE_CAMERA_INDEX, GESTURE_LOG_LEVEL, etc.
        env_prefix="GESTURE_",
        # Archivo .env a cargar (si existe)
        env_file=".env",
        # No fallar si .env no existe
        env_file_encoding="utf-8",
        # Ignorar campos extra que no están definidos
        extra="ignore",
    )

    # =========================================================================
    # Configuración de Cámara
    # =========================================================================

    camera_index: int = Field(
        default=0,
        description="Índice de la cámara a usar (0 = default del sistema)",
        ge=0,  # ge = greater or equal (mayor o igual a 0)
    )

    camera_width: int = Field(
        default=640,
        description="Ancho de captura en píxeles",
        ge=320,
        le=1920,
    )

    camera_height: int = Field(
        default=480,
        description="Alto de captura en píxeles",
        ge=240,
        le=1080,
    )

    camera_fps: int = Field(
        default=30,
        description="Frames por segundo de captura",
        ge=15,
        le=60,
    )

    camera_mirror: bool = Field(
        default=True,
        description="Espejo horizontal de la cámara (para verse reflejado)",
    )

    # =========================================================================
    # Configuración de Detección
    # =========================================================================

    min_detection_confidence: float = Field(
        default=0.7,
        description="Confianza mínima para detectar una mano (0.0 a 1.0)",
        ge=0.0,
        le=1.0,
    )

    min_tracking_confidence: float = Field(
        default=0.5,
        description="Confianza mínima para tracking continuo de mano",
        ge=0.0,
        le=1.0,
    )

    gesture_hold_time_ms: int = Field(
        default=3000,
        description="Tiempo en ms que debe mantenerse un gesto para activarlo",
        ge=100,
        le=5000,
    )

    # =========================================================================
    # Configuración de Estados y Timeouts
    # =========================================================================

    listening_timeout_s: int = Field(
        default=30,
        description="Timeout en segundos para el estado LISTENING",
        ge=5,
        le=120,
    )

    preview_timeout_s: int = Field(
        default=10,
        description="Timeout en segundos para el estado PREVIEW",
        ge=3,
        le=30,
    )

    # =========================================================================
    # Configuración de Debug y Logging
    # =========================================================================

    debug_window: bool = Field(
        default=False,
        description="Mostrar ventana de debug con landmarks de manos",
    )

    show_preview: bool = Field(
        default=True,
        description="Mostrar ventana de preview con la cámara, estado y logs en tiempo real",
    )

    log_level: str = Field(
        default="INFO",
        description="Nivel de logging: DEBUG, INFO, WARNING, ERROR",
    )

    # =========================================================================
    # Configuración de Feedback
    # =========================================================================

    feedback_sound: bool = Field(
        default=True,
        description="Reproducir sonidos de feedback cuando se detectan gestos",
    )

    # =========================================================================
    # Configuración de Voice Mode
    # =========================================================================

    whisper_model: str = Field(
        default="small",
        description="Modelo de Whisper: tiny, base, small, medium, large (small recomendado)",
    )

    silence_timeout: float = Field(
        default=2.0,
        description="Segundos de silencio para finalizar grabación (2.0 recomendado)",
        ge=1.0,
        le=10.0,
    )

    whisper_language: str = Field(
        default="es",
        description="Idioma para transcripción (es, en, etc.)",
    )

    audio_sample_rate: int = Field(
        default=16000,
        description="Sample rate para grabación de audio (16000 es óptimo para Whisper)",
        ge=8000,
        le=48000,
    )

    audio_channels: int = Field(
        default=1,
        description="Canales de audio (1 = mono, recomendado para STT)",
        ge=1,
        le=2,
    )

    voice_enabled: bool = Field(
        default=True,
        description="Habilitar modo de voz (grabación + transcripción)",
    )


# ============================================================================
# Instancia global de configuración
# ============================================================================
# Usamos una instancia global para que toda la app use la misma configuración.
# Se crea una sola vez cuando se importa este módulo.
#
# Uso en otros archivos:
#   from gesture_pilot.config import settings
#   print(settings.camera_index)
# ============================================================================
settings = GestureSettings()
