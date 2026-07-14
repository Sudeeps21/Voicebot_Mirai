import os
from glob import glob
from setuptools import find_packages, setup

package_name = 'ccr_intelligence'

setup(
    name=package_name,
    version='0.0.1',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),
    ],
    install_requires=[
        'setuptools',
    ],
    zip_safe=True,
    maintainer='Sarat',
    maintainer_email='sarat@todo.todo',
    description='Human-like Socratic Mentor for CCR',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            'brain_node = ccr_intelligence.brain_node:main',
            'chat_node = ccr_intelligence.chat_node:main',
            'speech_node = ccr_intelligence.speech_node:main',
            'voice_command_node = ccr_intelligence.voice_command_node:main',
            'push_to_talk_node = ccr_intelligence.push_to_talk_node:main',
        ],
    },
)
