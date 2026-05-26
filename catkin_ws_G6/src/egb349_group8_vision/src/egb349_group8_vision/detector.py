#!/usr/bin/env python3

from pathlib import Path
from typing import Any, List

from ultralytics import YOLO


class ObjectDetector:
    """Loads and runs the trained Ultralytics YOLO model."""

    def __init__(
        self,
        model_path: str,
        confidence: float = 0.60,
        iou: float = 0.50,
        image_size: int = 416,
        device: str = "cpu",
    ) -> None:
        self.model_path = Path(model_path).expanduser()
        self.confidence = confidence
        self.iou = iou
        self.image_size = image_size
        self.device = device

        if not self.model_path.exists():
            raise FileNotFoundError(
                f"YOLO model not found: {self.model_path}"
            )

        self.model = YOLO(str(self.model_path), task="detect")

    def infer(self, frame) -> List[Any]:
        """Run object detection on one OpenCV BGR frame."""
        return self.model.predict(
            source=frame,
            conf=self.confidence,
            iou=self.iou,
            imgsz=self.image_size,
            device=self.device,
            verbose=False,
        )