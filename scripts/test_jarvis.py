#!/usr/bin/env python
"""
Script de prueba para JarvisAssistant.

Prueba el nuevo flujo simplificado:
1. Detección de presencia
2. Activación con "Hey Jarvis" o Ctrl+Shift+G
3. Grabación de voz
4. Transcripción y envío

Uso:
    python scripts/test_jarvis.py [--no-wake-word] [--no-hotkey] [--no-presence] [--preview]
"""

import argparse
import sys
import time


def main():
    parser = argparse.ArgumentParser(description="Test JarvisAssistant")
    parser.add_argument("--no-wake-word", action="store_true", help="Disable wake word detection")
    parser.add_argument("--no-hotkey", action="store_true", help="Disable hotkey (Ctrl+Shift+G)")
    parser.add_argument("--no-presence", action="store_true", help="Disable presence detection")
    parser.add_argument("--preview", action="store_true", help="Show camera preview")
    args = parser.parse_args()

    print("=" * 60)
    print("  JarvisAssistant Test")
    print("=" * 60)
    print()
    print("Configuration:")
    print(f"  - Wake Word ('Hey Jarvis'): {'Enabled' if not args.no_wake_word else 'Disabled'}")
    print(f"  - Hotkey (Ctrl+Shift+G):    {'Enabled' if not args.no_hotkey else 'Disabled'}")
    print(f"  - Presence Detection:       {'Enabled' if not args.no_presence else 'Disabled'}")
    print(f"  - Camera Preview:           {'Enabled' if args.preview else 'Disabled'}")
    print()

    # Importar después de parsear args para que los errores de import se muestren bien
    try:
        from gesture_pilot import JarvisAssistant, JarvisState
    except ImportError as e:
        print(f"Error importing GesturePilot: {e}")
        print("Make sure you've installed the package: pip install -e .")
        return 1

    # Callbacks
    def on_state_change(old: JarvisState, new: JarvisState):
        emoji = {
            JarvisState.INACTIVE: "💤",
            JarvisState.IDLE: "✅",
            JarvisState.LISTENING: "🎤",
            JarvisState.PROCESSING: "⏳",
            JarvisState.ERROR: "❌",
        }
        print(f"  State: {emoji.get(old, '?')} {old.name} → {emoji.get(new, '?')} {new.name}")

    def on_transcription(text: str):
        print(f"  📝 Transcribed: '{text}'")

    # Crear asistente
    print("Initializing JarvisAssistant...")
    jarvis = JarvisAssistant(
        enable_wake_word=not args.no_wake_word,
        enable_hotkey=not args.no_hotkey,
        enable_presence=not args.no_presence,
        show_preview=args.preview,
    )

    jarvis.on_state_change(on_state_change)
    jarvis.on_transcription(on_transcription)

    # Iniciar
    print("Starting...")
    if not jarvis.start():
        print("Failed to start JarvisAssistant")
        return 1

    print()
    print("=" * 60)
    print("  JarvisAssistant is running!")
    print("=" * 60)
    print()
    print("How to use:")
    if not args.no_presence:
        print("  1. Make sure your face is visible to the camera")
    if not args.no_wake_word:
        print("  2. Say 'Hey Jarvis' to activate")
    if not args.no_hotkey:
        print("  3. Or press Ctrl+Shift+G to activate")
    print("  4. Speak your command")
    print("  5. Wait 3 seconds of silence - it will auto-process")
    print()
    print("  Press Ctrl+C to stop")
    print("  Press Escape to cancel recording")
    print()
    print("-" * 60)

    try:
        while jarvis.is_running:
            time.sleep(0.5)

            # Mostrar estado periódicamente
            status = jarvis.to_dict()
            state = status["state"]
            present = status["user_present"]
            prompts = status["stats"]["prompts_sent"]

            # Solo mostrar si hay algo interesante
            if state == "LISTENING":
                print("  🎤 Listening... (speak now)")

    except KeyboardInterrupt:
        print()
        print("Stopping...")

    jarvis.stop()

    # Resumen
    print()
    print("=" * 60)
    print("  Session Summary")
    print("=" * 60)
    stats = jarvis.stats
    print(f"  Prompts sent: {stats.prompts_sent}")
    if stats.last_prompt:
        print(f"  Last prompt:  '{stats.last_prompt[:50]}...'")
    print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
