#!/usr/bin/env python3

import argparse
from pathlib import Path

import cv2

from egb349_group8_vision.detector import ObjectDetector
from egb349_group8_vision.visualiser import DetectionVisualiser


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Test the EGH450 YOLO model on one image."
    )

    parser.add_argument(
        "image",
        type=Path,
        help="Input image path.",
    )

    parser.add_argument(
        "--model",
        type=Path,
        default=Path(
            "/home/uavteam6/EGB349_Project_eldrone/models/test1.pt"
        ),
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=Path("yolo_test_output.jpg"),
    )

    parser.add_argument(
        "--confidence",
        type=float,
        default=0.60,
    )

    return parser.parse_args()


def main():
    args = parse_arguments()

    if not args.image.exists():
        raise FileNotFoundError(
            f"Input image not found: {args.image}"
        )

    frame = cv2.imread(str(args.image))

    if frame is None:
        raise RuntimeError(
            f"OpenCV could not read: {args.image}"
        )

    detector = ObjectDetector(
        model_path=str(args.model),
        confidence=args.confidence,
        image_size=640,
        device="cpu",
    )

    visualiser = DetectionVisualiser()

    result = detector.infer(frame)[0]
    detections = visualiser.parse_detections(result)
    annotated = visualiser.draw(frame, detections)

    cv2.imwrite(str(args.output), annotated)

    print(f"Saved annotated image: {args.output.resolve()}")
    print(f"Detection count: {len(detections)}")

    for detection in detections:
        print(
            f'{detection["class_name"]}: '
            f'{detection["confidence"]:.2f}, '
            f'box={detection["box"]}, '
            f'centre={detection["centre"]}'
        )


if __name__ == "__main__":
    main()