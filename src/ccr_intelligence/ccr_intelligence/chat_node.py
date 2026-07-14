#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from std_msgs.msg import String

class ChatNode(Node):
    def __init__(self):
        super().__init__('chat_node')
        self.pub = self.create_publisher(String, '/user_query', 10)
        self.sub = self.create_subscription(String, '/robot_speech', self.callback, 10)
        self.get_logger().info("💬 CHAT MODE READY")
        self.get_logger().info("Type your question and press ENTER (Ctrl+C to quit)")

    def run(self):
        while rclpy.ok():
            try:
                question = input("\n👉 You: ").strip()
                if not question:
                    continue
                
                msg = String()
                msg.data = question
                self.pub.publish(msg)
                print(f"✅ Sent to Brain")
                
            except EOFError:
                break
            except KeyboardInterrupt:
                break

    def callback(self, msg):
        response = msg.data.strip()
        if response:
            print(f"\n🤖 Bot: {response}\n")
            print(f"👉 You: ", end="", flush=True)

import threading

def main(args=None):
    rclpy.init(args=args)
    node = ChatNode()
    
    # Spin in a separate thread so callbacks (replies) can be processed
    # while the main thread waits for user input.
    spinner_thread = threading.Thread(target=rclpy.spin, args=(node,), daemon=True)
    spinner_thread.start()
    
    try:
        node.run()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
        spinner_thread.join(timeout=1.0)

if __name__ == '__main__':
    main()
