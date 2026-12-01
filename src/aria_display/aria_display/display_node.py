
import sys
import math
import time
from pathlib import Path

import rclpy

from rclpy.node import Node
from rclpy.qos import (
    QoSProfile,
    ReliabilityPolicy,
    DurabilityPolicy
)
from rosidl_runtime_py.utilities import get_message
from std_msgs.msg import String

from PyQt6.QtWidgets import QApplication

from .animations import EXPRESSIONS
from .interface import AriaInterface


class DisplayNode(Node):

    def __init__(self):

        super().__init__("display_node")

        self.topics = {}
        self.subscriptions_map = {}
        self.topic_errors = {}

        self.voice_status = "WAITING"
        self.motion_status = "WAITING"
        self.ai_status = "WAITING"

        self.command = ""
        self.transcript = ""

        self.command_time = -100
        self.started = time.monotonic()

        self.expression = "idle"
        self.expression_until = 0

        self.mode = "face"
        self.animation_request = None

        self.battery_percentage = None
        self.battery_voltage = None
        self.charging = False

        self.declare_parameter(
            "animation_directory",
            str(
                Path.home() /
                "aria_ws/src/aria_display/assets/animations"
            )
        )

        self.declare_parameter(
            "subscribe_high_bandwidth",
            False
        )

        self.declare_parameter(
            "low_battery_threshold",
            15.0
        )

        self.animation_directory = Path(
            self.get_parameter(
                "animation_directory"
            ).value
        ).resolve()

        self.qos = QoSProfile(
            depth=1,
            reliability=ReliabilityPolicy.BEST_EFFORT,
            durability=DurabilityPolicy.VOLATILE
        )

        self.controls = {
            "/display/expression":
                self.expression_callback,
            "/display/animation":
                self.animation_callback,
            "/display/mode":
                self.mode_callback
        }

        for topic, callback in self.controls.items():

            self.create_subscription(
                String, topic, callback, 10
            )

        self.create_timer(
            2.0, self.discover_topics
        )

        self.get_logger().info(
            "ARIA yellow display initialized"
        )

    def discover_topics(self):

        discovered = dict(
            self.get_topic_names_and_types()
        )

        heavy_types = {
            "sensor_msgs/msg/Image",
            "sensor_msgs/msg/CompressedImage",
            "sensor_msgs/msg/PointCloud2",
            "nav_msgs/msg/OccupancyGrid"
        }

        allow_heavy = self.get_parameter(
            "subscribe_high_bandwidth"
        ).value

        for topic, types in discovered.items():

            if topic in self.controls:
                continue

            if len(types) != 1:
                self.topic_errors[topic] = (
                    "Multiple message types"
                )
                continue

            message_type = types[0]

            publishers = self.count_publishers(topic)

            if topic not in self.topics:

                self.topics[topic] = {
                    "type": message_type,
                    "value": "Waiting for data",
                    "count": 0,
                    "updated": 0.0,
                    "summary_time": 0.0,
                    "publishers": publishers
                }

            info = self.topics[topic]
            info["publishers"] = publishers

            if topic in self.subscriptions_map:
                continue

            if message_type in heavy_types and not allow_heavy:

                info["value"] = (
                    "High bandwidth | metadata only"
                )

                continue

            if publishers == 0:
                continue

            try:

                cls = get_message(message_type)

                subscription = self.create_subscription(
                    cls,
                    topic,
                    lambda msg, name=topic:
                        self.topic_callback(name, msg),
                    self.qos
                )

                self.subscriptions_map[topic] = subscription

                self.topic_errors.pop(topic, None)

            except Exception as error:

                self.topic_errors[topic] = str(error)
                info["value"] = "Unsupported message"

        for topic, info in self.topics.items():

            if topic not in discovered:
                info["publishers"] = 0

    def summarize(self, msg):

        if hasattr(msg, "ranges"):

            valid = [
                x for x in msg.ranges
                if math.isfinite(x)
                and msg.range_min <= x <= msg.range_max
            ]

            if valid:

                return (
                    f"{len(msg.ranges)} points | "
                    f"Nearest {min(valid):.2f} m"
                )

            return "No valid ranges"

        if hasattr(msg, "voltage"):

            return f"{msg.voltage:.2f} V"

        if hasattr(msg, "width") and hasattr(msg, "height"):

            return f"{msg.width} x {msg.height}"

        if hasattr(msg, "data"):

            data = msg.data

            if isinstance(data, str):
                return data[:180]

            if isinstance(data, (int, float, bool)):
                return str(data)

            try:
                return str(list(data[:12]))
            except (TypeError, IndexError):
                return type(data).__name__

        if hasattr(msg, "get_fields_and_field_types"):

            values = []

            for field in msg.get_fields_and_field_types():

                value = getattr(msg, field)

                if isinstance(value, (str, int, float, bool)):
                    values.append(f"{field}: {value}")

                if len(values) >= 4:
                    break

            if values:
                return " | ".join(values)[:180]

        return type(msg).__name__

    def topic_callback(self, topic, msg):

        now = time.monotonic()
        info = self.topics[topic]

        info["count"] += 1
        info["updated"] = now

        if now - info["summary_time"] >= 0.2:

            info["value"] = self.summarize(msg)
            info["summary_time"] = now

        if topic == "/voice/status":

            self.voice_status = msg.data.upper()

        elif topic == "/voice/command":

            self.command = msg.data
            self.command_time = now

        elif topic == "/voice/transcript":

            self.transcript = msg.data

        elif topic == "/ai/status":

            self.ai_status = msg.data

        elif topic == "/motion/status":

            self.motion_status = msg.data

        elif topic == "/motion/action_group":

            self.motion_status = (
                f"REQUESTED: {list(msg.data)}"
            )

        elif topic == "/motion/stop":

            self.motion_status = "STOP REQUESTED"

        elif topic == "/battery_state":

            percentage = getattr(
                msg, "percentage", math.nan
            )

            if math.isfinite(percentage) and 0 <= percentage <= 1:

                self.battery_percentage = percentage * 100

            voltage = getattr(
                msg, "voltage", math.nan
            )

            if math.isfinite(voltage):
                self.battery_voltage = voltage

            self.charging = (
                getattr(msg, "power_supply_status", 0) == 1
            )

    def expression_callback(self, msg):

        expression = msg.data.strip().lower()

        if expression in EXPRESSIONS:

            self.expression = expression
            self.expression_until = time.monotonic() + 8

        else:

            self.get_logger().warning(
                f"Unknown expression: {expression}"
            )

    def mode_callback(self, msg):

        mode = msg.data.strip().lower()

        if mode in (
            "face", "voice", "system", "topics"
        ):

            self.mode = mode

    def animation_callback(self, msg):

        name = msg.data.strip()

        if name in EXPRESSIONS:

            self.expression_callback(msg)
            return

        if not name.endswith(".gif"):
            name += ".gif"

        path = (
            self.animation_directory / name
        ).resolve()

        if (
            path.is_relative_to(self.animation_directory)
            and path.is_file()
        ):

            self.animation_request = path

        else:

            self.get_logger().warning(
                f"Animation not found: {name}"
            )

    def get_state(self):

        now = time.monotonic()

        if now - self.started < 2.5:
            return "startup"

        statuses = (
            self.voice_status + " " +
            self.motion_status + " " +
            self.ai_status
        ).upper()

        if "ERROR" in statuses:
            return "error"

        if "STOP" in self.motion_status.upper():
            return "stop"

        if self.battery_percentage is not None:

            threshold = self.get_parameter(
                "low_battery_threshold"
            ).value

            if self.battery_percentage <= threshold:
                return "low_battery"

        if self.voice_status == "SPEAKING":
            return "speaking"

        if self.voice_status in (
            "ACTIVE", "LISTENING"
        ):
            return "listening"

        if now < self.expression_until:
            return self.expression

        if now - self.command_time < 3:
            return "confirmation"

        if "MOVING" in self.motion_status.upper():
            return "moving"

        if self.charging:
            return "charging"

        return "idle"


def main(args=None):

    rclpy.init(args=args)

    app = QApplication(sys.argv)
    node = DisplayNode()

    window = AriaInterface(node)
    window.showFullScreen()

    try:

        app.exec()

    except KeyboardInterrupt:

        pass

    finally:

        node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
