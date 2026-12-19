import time
from pathlib import Path

import cv2
from pyModbusTCP.server import ModbusServer
from ultralytics import YOLO


SERVER_HOST = "0.0.0.0"
SERVER_PORT = 502
HOLDING_REGISTER_ADDRESS = 528  # Must match REG in the ESP32 sketch (zero-based).
COIL_ADDRESS = 0  # Must match COIL_ADDRESS in the ESP32 sketch (zero-based).
PERSON_LOST_DELAY_SECONDS = 0.5  # Ignore short gaps in person detection.

server = ModbusServer(host=SERVER_HOST, port=SERVER_PORT, no_block=True)
model = YOLO(str(Path(__file__).resolve().with_name("yolo26n.onnx")))
cap = cv2.VideoCapture(0)  # Webcam; replace 0 with a video path if needed.

if not cap.isOpened():
    cap.release()
    raise RuntimeError("Could not open the webcam. Check that it is connected and not in use.")

seen = set()
last_person_seen = None
coil_on = False
window_name = "YOLO Detection - Q or Esc to quit"

try:
    print(f"Starting Modbus server on {SERVER_HOST}:{SERVER_PORT}...")
    server.start()
    server.data_bank.set_coils(COIL_ADDRESS, [False])
    print("Server is online and listening.")

    while cap.isOpened():
        ok, frame = cap.read()
        if not ok:
            print("Could not read a frame from the webcam.")
            break

        result = model.track(
            frame,
            persist=True,
            classes=[0],
            tracker="bytetrack.yaml",
            verbose=True,
            device="cuda",
        )[0]
        if result.boxes is not None and result.boxes.is_track:
            seen.update(result.boxes.id.int().cpu().tolist())

        # Presence does not require a confirmed tracking ID. classes=[0]
        # restricts detections to people.
        now = time.monotonic()
        person_detected = result.boxes is not None and len(result.boxes) > 0
        if person_detected:
            last_person_seen = now
        next_coil_on = last_person_seen is not None and (
            now - last_person_seen < PERSON_LOST_DELAY_SECONDS
        )
        if next_coil_on != coil_on:
            server.data_bank.set_coils(COIL_ADDRESS, [next_coil_on])
            coil_on = next_coil_on
            print(f"Modbus coil [{COIL_ADDRESS}]: {'ON' if coil_on else 'OFF'}")

        annotated_frame = result.plot()
        cv2.putText(
            annotated_frame, f"Unique people: {len(seen)}", (20, 35),
            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2,
        )
        cv2.putText(
            annotated_frame, f"Modbus coil: {'ON' if coil_on else 'OFF'}", (20, 70),
            cv2.FONT_HERSHEY_SIMPLEX, 0.8,
            (0, 255, 0) if coil_on else (0, 0, 255), 2,
        )
        cv2.imshow(window_name, annotated_frame)
        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), 27) or cv2.getWindowProperty(window_name, cv2.WND_PROP_VISIBLE) < 1:
            break
finally:
    print("\nShutting down the server...")
    server.data_bank.set_coils(COIL_ADDRESS, [False])
    cap.release()
    server.stop()
    cv2.destroyAllWindows()

if seen:
    print(f"{len(seen)} unique people, highest ID {max(seen)}")
else:
    print("No people were tracked.")
