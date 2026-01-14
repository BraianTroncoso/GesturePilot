"""Script to start gesture detection on Windows."""
import sys
import time
import os

# Fix encoding for Windows console
if sys.platform == "win32":
    os.system("chcp 65001 >nul 2>&1")
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

sys.path.insert(0, "src")

from gesture_pilot.controller import GesturePilotController

def main():
    print("Initializing GesturePilot Controller...")
    controller = GesturePilotController()

    print("Starting gesture detection...")
    success = controller.start()

    if success:
        print("[OK] Gesture detection STARTED")
        print(f"   Status: {controller.status.name}")
        print(f"   State: {controller.state.name}")
        print("   Hint: Show OPEN PALM to start listening")
        print("\nDetection running... Press Ctrl+C to stop.")

        try:
            while controller.is_running:
                time.sleep(1)
                print(f"   FPS: {controller.stats.fps:.1f} | State: {controller.state.name} | Gestures: {controller.stats.gestures_detected}")
        except KeyboardInterrupt:
            print("\nStopping...")
        finally:
            controller.stop()
            print("Stopped.")
    else:
        print("[FAIL] Failed to start gesture detection")
        print(f"   Status: {controller.status.name}")
        return 1

    return 0

if __name__ == "__main__":
    sys.exit(main())
