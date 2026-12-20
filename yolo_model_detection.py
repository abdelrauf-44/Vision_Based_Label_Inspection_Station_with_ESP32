"""Live bottle inspection and Modbus TCP server."""

import argparse
import math
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from pyModbusTCP.server import ModbusServer
from ultralytics import YOLO


SERVER_HOST = "0.0.0.0"
SERVER_PORT = 502
BOTTLE_PRESENT_COIL = 0
LABEL_PRESENT_COIL = 1
MODEL_ROOT = Path(__file__).resolve().parent / "models"
DETECTOR_PATH = MODEL_ROOT / "detection" / "yolo26m.pt"
CLASSIFIER_PATH = MODEL_ROOT / "classification" / "best.pt"

WHITE = (247, 244, 239)
MUTED = (174, 161, 146)
GREEN = (169, 223, 83)
AMBER = (103, 196, 255)
PANEL = (43, 34, 28)


def select_box(boxes, previous, width, height):
    """Prefer the previously selected bottle, otherwise the largest valid crop."""
    if boxes is None:
        return None

    candidates = []
    for *xyxy, confidence, _ in boxes.data.cpu().tolist():
        x1, y1, x2, y2 = xyxy
        box = (max(0, math.floor(x1)), max(0, math.floor(y1)),
               min(width, math.ceil(x2)), min(height, math.ceil(y2)))
        left, top, right, bottom = box
        if right - left < 10 or bottom - top < 10:
            continue
        center = ((left + right) / 2, (top + bottom) / 2)
        area = (right - left) * (bottom - top)
        candidates.append((box, confidence, center, area))

    if not candidates:
        return None
    if previous is not None:
        center, radius = previous
        nearest = min(candidates, key=lambda item: (math.dist(item[2], center), -item[3]))
        if math.dist(nearest[2], center) <= radius:
            return nearest
    return max(candidates, key=lambda item: (item[3], item[1]))


def label(canvas, value, x, y, size=0.55, color=WHITE, thickness=1):
    cv2.putText(canvas, value, (x, y), cv2.FONT_HERSHEY_SIMPLEX,
                size, color, thickness, cv2.LINE_AA)


def render(frame, box, crop, prediction, confidence, coil_values):
    """Render the reference live preview with the current Modbus values."""
    canvas = np.full((768, 1600, 3), (27, 21, 17), dtype=np.uint8)
    video = cv2.resize(frame, (1280, 720), interpolation=cv2.INTER_AREA)
    accent = {"labeled": GREEN, "unlabeled": AMBER}.get(prediction, MUTED)
    if box is not None:
        height, width = frame.shape[:2]
        x1, y1, x2, y2 = (round(value * scale) for value, scale in zip(
            box, (1280 / width, 720 / height, 1280 / width, 720 / height)
        ))
        length = min(24, (x2 - x1) // 2, (y2 - y1) // 2)
        for x, dx in ((x1, length), (x2, -length)):
            for y, dy in ((y1, length), (y2, -length)):
                cv2.line(video, (x, y), (x + dx, y), accent, 3, cv2.LINE_AA)
                cv2.line(video, (x, y), (x, y + dy), accent, 3, cv2.LINE_AA)

    canvas[:720, :1280] = video
    cv2.line(canvas, (1280, 0), (1280, 767), (56, 45, 37), 1)
    cv2.rectangle(canvas, (1307, 43), (1314, 80), GREEN, -1)
    label(canvas, "Bottle classifier", 1326, 64, 0.72, thickness=2)
    label(canvas, "YOLO26 Nano", 1328, 88, 0.47, MUTED)

    cv2.rectangle(canvas, (1305, 124), (1574, 278), PANEL, -1)
    label(canvas, "PREDICTION", 1325, 154, 0.48, MUTED)
    label(canvas, prediction.capitalize() if prediction else "No detection",
          1325, 203, 0.95, accent, 2)
    if confidence is not None:
        label(canvas, f"{confidence:.1%} confidence", 1325, 238, 0.57)
        cv2.rectangle(canvas, (1325, 256), (1553, 262), (76, 63, 55), -1)
        cv2.rectangle(canvas, (1325, 256), (1325 + round(228 * confidence), 262), accent, -1)

    label(canvas, "MODBUS TCP COILS", 1307, 312, 0.48, MUTED)
    for address, name, active, top in (
        (BOTTLE_PRESENT_COIL, "Bottle present", coil_values[0], 327),
        (LABEL_PRESENT_COIL, "Label present", coil_values[1], 384),
    ):
        cv2.rectangle(canvas, (1305, top), (1574, top + 48), PANEL, -1)
        label(canvas, f"Coil {address}", 1320, top + 17, 0.43, MUTED)
        label(canvas, name, 1320, top + 37, 0.53)
        label(canvas, str(int(active)), 1535, top + 33, 0.85, GREEN if active else MUTED, 2)

    label(canvas, "CROP SENT TO CLASSIFIER", 1307, 466, 0.47, MUTED)
    if crop is not None:
        height, width = crop.shape[:2]
        scale = min(260 / width, 238 / height)
        preview = cv2.resize(crop, (max(1, round(width * scale)), max(1, round(height * scale))))
        height, width = preview.shape[:2]
        left, top = 1440 - width // 2, 600 - height // 2
        canvas[top:top + height, left:left + width] = preview
    else:
        label(canvas, "Waiting for bottle", 1355, 605, 0.52, MUTED)

    cv2.circle(canvas, (25, 746), 4, GREEN, -1, cv2.LINE_AA)
    label(canvas, "LIVE CAMERA", 39, 752, 0.48, MUTED)
    label(canvas, f"MODBUS TCP  /  PORT {SERVER_PORT}", 202, 752, 0.48, MUTED)
    label(canvas, "Esc or Q to close", 1098, 752, 0.48, MUTED)
    return canvas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=1, help="DirectShow camera index")
    parser.add_argument("--confidence", type=float, default=0.25, help="Minimum bottle detection confidence")
    parser.add_argument("--detector", type=Path, default=DETECTOR_PATH, help="Bottle detection weights")
    parser.add_argument("--classifier", type=Path, default=CLASSIFIER_PATH, help="Trained bottle classification weights")
    args = parser.parse_args()
    if not 0 < args.confidence <= 1:
        parser.error("--confidence must be greater than 0 and at most 1")
    for model_path in (args.detector, args.classifier):
        if not model_path.is_file():
            parser.error(f"Model file does not exist: {model_path}")

    detector = YOLO(str(args.detector))
    classifier = YOLO(str(args.classifier))
    bottle_class = next((i for i, name in detector.names.items() if name == "bottle"), None)
    if bottle_class is None:
        raise ValueError("The detector must have a bottle class.")
    if classifier.task != "classify" or set(classifier.names.values()) != {"labeled", "unlabeled"}:
        raise ValueError("The classification model must have labeled and unlabeled classes.")
    device = "0" if torch.cuda.is_available() else "cpu"

    server = ModbusServer(host=SERVER_HOST, port=SERVER_PORT, no_block=True)
    capture = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW)
    window = "Live Bottle Classifier"
    coil_values = [False, False]
    previous = None
    last_detection = -math.inf
    try:
        if not capture.isOpened():
            raise OSError(f"Could not open camera index {args.camera}. It may be in use by another app.")
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        server.data_bank.set_coils(BOTTLE_PRESENT_COIL, coil_values)
        server.start()
        print(f"Modbus server listening on {SERVER_HOST}:{SERVER_PORT} (device {device})", flush=True)
        print("Coil 0: bottle present | Coil 1: labeled bottle", flush=True)

        cv2.namedWindow(window, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        cv2.resizeWindow(window, 1280, 614)
        while True:
            ok, frame = capture.read()
            if not ok:
                raise OSError(f"Camera {args.camera} stopped returning frames")
            now = time.monotonic()
            height, width = frame.shape[:2]
            result = detector.predict(frame, classes=[bottle_class], conf=args.confidence,
                                      imgsz=960, device=device, verbose=False)[0]
            prior = previous if now - last_detection <= 0.5 else None
            picked = select_box(result.boxes, prior, width, height)
            box = crop = prediction = confidence = None
            if picked is not None:
                box, _, center, _ = picked
                x1, y1, x2, y2 = box
                previous = (center, math.hypot(x2 - x1, y2 - y1) / 2)
                last_detection = now
                crop = frame[y1:y2, x1:x2]
                result = classifier.predict(crop, imgsz=224, device=device, verbose=False)[0]
                prediction = result.names[result.probs.top1]
                confidence = result.probs.top1conf.item()

            # Write both contiguous coils together so clients can read one consistent result.
            next_coils = [picked is not None, prediction == "labeled"]
            server.data_bank.set_coils(BOTTLE_PRESENT_COIL, next_coils)
            if next_coils != coil_values:
                print(f"Modbus coils: bottle={int(next_coils[0])}, labeled={int(next_coils[1])}", flush=True)
            coil_values = next_coils

            cv2.imshow(window, render(frame, box, crop, prediction, confidence, coil_values))
            key = cv2.waitKey(1) & 0xFF
            if key in (27, ord("q"), ord("Q")) or cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        server.data_bank.set_coils(BOTTLE_PRESENT_COIL, [False, False])
        capture.release()
        if server.is_run:
            server.stop()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
