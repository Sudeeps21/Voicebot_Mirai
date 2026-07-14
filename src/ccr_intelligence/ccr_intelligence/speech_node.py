#!/usr/bin/env python3
import os
import time
import uuid
import queue
import threading
import asyncio
import tempfile

import rclpy
from rclpy.node import Node
from std_msgs.msg import String, Bool

import edge_tts
import pygame


class NeuralSpeechNode(Node):
    def __init__(self):
        super().__init__('speech_node')

        self.declare_parameter('voice', 'en-US-ChristopherNeural')
        self.declare_parameter('rate', '+0%')
        self.declare_parameter('volume', '+0%')
        self.declare_parameter('device', -1)

        self.voice = str(self.get_parameter('voice').value)
        self.rate = str(self.get_parameter('rate').value)
        self.volume = str(self.get_parameter('volume').value)
        self.device_id = self.get_parameter('device').value

        self.sub = self.create_subscription(String, 'robot_speech', self.cb, 10)

        # speaking flag publisher (consistent topic name)
        self.speaking_pub = self.create_publisher(Bool, 'ccr/speaking', 10)

        if self.device_id != -1:
            try:
                import sounddevice as sd
                device_info = sd.query_devices(self.device_id)
                device_name = device_info['name']
                os.environ['SDL_AUDIO_DEVICE_NAME'] = device_name
                if 'pipewire' not in device_name.lower() and 'default' not in device_name.lower():
                    os.environ['AUDIODEV'] = f"hw:{self.device_id}"
                self.get_logger().info(f"Configuring audio output device: {device_name}")
            except Exception as e:
                self.get_logger().warn(f"Failed to query device {self.device_id} for pygame: {e}")

        try:
            pygame.mixer.init()
        except pygame.error as e:
            self.get_logger().error(f"Pygame mixer init failed with custom device: {e}. Retrying with default device...")
            if 'SDL_AUDIO_DEVICE_NAME' in os.environ:
                del os.environ['SDL_AUDIO_DEVICE_NAME']
            if 'AUDIODEV' in os.environ:
                del os.environ['AUDIODEV']
            try:
                pygame.mixer.init()
                self.get_logger().info("Successfully initialized pygame mixer with default device.")
            except pygame.error as default_err:
                self.get_logger().error(f"Pygame mixer init failed completely: {default_err}")
                raise default_err

        self.q = queue.Queue(maxsize=10)
        self.worker = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker.start()

        self.get_logger().info("--- HUMAN NEURAL SPEECH ACTIVE ---")
        self.get_logger().info(f"Voice: {self.voice}, rate: {self.rate}, volume: {self.volume}")

        # Publish initial state
        self.speaking_pub.publish(Bool(data=False))

    def cb(self, msg: String):
        text = (msg.data or "").strip()
        if not text:
            return
        if self.q.full():
            self.get_logger().warn("Speech queue full, dropping message.")
            return
        self.q.put(text)

    def _worker_loop(self):
        while rclpy.ok():
            try:
                text = self.q.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                self.get_logger().info(f"🗣️ SPEAKING: {text}")
                self._speak_blocking(text)
            except Exception as e:
                try:
                    self.get_logger().error(f"TTS worker error: {e}")
                except Exception:
                    pass
            self.q.task_done()

    def _speak_blocking(self, text: str):
        tmpdir = tempfile.gettempdir()
        filename = os.path.join(tmpdir, f"ccr_speech_{uuid.uuid4().hex}.mp3")

        async def _gen():
            communicate = edge_tts.Communicate(
                text=text, voice=self.voice, rate=self.rate, volume=self.volume
            )
            await communicate.save(filename)

        # Speaking TRUE (block mic immediately)
        self.speaking_pub.publish(Bool(data=True))

        try:
            asyncio.run(_gen())

            pygame.mixer.music.load(filename)
            pygame.mixer.music.play()

            while pygame.mixer.music.get_busy():
                time.sleep(0.05)

            pygame.mixer.music.stop()
            pygame.mixer.music.unload()

        finally:
            # ALWAYS release mic + cleanup
            self.speaking_pub.publish(Bool(data=False))
            try:
                if os.path.exists(filename):
                    os.remove(filename)
            except OSError:
                pass


def main(args=None):
    rclpy.init(args=args)
    node = NeuralSpeechNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
