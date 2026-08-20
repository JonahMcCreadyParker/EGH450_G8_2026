#!/usr/bin/env python3

import json
import time

import cv2
import depthai as dai
import rospy
from sensor_msgs.msg import CompressedImage, CameraInfo
from std_msgs.msg import String

# This is the code for backpack and person detection, it uses the models, parameters are set in the launch file

class DaiYoloPublisher:
    def __init__(self):
        self.blob = rospy.get_param("~blob_path")
        self.config_path = rospy.get_param("~config_path")

        self.conf = float(rospy.get_param("~confidence", 0.70))
        self.iou = float(rospy.get_param("~iou", 0.50))
        self.fps = float(rospy.get_param("~camera_fps", 15.0))
        self.jpeg_quality = int(rospy.get_param("~jpeg_quality", 85))

        self.raw_topic = rospy.get_param(
            "~raw_topic", "/depthai_node/image/compressed"
        )
        self.annotated_topic = rospy.get_param(
            "~annotated_topic", "/yolo/image/compressed"
        )
        self.detection_topic = rospy.get_param(
            "~detection_topic", "/yolo/detections"
        )
        self.camera_info_topic = rospy.get_param(
            "~camera_info_topic", "/depthai_node/camera/camera_info"
        )

        with open(self.config_path, "r") as f:
            self.config = json.load(f)

        self.labels = self.load_labels()
        self.width, self.height = self.load_input_size()

        self.raw_pub = rospy.Publisher(
            self.raw_topic, CompressedImage, queue_size=1
        )
        self.annotated_pub = rospy.Publisher(
            self.annotated_topic, CompressedImage, queue_size=1
        )
        self.detection_pub = rospy.Publisher(
            self.detection_topic, String, queue_size=10
        )
        self.camera_info_pub = rospy.Publisher(
            self.camera_info_topic, CameraInfo, queue_size=1
        )

        self.camera_info = None

        self.pipeline = self.create_pipeline()

        rospy.loginfo("OAK-D Myriad X YOLO publisher configured")
        rospy.loginfo("Blob: %s", self.blob)
        rospy.loginfo("Input: %dx%d", self.width, self.height)
        rospy.loginfo("Classes: %s", ", ".join(self.labels))
        rospy.loginfo("Confidence threshold: %.2f", self.conf)


    def load_labels(self):
        # New Luxonis format
        labels = self.config.get("mappings", {}).get("labels", [])
        if labels:
            return labels

        # Older Luxonis Hub format
        for head in self.config.get("model", {}).get("heads", []):
            labels = head.get("metadata", {}).get("classes", [])
            if labels:
                return labels

        raise ValueError("No detector labels found in model config")


    def load_input_size(self):
        # New Luxonis format: "416x416"
        size = self.config.get("nn_config", {}).get("input_size")
        if size:
            width, height = size.lower().split("x")
            return int(width), int(height)

        # Older Luxonis format: [N, C, H, W]
        inputs = self.config.get("model", {}).get("inputs", [])
        if inputs:
            shape = inputs[0].get("shape", [])
            if len(shape) == 4:
                return int(shape[3]), int(shape[2])

        raise ValueError("Could not determine model input size")


    def create_pipeline(self):
        pipeline = dai.Pipeline()

        camera = pipeline.create(dai.node.ColorCamera)
        camera.setResolution(
            dai.ColorCameraProperties.SensorResolution.THE_1080_P
        )
        camera.setPreviewSize(self.width, self.height)
        camera.setPreviewKeepAspectRatio(False)
        camera.setInterleaved(False)
        camera.setColorOrder(
            dai.ColorCameraProperties.ColorOrder.BGR
        )
        camera.setFps(self.fps)

        detector = pipeline.create(dai.node.YoloDetectionNetwork)
        detector.setBlobPath(self.blob)
        detector.setConfidenceThreshold(self.conf)
        detector.setNumClasses(len(self.labels))
        detector.setCoordinateSize(4)
        detector.setIouThreshold(self.iou)
        detector.setNumInferenceThreads(2)

        detector.input.setBlocking(False)
        detector.input.setQueueSize(1)

        camera.preview.link(detector.input)

        raw = pipeline.create(dai.node.XLinkOut)
        raw.setStreamName("raw")
        detector.passthrough.link(raw.input)

        detections = pipeline.create(dai.node.XLinkOut)
        detections.setStreamName("detections")
        detector.out.link(detections.input)

        return pipeline


    def setup_camera_info(self, device):
        calibration = device.readCalibration()

        try:
            camera_socket = dai.CameraBoardSocket.CAM_A
        except AttributeError:
            camera_socket = dai.CameraBoardSocket.RGB

        intrinsics = calibration.getCameraIntrinsics(
            camera_socket,
            640,
            480
        )

        distortion = calibration.getDistortionCoefficients(
            camera_socket
        )

        msg = CameraInfo()
        msg.width = 640
        msg.height = 480
        msg.distortion_model = "plumb_bob"
        msg.D = list(distortion)

        msg.K = [
            intrinsics[0][0], intrinsics[0][1], intrinsics[0][2],
            intrinsics[1][0], intrinsics[1][1], intrinsics[1][2],
            intrinsics[2][0], intrinsics[2][1], intrinsics[2][2]
        ]

        self.camera_info = msg


    def publish_image(self, publisher, frame, stamp):
        ok, encoded = cv2.imencode(
            ".jpg",
            frame,
            [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality],
        )

        if not ok:
            return

        msg = CompressedImage()
        msg.header.stamp = stamp
        msg.header.frame_id = "oak_rgb_camera"
        msg.format = "jpeg"
        msg.data = encoded.tobytes()

        publisher.publish(msg)


    def draw_detections(self, frame, detections):
        height, width = frame.shape[:2]
        results = []

        for detection in detections:
            x1 = int(detection.xmin * width)
            y1 = int(detection.ymin * height)
            x2 = int(detection.xmax * width)
            y2 = int(detection.ymax * height)

            class_id = int(detection.label)

            name = (
                self.labels[class_id]
                if 0 <= class_id < len(self.labels)
                else "class_{}".format(class_id)
            )

            confidence = float(detection.confidence)

            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2

            results.append(
                "{}:{:.2f}@({},{})".format(
                    name,
                    confidence,
                    cx,
                    cy
                )
            )

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                (255, 0, 0),
                2
            )

            cv2.circle(
                frame,
                (cx, cy),
                4,
                (0, 255, 255),
                -1
            )

            cv2.putText(
                frame,
                "{} {:.2f}".format(
                    name,
                    confidence
                ),
                (x1, max(y1 - 8, 20)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (255, 0, 0),
                2
            )

        return results


    def run(self):
        with dai.Device(self.pipeline) as device:
            self.setup_camera_info(device)

            frames = device.getOutputQueue(
                "raw", 1, False
            )

            detections = device.getOutputQueue(
                "detections", 1, False
            )

            rospy.loginfo(
                "OAK-D connected. YOLO inference running on Myriad X."
            )

            last_time = time.monotonic()
            shown_fps = 0.0

            while not rospy.is_shutdown():
                frame = frames.get().getCvFrame()
                detection_packet = detections.get()

                annotated = frame.copy()

                results = self.draw_detections(
                    annotated,
                    detection_packet.detections
                )

                now = time.monotonic()

                instant_fps = 1.0 / max(
                    now - last_time,
                    0.0001
                )

                last_time = now

                shown_fps = (
                    instant_fps
                    if shown_fps == 0
                    else 0.9 * shown_fps
                    + 0.1 * instant_fps
                )

                cv2.putText(
                    annotated,
                    "Detections: {} | FPS: {:.1f}".format(
                        len(results),
                        shown_fps
                    ),
                    (12, 28),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 255, 0),
                    2
                )

                stamp = rospy.Time.now()

                self.publish_image(
                    self.raw_pub,
                    frame,
                    stamp
                )

                self.publish_image(
                    self.annotated_pub,
                    annotated,
                    stamp
                )

                # Camera information for ArUco pose estimation
                self.camera_info.header.stamp = stamp
                self.camera_info.header.frame_id = "oak_rgb_camera"

                self.camera_info_pub.publish(
                    self.camera_info
                )

                text = "; ".join(results)

                self.detection_pub.publish(
                    text
                )

                if results:
                    rospy.loginfo_throttle(
                        1.0,
                        "Detections: %s",
                        text
                    )


def main():
    rospy.init_node("dai_yolo_publisher")
    DaiYoloPublisher().run()


if __name__ == "__main__":
    main()