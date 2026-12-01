from setuptools import setup, find_packages
from glob import glob

package_name = "aria_perception"

setup(
    name=package_name,
    version="0.0.1",
    packages=find_packages(),
    data_files=[
        (
            "share/ament_index/resource_index/packages",
            ["resource/" + package_name]
        ),
        (
            "share/" + package_name,
            ["package.xml"]
        ),
        (
            "share/" + package_name + "/config",
            glob("config/*.yaml")
        ),
        (
            "share/" + package_name + "/launch",
            glob("launch/*.launch.py")
        )
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="ARIA",
    maintainer_email="aria@example.com",
    description="ARIA distributed camera perception",
    license="Apache-2.0",
    entry_points={
        "console_scripts": [
            "camera_node = aria_perception.camera_node:main"
        ]
    }
)
