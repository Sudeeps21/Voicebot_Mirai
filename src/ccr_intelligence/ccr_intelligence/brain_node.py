#!/usr/bin/env python3
import os
import threading
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from groq import Groq

class BrainNode(Node):
    def __init__(self):
        super().__init__('brain_node')

        self.api_key = os.environ.get("GROQ_API_KEY", "").strip()
        self.client = Groq(api_key=self.api_key) if self.api_key else None

        # Topics (consistent with other nodes)
        self.sub = self.create_subscription(
            String,
            'user_query',
            self.callback,
            10
        )

        self.pub = self.create_publisher(
            String,
            'robot_speech',
            10
        )

        if not self.api_key:
            self.get_logger().error("GROQ_API_KEY NOT SET. Brain will respond with an error message until set.")
        else:
            self.get_logger().info("GROQ_API_KEY detected. Brain ready.")

        self.get_logger().info("=== SIMPLE BRAIN ONLINE ===")

    def _publish(self, text: str):
        out = String()
        out.data = text
        self.pub.publish(out)

    def callback(self, msg: String):
        question = (msg.data or "").strip()
        if not question:
            return

        self.get_logger().info(f"QUESTION RECEIVED: {question}")

        # If key missing, speak the issue
        if not self.client:
            self._publish("Groq API key is not set. Please set GROQ_API_KEY and try again.")
            return

        # Run the blocking API call in a separate thread to avoid blocking ROS callbacks
        threading.Thread(target=self._process_llm, args=(question,), daemon=True).start()

    def _process_llm(self, question: str):
        try:
            response = self.client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=[
                    {"role": "system", "content": "You are a helpful robot assistant. You must answer in 1 or 2 short sentences. Do not use markdown formatting. Be direct and concise."},
                    {"role": "user", "content": question}
                ],
                max_tokens=250,
                temperature=0.7
            )

            answer = (response.choices[0].message.content or "").strip()
            if not answer:
                answer = "I couldn't generate a response."

            self._publish(answer)
            self.get_logger().info(f"ANSWER PUBLISHED: {answer}")

        except Exception as e:
            self.get_logger().error(f"ERROR: {e}")
            self._publish("Sorry, I had a problem connecting to the brain service.")


def main(args=None):
    rclpy.init(args=args)
    node = None
    try:
        node = BrainNode()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f"Error starting BrainNode: {e}")
    finally:
        if node:
            node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
