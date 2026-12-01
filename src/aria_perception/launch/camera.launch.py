import os

from launch import LaunchDescription
from launch_ros.actions import Node

from ament_index_python.packages import (
    get_package_share_directory
)


def generate_launch_description():
    package_dir = get_package_share_directory(
        "aria_perception"
    )

    config = os.path.join(
        package_dir,
        "config",
        "camera.yaml"
    )

    return LaunchDescription([
        Node(
            package="aria_perception",
            executable="camera_node",
            name="camera_node",
            parameters=[config],
            output="screen"
        )
    ])
