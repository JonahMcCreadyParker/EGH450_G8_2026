#!/usr/bin/env python3

import rospy

from egb349_group8_vision.yolo_detector import YoloDetector


def main() -> None:
    rospy.init_node(
        "egh450_yolo_detector",
        anonymous=False,
    )

    try:
        detector = YoloDetector()
    except Exception as error:
        rospy.logfatal(
            "Failed to initialise YOLO detector: %s",
            error,
        )
        return

    rospy.on_shutdown(detector.shutdown)
    rospy.spin()


if __name__ == "__main__":
    main()