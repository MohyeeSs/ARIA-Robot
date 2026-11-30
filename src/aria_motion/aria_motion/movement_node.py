
import rclpy
from rclpy.node import Node
from std_msgs.msg import Int32MultiArray, Empty, String


class MovementNode(Node):

    def __init__(self):
        super().__init__('movement_node')

        self.declare_parameter('dry_run', True)
        self.dry_run = self.get_parameter('dry_run').value
        self.servo = None

        if not self.dry_run:
            from . import ServoControl
            self.servo = ServoControl

        self.status_pub = self.create_publisher(
            String, '/motion/status', 10
        )

        self.servo_sub = self.create_subscription(
            Int32MultiArray, '/motion/servo',
            self.move_servo, 10
        )

        self.servos_sub = self.create_subscription(
            Int32MultiArray, '/motion/servos',
            self.move_servos, 10
        )

        self.group_sub = self.create_subscription(
            Int32MultiArray, '/motion/action_group',
            self.run_group, 10
        )

        self.speed_sub = self.create_subscription(
            Int32MultiArray, '/motion/speed',
            self.set_speed, 10
        )

        self.stop_sub = self.create_subscription(
            Empty, '/motion/stop',
            self.stop_group, 10
        )

        self.report('ARIA movement node started')
        self.report(f'Dry run: {self.dry_run}')

    def report(self, text, error=False):
        msg = String()
        msg.data = text
        self.status_pub.publish(msg)

        if error:
            self.get_logger().error(text)
        else:
            self.get_logger().info(text)

    def execute(self, function_name, args, description):
        if self.dry_run:
            self.report(f'DRY RUN: {description}')
            return

        try:
            function = getattr(self.servo, function_name)
            function(*args)
            self.report(f'Command sent: {description}')

        except Exception as error:
            self.report(f'Movement failed: {error}', True)

    def move_servo(self, msg):
        if len(msg.data) != 3:
            self.report(
                'Expected [servo_id, position, duration]', True
            )
            return

        servo_id, position, duration = msg.data

        if not (
            1 <= servo_id <= 253
            and 0 <= position <= 1000
            and 1 <= duration <= 30000
        ):
            self.report('Invalid servo parameters', True)
            return

        self.execute(
            'setBusServoMove',
            (servo_id, position, duration),
            f'Servo {servo_id}: position={position}, '
            f'duration={duration}ms'
        )

    def move_servos(self, msg):
        data = list(msg.data)

        if len(data) < 3 or (len(data) - 1) % 2 != 0:
            self.report(
                'Expected [duration, id1, pos1, id2, pos2, ...]',
                True
            )
            return

        duration = data[0]
        servos = data[1:]
        count = len(servos) // 2

        ids = servos[::2]
        positions = servos[1::2]

        if not 1 <= duration <= 30000:
            self.report('Invalid movement duration', True)
            return

        if not 1 <= count <= 32:
            self.report('Invalid servo count', True)
            return

        if len(set(ids)) != count:
            self.report('Duplicate servo IDs', True)
            return

        if any(not 1 <= sid <= 253 for sid in ids):
            self.report('Invalid servo ID', True)
            return

        if any(not 0 <= pos <= 1000 for pos in positions):
            self.report('Invalid servo position', True)
            return

        self.execute(
            'setBusServoMoveByArray',
            (servos, count, duration),
            f'Moving {count} servos in {duration}ms'
        )

    def run_group(self, msg):
        if len(msg.data) != 2:
            self.report(
                'Expected [group_id, repeat_count]', True
            )
            return

        group_id, count = msg.data

        if not (
            0 <= group_id <= 255
            and 1 <= count <= 65535
        ):
            self.report('Invalid action group parameters', True)
            return

        self.execute(
            'setGroupRun',
            (group_id, count),
            f'Running action group {group_id}, '
            f'repetitions={count}'
        )

    def set_speed(self, msg):
        if len(msg.data) != 2:
            self.report(
                'Expected [group_id, speed]', True
            )
            return

        group_id, speed = msg.data

        if not (
            0 <= group_id <= 255
            and 1 <= speed <= 100
        ):
            self.report('Invalid speed parameters', True)
            return

        self.execute(
            'setGroupSpeed',
            (group_id, speed),
            f'Action group {group_id}: speed={speed}'
        )

    def stop_group(self, msg):
        self.execute(
            'setGroupStop',
            (),
            'Stopping action group'
        )

    def destroy_node(self):
        if self.servo is not None:
            try:
                self.servo.setGroupStop()
            except Exception as error:
                self.get_logger().error(str(error))
            finally:
                self.servo.serialHandle.close()

        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = None

    try:
        node = MovementNode()
        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:
        if node is not None:
            node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
