#!/usr/bin/env python3
"""
Herramienta de Calibración para GesturePilot.

Permite probar y calibrar la transcripción de voz en tiempo real
con feedback visual.

Uso:
    python scripts/calibrate.py --preview

Controles:
    ESPACIO - Iniciar/detener grabación
    Q - Salir
    R - Reiniciar
"""

import argparse
import sys
import threading
import time
from pathlib import Path

# Agregar src al path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import cv2
import numpy as np
from loguru import logger

# Configurar logger
logger.remove()
logger.add(sys.stderr, level="INFO", format="{time:HH:mm:ss} | {level} | {message}")


class CalibrationTool:
    """Herramienta de calibración interactiva."""

    def __init__(self, show_preview: bool = True):
        self.show_preview = show_preview
        self.running = False
        self.recording = False
        self.last_transcription = ""
        self.volume_level = 0.0
        self.state = "IDLE"

        # Componentes
        self.camera = None
        self.voice_mode = None
        self.presence_checker = None
        self.wake_word = None

        # Stats
        self.transcription_count = 0
        self.wake_word_detections = 0

    def setup(self):
        """Inicializa componentes."""
        logger.info("Inicializando componentes...")

        try:
            from gesture_pilot.gesture import Camera
            from gesture_pilot.integration import VoiceMode, PresenceChecker
            from gesture_pilot.integration.wakeword import WakeWordDetector
            from gesture_pilot.config import settings

            # Cámara
            self.camera = Camera(
                camera_index=settings.camera_index,
                width=640,
                height=480,
            )
            logger.info("Cámara inicializada")

            # Presence
            self.presence_checker = PresenceChecker()
            logger.info("Detector de presencia inicializado")

            # Voice
            self.voice_mode = VoiceMode()
            logger.info(f"VoiceMode inicializado (modelo: {settings.whisper_model})")

            # Wake word
            self.wake_word = WakeWordDetector()
            self.wake_word.on_wake_word(self._on_wake_word)
            logger.info("Wake word detector inicializado")

            return True

        except Exception as e:
            logger.error(f"Error inicializando: {e}")
            return False

    def _on_wake_word(self, result):
        """Callback cuando se detecta wake word."""
        self.wake_word_detections += 1
        logger.info(f"🎯 Wake word: '{result.word}' (confianza: {result.confidence:.2f})")
        self.start_recording()

    def start_recording(self):
        """Inicia grabación."""
        if self.recording:
            return

        self.recording = True
        self.state = "LISTENING"
        logger.info("🎤 Grabando...")

        if self.voice_mode:
            self.voice_mode._recorder.on_silence = self._on_silence
            self.voice_mode.start_recording()

    def stop_recording(self):
        """Detiene grabación y transcribe."""
        if not self.recording:
            return

        self.recording = False
        self.state = "PROCESSING"
        logger.info("⏳ Transcribiendo...")

        if self.voice_mode and self.voice_mode.is_recording:
            result = self.voice_mode.stop_and_transcribe()

            if result and result.text:
                self.last_transcription = result.text
                self.transcription_count += 1
                logger.info(f"📝 Transcripción: '{result.text}'")
                logger.info(f"   Duración: {result.duration_s:.1f}s, Tiempo: {result.transcription_time_s:.1f}s")
            else:
                self.last_transcription = "(silencio)"
                logger.warning("No se detectó voz")

        self.state = "IDLE"

    def _on_silence(self):
        """Callback cuando hay silencio."""
        logger.info("🔇 Silencio detectado")
        self.stop_recording()

    def run(self):
        """Loop principal."""
        if not self.setup():
            return

        self.running = True

        # Iniciar wake word
        if self.wake_word:
            self.wake_word.start()
            logger.info("Wake word detector iniciado (di 'Hey Jarvis')")

        logger.info("")
        logger.info("=" * 50)
        logger.info("CONTROLES:")
        logger.info("  ESPACIO - Grabar manualmente")
        logger.info("  Q - Salir")
        logger.info("  'Hey Jarvis' - Activar por voz")
        logger.info("=" * 50)
        logger.info("")

        try:
            if self.show_preview and self.camera:
                self._run_with_preview()
            else:
                self._run_without_preview()
        except KeyboardInterrupt:
            logger.info("Interrumpido por usuario")
        finally:
            self.cleanup()

    def _run_with_preview(self):
        """Loop con ventana de preview."""
        with self.camera as cam:
            for frame in cam.stream():
                if not self.running:
                    break

                # Procesar frame
                img = cv2.flip(frame.image.copy(), 1)

                # Detectar presencia
                if self.presence_checker:
                    is_present = self.presence_checker.check(frame)
                else:
                    is_present = True

                # Dibujar UI
                self._draw_ui(img, is_present)

                # Mostrar
                cv2.imshow("GesturePilot - Calibracion", img)

                # Teclas
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    self.running = False
                elif key == ord(' '):  # Espacio
                    if not self.recording:
                        self.start_recording()
                    else:
                        self.stop_recording()
                elif key == ord('r'):
                    self.last_transcription = ""
                    logger.info("Reset")

        cv2.destroyAllWindows()

    def _run_without_preview(self):
        """Loop sin preview."""
        logger.info("Modo sin preview. Presiona Ctrl+C para salir.")
        while self.running:
            time.sleep(0.1)

    def _draw_ui(self, img, is_present):
        """Dibuja la interfaz en la imagen."""
        h, w = img.shape[:2]

        # Colores
        colors = {
            "IDLE": (0, 200, 0),
            "LISTENING": (0, 100, 255),
            "PROCESSING": (0, 200, 255),
        }
        color = colors.get(self.state, (255, 255, 255))

        # Barra superior
        cv2.rectangle(img, (0, 0), (w, 80), (20, 20, 20), -1)

        # Estado
        cv2.putText(img, f"Estado: {self.state}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

        # Presencia
        presence_text = "Usuario: SI" if is_present else "Usuario: NO"
        presence_color = (0, 255, 0) if is_present else (0, 0, 255)
        cv2.putText(img, presence_text, (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, presence_color, 2)

        # Indicador REC
        if self.recording:
            if int(time.time() * 2) % 2:
                cv2.circle(img, (w - 30, 40), 15, (0, 0, 255), -1)
            cv2.putText(img, "REC", (w - 80, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)

        # Stats
        stats = f"Transcripciones: {self.transcription_count} | Wake words: {self.wake_word_detections}"
        cv2.putText(img, stats, (w - 350, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)

        # Barra inferior - última transcripción
        cv2.rectangle(img, (0, h - 60), (w, h), (20, 20, 20), -1)

        if self.last_transcription:
            text = self.last_transcription
            if len(text) > 70:
                text = text[:67] + "..."
            cv2.putText(img, f"Ultimo: {text}", (10, h - 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)

        # Instrucciones
        cv2.putText(img, "ESPACIO: grabar | Q: salir | 'Hey Jarvis': activar voz",
                    (10, h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (150, 150, 150), 1)

    def cleanup(self):
        """Limpia recursos."""
        logger.info("Limpiando recursos...")

        if self.wake_word:
            self.wake_word.stop()

        if self.voice_mode and self.voice_mode.is_recording:
            self.voice_mode.stop_recording()

        if self.presence_checker:
            self.presence_checker.close()

        logger.info("Listo.")


def main():
    parser = argparse.ArgumentParser(description="Calibración de GesturePilot")
    parser.add_argument("--preview", "-p", action="store_true",
                        help="Mostrar ventana de preview con cámara")
    parser.add_argument("--no-preview", action="store_true",
                        help="Solo consola, sin ventana")

    args = parser.parse_args()

    show_preview = args.preview or not args.no_preview

    print("\n" + "=" * 50)
    print("  GesturePilot - Herramienta de Calibración")
    print("=" * 50 + "\n")

    tool = CalibrationTool(show_preview=show_preview)
    tool.run()


if __name__ == "__main__":
    main()
