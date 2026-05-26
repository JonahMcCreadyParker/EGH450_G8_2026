#!/usr/bin/env python3

from threading import Lock

import cv2
import numpy as np
import rospy
from sensor_msgs.msg import CompressedImage
from std_msgs.msg import String

from egb349_group8_vision.detector import ObjectDetector
from egb349_group8_vision.visualiser import DetectionVisualiser


class YoloDetector:
    """ROS interface for the EGH450 object detector."""

    DEFAULT_INPUT_TOPIC = "/depthai_node/image/compressed"
    DEFAULT_OUTPUT_TOPIC = "/yolo/image/compressed"
    DEFAULT_DETECTION_TOPIC = "/yolo/detections"

    def __init__(self) -> None:
        self.lock = Lock()
        self.frame_count = 0

        model_path = rospy.get_param(
            "~model_path",
            (
                "/home/uavteam6/EGB349_Project_eldrone/models/"
                "yolo11n_sar_416_no_nms.torchscript"
            ),
        )

        confidence = float(
            rospy.get_param("~confidence", 0.60)
        )

        iou = float(
            rospy.get_param("~iou", 0.50)
        )

        image_size = int(
            rospy.get_param("~image_size", 640)
        )

        device = str(
            rospy.get_param("~device", "cpu")
        )

        self.process_every_n_frames = max(
            1,
            int(
                rospy.get_param(
                    "~process_every_n_frames",
                    1,
                )
            ),
        )

        input_topic = rospy.get_param(
            "~input_topic",
            self.DEFAULT_INPUT_TOPIC,
        )

        output_topic = rospy.get_param(
            "~output_topic",
            self.DEFAULT_OUTPUT_TOPIC,
        )

        detection_topic = rospy.get_param(
            "~detection_topic",
            self.DEFAULT_DETECTION_TOPIC,
        )

        rospy.loginfo(
            "Loading YOLO model from %s",
            model_path,
        )

        self.detector = ObjectDetector(
            model_path=model_path,
            confidence=confidence,
            iou=iou,
            image_size=image_size,
            device=device,
        )

        self.visualiser = DetectionVisualiser()

        self.image_publisher = rospy.Publisher(
            output_topic,
            CompressedImage,
            queue_size=1,
        )

        self.detection_publisher = rospy.Publisher(
            detection_topic,
            String,
            queue_size=10,
        )

        self.image_subscriber = rospy.Subscriber(
            input_topic,
            CompressedImage,
            self.image_callback,
            queue_size=1,
            buff_size=2**24,
        )

        rospy.loginfo(
            "YOLO subscribed to %s",
            input_topic,
        )

        rospy.loginfo(
            "Annotated output: %s",
            output_topic,
        )

    def image_callback(
        self,
        message: CompressedImage,
    ) -> None:
        """Decode, process and republish one compressed camera frame."""
        self.frame_count += 1

        if (
            self.frame_count
            % self.process_every_n_frames
            != 0
        ):
            return

        # Drop incoming frames while the previous frame is still processing.
        if not self.lock.acquire(blocking=False):
            return

        try:
            frame = self.decode_compressed_image(message)

            results = self.detector.infer(frame)
            result = results[0]

            detections = (
                self.visualiser.parse_detections(result)
            )

            annotated = self.visualiser.draw(
                frame,
                detections,
            )

            self.publish_detections(detections)

            self.publish_image(
                annotated,
                message.header,
            )

        except Exception as error:
            rospy.logerr_throttle(
                2.0,
                "YOLO callback failed: %s",
                error,
            )

        finally:
            self.lock.release()

    @staticmethod
    def decode_compressed_image(
        message: CompressedImage,
    ):
        """Decode a ROS compressed-image message without cv_bridge."""
        image_buffer = np.frombuffer(
            message.data,
            dtype=np.uint8,
        )

        frame = cv2.imdecode(
            image_buffer,
            cv2.IMREAD_COLOR,
        )

        if frame is None:
            raise RuntimeError(
                "OpenCV could not decode the compressed image."
            )

        return frame

    def publish_detections(
        self,
        detections,
    ) -> None:
        """Publish a simple text summary of the current detections."""
        if not detections:
            return

        output = []

        for detection in detections:
            centre_x, centre_y = detection["centre"]

            output.append(
                f'{detection["class_name"]}:'
                f'{detection["confidence"]:.2f}'
                f'@({centre_x},{centre_y})'
            )

        text = "; ".join(output)

        self.detection_publisher.publish(
            String(data=text)
        )

        rospy.loginfo_throttle(
            1.0,
            "Detections: %s",
            text,
        )

    def publish_image(
        self,
        frame,
        source_header,
    ) -> None:
        """Encode and publish the annotated frame without cv_bridge."""
        success, encoded_image = cv2.imencode(
            ".jpg",
            frame,
            [
                int(cv2.IMWRITE_JPEG_QUALITY),
                85,
            ],
        )

        if not success:
            raise RuntimeError(
                "OpenCV could not encode the annotated image."
            )

        output_message = CompressedImage()
        output_message.header = source_header
        output_message.format = "jpeg"
        output_message.data = encoded_image.tobytes()

        self.image_publisher.publish(
            output_message
        )

    def shutdown(self) -> None:
        rospy.loginfo(
            "YOLO detector shutting down."
        )