import json
import math

import rclpy
from rclpy.node import Node

from std_msgs.msg import String, Int32, Float32, Bool
from geometry_msgs.msg import PointStamped

from vision_msgs.msg import (
    Detection3D,
    Detection3DArray,
    ObjectHypothesisWithPose
)

from .camera_client import CameraClient


class CameraNode(Node):

    def __init__(self):
        super().__init__("camera_node")

        self.declare_parameter(
            "jetson_host", "192.168.2.2"
        )

        self.declare_parameter("jetson_port", 9000)
        self.declare_parameter("publish_rate", 5.0)
        self.declare_parameter(
            "frame_id", "camera_color_optical_frame"
        )

        self.declare_parameter("target_label", "person")

        host = self.get_parameter(
            "jetson_host"
        ).value

        port = self.get_parameter(
            "jetson_port"
        ).value

        rate = self.get_parameter(
            "publish_rate"
        ).value

        self.frame_id = self.get_parameter(
            "frame_id"
        ).value

        self.objects_pub = self.create_publisher(
            Detection3DArray, "/camera/objects", 10
        )

        self.nearest_pub = self.create_publisher(
            Detection3DArray,
            "/camera/nearest_object", 10
        )

        self.tracked_pub = self.create_publisher(
            String, "/camera/tracked_objects", 10
        )

        self.people_pub = self.create_publisher(
            String, "/camera/people", 10
        )

        self.count_pub = self.create_publisher(
            Int32, "/camera/object_count", 10
        )

        self.people_count_pub = self.create_publisher(
            Int32, "/camera/people_count", 10
        )

        self.scene_pub = self.create_publisher(
            String, "/camera/scene", 10
        )

        self.obstacles_pub = self.create_publisher(
            String, "/camera/obstacles", 10
        )

        self.obstacle_detected_pub = (
            self.create_publisher(
                Bool, "/camera/obstacle_detected", 10
            )
        )

        self.obstacle_distance_pub = (
            self.create_publisher(
                Float32, "/camera/obstacle_distance", 10
            )
        )

        self.target_pub = self.create_publisher(
            PointStamped, "/camera/target", 10
        )

        self.fps_pub = self.create_publisher(
            Float32, "/camera/fps", 10
        )

        self.status_pub = self.create_publisher(
            String, "/camera/status", 10
        )

        self.raw_pub = self.create_publisher(
            String, "/camera/raw_data", 10
        )

        self.client = CameraClient(host, port)
        self.client.start()

        self.last_status = None

        self.timer = self.create_timer(
            1.0 / max(0.1, rate),
            self.publish_data
        )

        self.get_logger().info(
            f"Connecting to Jetson at {host}:{port}"
        )

    def publish_json(self, publisher, data):
        publisher.publish(
            String(data=json.dumps(data))
        )

    def publish_status(self, status):
        self.status_pub.publish(
            String(data=status)
        )

        if status != self.last_status:
            self.get_logger().info(
                f"Camera status: {status}"
            )

            self.last_status = status

    def create_detection_array(self):
        message = Detection3DArray()

        message.header.stamp = (
            self.get_clock().now().to_msg()
        )

        message.header.frame_id = self.frame_id

        return message

    def valid_position(self, obj):
        if not obj.get("depth_valid", False):
            return False

        position = obj.get("position", {})

        try:
            values = [
                float(position[axis])
                for axis in ("x", "y", "z")
            ]

            return (
                all(math.isfinite(v) for v in values)
                and values[2] > 0.0
            )

        except (KeyError, ValueError, TypeError):
            return False

    def convert_detection(self, obj, header):
        detection = Detection3D()
        detection.header = header
        detection.id = str(obj.get("id", ""))

        position = obj["position"]

        x = float(position["x"])
        y = float(position["y"])
        z = float(position["z"])

        result = ObjectHypothesisWithPose()

        result.hypothesis.class_id = str(
            obj.get("label", "unknown")
        )

        result.hypothesis.score = float(
            obj.get("confidence", 0.0)
        )

        result.pose.pose.position.x = x
        result.pose.pose.position.y = y
        result.pose.pose.position.z = z
        result.pose.pose.orientation.w = 1.0

        detection.results.append(result)

        detection.bbox.center.position.x = x
        detection.bbox.center.position.y = y
        detection.bbox.center.position.z = z
        detection.bbox.center.orientation.w = 1.0

        # Physical dimensions are not measured yet.
        detection.bbox.size.x = 0.0
        detection.bbox.size.y = 0.0
        detection.bbox.size.z = 0.0

        return detection

    def publish_data(self):
        data = self.client.get_latest()

        status = (
            data.get("status", "OFFLINE")
            if data else "DISCONNECTED"
        )

        self.publish_status(status)

        if status != "ONLINE":
            data = {
                "status": status,
                "objects": [],
                "scene": {},
                "obstacles": {},
                "fps": 0.0
            }

        objects = data.get("objects", [])

        valid_objects = [
            obj for obj in objects
            if self.valid_position(obj)
        ]

        people = [
            obj for obj in objects
            if obj.get("label") == "person"
        ]

        self.publish_json(self.raw_pub, data)
        self.publish_json(self.tracked_pub, objects)
        self.publish_json(self.people_pub, people)

        self.publish_json(
            self.scene_pub, data.get("scene", {})
        )

        self.count_pub.publish(
            Int32(data=len(objects))
        )

        self.people_count_pub.publish(
            Int32(data=len(people))
        )

        self.fps_pub.publish(
            Float32(data=float(data.get("fps", 0.0)))
        )

        detections = self.create_detection_array()

        for obj in valid_objects:
            detections.detections.append(
                self.convert_detection(
                    obj, detections.header
                )
            )

        self.objects_pub.publish(detections)

        nearest_message = self.create_detection_array()

        if valid_objects:
            nearest = min(
                valid_objects,
                key=lambda obj: math.hypot(
                    obj["position"]["x"],
                    obj["position"]["y"],
                    obj["position"]["z"]
                )
            )

            nearest_message.detections.append(
                self.convert_detection(
                    nearest,
                    nearest_message.header
                )
            )

        self.nearest_pub.publish(nearest_message)

        self.publish_obstacles(
            data.get("obstacles", {})
        )

        self.publish_target(valid_objects)

    def publish_obstacles(self, obstacles):
        self.publish_json(
            self.obstacles_pub, obstacles
        )

        distances = []
        blocked = False

        unknown = not all(
            region in obstacles
            for region in ("left", "center", "right")
        )

        for region in obstacles.values():
            status = region.get("status", "unknown")
            distance = region.get("distance")

            if status == "blocked":
                blocked = True

            if status not in ("clear", "blocked"):
                unknown = True

            if distance is not None:
                value = float(distance)

                if math.isfinite(value) and value > 0:
                    distances.append(value)

        # Conservative: unknown is not treated as clear.
        self.obstacle_detected_pub.publish(
            Bool(data=blocked or unknown)
        )

        self.obstacle_distance_pub.publish(
            Float32(
                data=min(distances)
                if distances else float("nan")
            )
        )

    def publish_target(self, objects):
        label = self.get_parameter(
            "target_label"
        ).value.lower()

        targets = [
            obj for obj in objects
            if obj.get("label", "").lower() == label
        ]

        if not targets:
            return

        target = min(
            targets,
            key=lambda obj: math.hypot(
                obj["position"]["x"],
                obj["position"]["y"],
                obj["position"]["z"]
            )
        )

        point = PointStamped()

        point.header.stamp = (
            self.get_clock().now().to_msg()
        )

        point.header.frame_id = self.frame_id

        point.point.x = target["position"]["x"]
        point.point.y = target["position"]["y"]
        point.point.z = target["position"]["z"]

        self.target_pub.publish(point)

    def destroy_node(self):
        self.client.stop()
        return super().destroy_node()


def main(args=None):
    rclpy.init(args=args)

    node = CameraNode()

    try:
        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:
        node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
