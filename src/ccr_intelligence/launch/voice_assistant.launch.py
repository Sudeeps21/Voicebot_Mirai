from launch import LaunchDescription
from launch_ros.actions import Node
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration

def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument(
            'device',
            default_value='5',
            description='Audio device index for mic and speaker'
        ),
        Node(
            package='ccr_intelligence',
            executable='brain_node',
            name='brain_node',
            output='screen'
        ),
        Node(
            package='ccr_intelligence',
            executable='voice_command_node',
            name='voice_command_node',
            output='screen',
            parameters=[{
                'device': LaunchConfiguration('device')
            }]
        ),
        Node(
            package='ccr_intelligence',
            executable='speech_node',
            name='speech_node',
            output='screen',
            parameters=[{
                'device': LaunchConfiguration('device')
            }]
        ),
    ])
