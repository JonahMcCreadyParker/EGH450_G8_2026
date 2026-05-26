#!/usr/bin/env python3

import time
from typing import Dict, List

import cv2


class DetectionVisualiser:
    """Draws simple boxes, labels, confidence and FPS."""

    def __init__(self) -> None:
        self.previous_time = time.perf_counter()
        self.smoothed_fps = 0.0

    def parse_detections(self, result) -> List[Dict]:
        detections = []

        if result.boxes is None:
            return detections

        for box in result.boxes:
            class_id = int(box.cls[0].item())
            confidence = float(box.conf[0].item())
            x1, y1, x2, y2 = [
                int(value) for value in box.xyxy[0].tolist()
            ]

            class_name = result.names.get(
                class_id,
                str(class_id),
            )

            detections.append(
                {
                    "class_id": class_id,
                    "class_name": class_name,
                    "confidence": confidence,
                    "box": (x1, y1, x2, y2),
                    "centre": (
                        int((x1 + x2) / 2),
                        int((y1 + y2) / 2),
                    ),
                }
            )

        return detections

    def draw(self, frame, detections: List[Dict]):
        annotated = frame.copy()

        for detection in detections:
            x1, y1, x2, y2 = detection["box"]
            centre_x, centre_y = detection["centre"]

            label = (
                f'{detection["class_name"]} '
                f'{detection["confidence"]:.2f}'
            )

            cv2.rectangle(
                annotated,
                (x1, y1),
                (x2, y2),
                (255, 0, 0),
                2,
            )

            cv2.circle(
                annotated,
                (centre_x, centre_y),
                4,
                (0, 255, 255),
                -1,
            )

            label_y = max(y1 - 8, 20)

            cv2.putText(
                annotated,
                label,
                (x1, label_y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (255, 0, 0),
                2,
                cv2.LINE_AA,
            )

        current_time = time.perf_counter()
        elapsed = max(current_time - self.previous_time, 1e-6)
        current_fps = 1.0 / elapsed
        self.previous_time = current_time

        if self.smoothed_fps == 0:
            self.smoothed_fps = current_fps
        else:
            self.smoothed_fps = (
                0.9 * self.smoothed_fps
                + 0.1 * current_fps
            )

        status = (
            f"Detections: {len(detections)} | "
            f"FPS: {self.smoothed_fps:.1f}"
        )

        cv2.putText(
            annotated,
            status,
            (12, 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )

        return annotated