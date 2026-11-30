import rclpy
from rclpy.node import Node

from aria_interfaces.msg import RobotStatus


class ARIAStatusNode(Node):

    def __init__(self):
        super().__init__('aria_status_node')

        self.publisher = self.create_publisher(
            RobotStatus,
            '/aria/status',
            10
        )

        self.timer = self.create_timer(1.0, self.publish_status)

        self.get_logger().info('ARIA Status Node started')

    def publish_status(self):

        msg = RobotStatus()

        msg.robot_name = 'ARIA'
        msg.operating_mode = 'IDLE'
        msg.current_action = 'NONE'

        msg.ai_ready = False
        msg.ai_processing = False

        msg.lidar_connected = False
        msg.camera_connected = False
        msg.imu_connected = False
        msg.audio_input_connected = False
        msg.audio_output_connected = False

        msg.emergency_stop = False

        self.publisher.publish(msg)


def main(args=None):

    rclpy.init(args=args)

    node = ARIAStatusNode()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
