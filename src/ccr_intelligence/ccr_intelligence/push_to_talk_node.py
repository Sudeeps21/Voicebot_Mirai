#!/usr/bin/env python3
import os
import json
import queue
import sys
import wave
import tempfile

import sounddevice as sd
from groq import Groq

import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class PushToTalkNode(Node):
    def __init__(self):
        super().__init__('push_to_talk_node')

        # -------- CONFIG --------
        self.sample_rate = 16000

        # -------- ROS --------
        self.pub = self.create_publisher(String, '/user_query', 10)

        # -------- GROQ --------
        self.api_key = os.environ.get("GROQ_API_KEY", "").strip()
        if not self.api_key:
            self.get_logger().error("GROQ_API_KEY environment variable is not set! Transcriptions will fail.")
        self.client = Groq(api_key=self.api_key) if self.api_key else None

        self.get_logger().info("🎤 PUSH-TO-TALK READY (Using Groq Whisper)")
        self.get_logger().info("Press ENTER → Speak → Press ENTER")

    def listen_once(self):
        q = queue.Queue()

        def callback(indata, frames, time, status):
            if status:
                return
            q.put(bytes(indata))

        with sd.RawInputStream(
            samplerate=self.sample_rate,
            blocksize=8000,
            dtype='int16',
            channels=1,
            callback=callback
        ):
            print("\n🎙️ Listening... Speak now")
            input("(Press ENTER to stop recording) ")

        # Collect raw audio bytes
        audio_data = []
        while not q.empty():
            audio_data.append(q.get())

        if not audio_data:
            return ""

        # Write audio data to temporary WAV file
        temp_wav = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        temp_filename = temp_wav.name
        temp_wav.close()

        try:
            with wave.open(temp_filename, "wb") as wf:
                wf.setnchannels(1)      # Mono
                wf.setsampwidth(2)      # 16-bit is 2 bytes
                wf.setframerate(self.sample_rate)
                wf.writeframes(b"".join(audio_data))

            if not self.client:
                self.get_logger().error("Groq client not initialized (missing API key). Unable to transcribe.")
                return ""

            self.get_logger().info("⚡ Transcribing with Groq Whisper...")
            with open(temp_filename, "rb") as audio_file:
                transcription = self.client.audio.transcriptions.create(
                    file=(temp_filename, audio_file.read()),
                    model="whisper-large-v3",
                )

            final_text = (transcription.text or "").strip().lower()
            return final_text

        except Exception as e:
            self.get_logger().error(f"Error during transcription: {e}")
            return ""

        finally:
            # Clean up the temporary WAV file
            try:
                if os.path.exists(temp_filename):
                    os.remove(temp_filename)
            except OSError:
                pass

    def run(self):
        while rclpy.ok():
            input("\n▶ Press ENTER to ask a question...")
            question = self.listen_once()

            if not question:
                print("⚠️ No speech detected.")
                continue

            print(f"📤 Question: {question}")
            msg = String()
            msg.data = question
            self.pub.publish(msg)


def main():
    rclpy.init()
    node = PushToTalkNode()
    try:
        node.run()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
