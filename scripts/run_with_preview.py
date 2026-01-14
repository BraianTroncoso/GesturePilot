"""GesturePilot with camera preview - SIMPLE version."""
import sys
sys.stdout.reconfigure(line_buffering=True)
sys.path.insert(0, "src")

import cv2
import time
from gesture_pilot.gesture.detector import HandDetector
from gesture_pilot.gesture.classifier import GestureClassifier, GestureTracker
from gesture_pilot.gesture.gestures import GestureType
from gesture_pilot.gesture.camera import Frame
from gesture_pilot.state import State, StateMachine, EventType
from gesture_pilot.integration import VoiceMode
from gesture_pilot.config import settings

print("Starting GesturePilot with Preview...")

# Components
detector = HandDetector()
classifier = GestureClassifier()
tracker = GestureTracker(hold_time_ms=500)
sm = StateMachine()
voice = VoiceMode()

# Tracking
last_held = GestureType.NONE
said = ""

def on_change(old, new, ctx):
    global said
    print(f"STATE: {old.name} -> {new.name}")
    if new == State.LISTENING and old != State.PAUSED:
        voice.start_recording()
    elif old == State.LISTENING and new == State.PROCESSING:
        r = voice.stop_and_transcribe()
        said = r.text if r and r.text else ""
        print(f"SAID: {said}" if said else "SAID: (nothing)")

sm.on_state_change(on_change)

# Camera - try index 0 with warmup
print("Opening camera 0...")
cap = cv2.VideoCapture(0)
if not cap.isOpened():
    print("ERROR: Cannot open camera 0")
    sys.exit(1)

print("Warming up camera (3 seconds)...")
time.sleep(1)
for _ in range(30):
    cap.read()
    time.sleep(0.1)

ret, frame = cap.read()
if not ret or frame is None:
    print("ERROR: Camera not producing frames")
    cap.release()
    sys.exit(1)

print(f"Camera ready! Frame size: {frame.shape}")

print("Press Q to quit, R to reset.")

t0 = time.time()
frames = 0

while True:
    ok, img = cap.read()
    if not ok:
        continue

    frames += 1
    fps = frames / (time.time() - t0) if time.time() > t0 else 0

    img = cv2.flip(img, 1)  # Espejo siempre activo
    h, w = img.shape[:2]

    # Detect
    frame = Frame(image=img, width=w, height=h, timestamp=time.time())
    hands = detector.detect(frame)

    gesture = GestureType.NONE
    held = GestureType.NONE

    if hands:
        hand = hands[0]
        # Draw landmarks
        for lm in hand.landmarks:
            cv2.circle(img, (int(lm.x*w), int(lm.y*h)), 3, (0,255,0), -1)

        # Classify
        c = classifier.classify(hand)
        gesture = c.gesture_type

        # Track hold
        s = tracker.update(c, time.time())
        if s.held_gesture != GestureType.NONE:
            held = s.held_gesture
            if held != last_held:
                last_held = held
                print(f"GESTURE: {held.name}")
                if held in sm.valid_gestures:
                    sm.process_gesture(held)
    else:
        last_held = GestureType.NONE

    # Auto transitions
    if sm.state == State.PROCESSING and sm.context.time_in_state_ms > 1500:
        sm.send_event(EventType.PROCESSING_COMPLETE)
    elif sm.state == State.EXECUTING and sm.context.time_in_state_ms > 500:
        sm.send_event(EventType.EXECUTION_COMPLETE)

    # Draw UI
    col = {State.IDLE:(128,128,128), State.LISTENING:(0,255,0),
           State.PROCESSING:(0,165,255), State.PREVIEW:(255,0,255),
           State.EXECUTING:(0,0,255)}.get(sm.state, (255,255,255))

    cv2.rectangle(img, (0,0), (w,80), (0,0,0), -1)
    cv2.putText(img, sm.state.name, (10,50), cv2.FONT_HERSHEY_SIMPLEX, 1.5, col, 3)
    cv2.putText(img, f"{gesture.name} | FPS:{fps:.0f}", (10,75), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200,200,200), 1)

    cv2.rectangle(img, (0,h-40), (w,h), col, -1)
    valid = ", ".join([g.name for g in sm.valid_gestures])
    cv2.putText(img, f"Valid: {valid}", (10,h-12), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255,255,255), 1)

    if said:
        cv2.putText(img, f"Said: {said[:40]}", (10,h-50), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,255,255), 1)

    cv2.imshow("GesturePilot", img)

    k = cv2.waitKey(1) & 0xFF
    if k == ord('q'):
        break
    elif k == ord('r'):
        sm.reset()
        said = ""
        if voice.is_recording:
            voice.stop_recording()

cap.release()
cv2.destroyAllWindows()
detector.close()
print("Done.")
