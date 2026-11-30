kfrom setuptools import find_packages, setup

package_name = 'aria_audio'

setup(
    name=package_name,
    version='0.0.1',
    packages=find_packages(exclude=['test']),
    data_files=[
        (
            'share/ament_index/resource_index/packages',
            ['resource/' + package_name]
        ),
        (
            'share/' + package_name,
            ['package.xml']
        ),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='besho',
    maintainer_email='besho@example.com',
    description='ARIA offline audio recognition',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            'microphone_node = aria_audio.microphone_node:main',
        ],
    },
)
