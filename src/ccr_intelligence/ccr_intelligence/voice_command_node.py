#!/usr/bin/env python3
import os
import json
import queue
import time
import threading
import wave
import tempfile

import sounddevice as sd
from vosk import Model, KaldiRecognizer
from groq import Groq

import rclpy
from rclpy.node import Node
from std_msgs.msg import String, Bool

import numpy as np
from ament_index_python.packages import get_package_share_directory


class VoiceCommandNode(Node):
    def __init__(self):
        super().__init__('voice_command_node')

        # -------- CONFIG --------
        self.NOISE_THRESHOLD = 150  # Lowered for better sensitivity
        self.declare_parameter('model_path', '')
        self.model_path = self.get_parameter('model_path').value

        if not self.model_path:
            # Try multiple possible locations
            candidates = []
            
            # 1. Install directory
            try:
                pkg_share = get_package_share_directory('ccr_intelligence')
                candidates.append(os.path.join(pkg_share, 'models', 'vosk-model-small-en-us-0.15'))
            except Exception:
                pass

            # 2. Source directory
            candidates.append("/Downloads/voice_robot/ccr_ws/src/ccr_intelligence/models/vosk-model-small-en-us-0.15")
            
            # 3. Workspace root
            candidates.append("/Downloads/voice_robot/ccr_ws/models/vosk-model-small-en-us-0.15")
 
            # 4. Current working directory fallback
            candidates.append(os.path.join(os.getcwd(), 'models', 'vosk-model-small-en-us-0.15'))

            # Find first existing path
            for path in candidates:
                if os.path.exists(path):
                    self.model_path = path
                    break
            
            if not self.model_path:
                self.model_path = candidates[0]

        self.declare_parameter('samplerate', 16000)
        self.sample_rate = self.get_parameter('samplerate').value

        self.declare_parameter('device', -1)
        self.device_id = self.get_parameter('device').value
        if self.device_id == -1:
            self.device_id = None

        self.declare_parameter('wake_word', 'buddy')
        wake_word_param = self.get_parameter('wake_word').value
        if wake_word_param:
            wake_word_val = wake_word_param.lower().strip()
            self.wake_triggers = [wake_word_val]
            if wake_word_val == "buddy":
                self.wake_triggers.extend(["budy", "body", "bunny", "baddy", "study", "but the", "maybe", "party"])
        else:
            self.wake_triggers = ["buddy", "budy", "body", "bunny", "baddy", "study", "but the", "maybe", "party"]

        # -------- ROS --------
        self.pub = self.create_publisher(String, '/user_query', 10)
        self.sub_speaking = self.create_subscription(Bool, '/ccr/speaking', self.speaking_cb, 10)
        self.is_speaking = False

        # -------- VOSK (For wake-word only) --------
        self.get_logger().info(f"Loading Vosk model for wake-word detection from: {self.model_path}")
        if not os.path.exists(self.model_path):
             self.get_logger().error(f"Vosk model not found at {self.model_path}.")
             
        self.model = Model(self.model_path)
        self.rec = KaldiRecognizer(self.model, self.sample_rate)
        self.rec.SetWords(False)

        # -------- GROQ (For command transcription) --------
        self.api_key = os.environ.get("GROQ_API_KEY", "").strip()
        if not self.api_key:
            self.get_logger().error("GROQ_API_KEY environment variable is not set! Transcriptions will fail.")
        self.client = Groq(api_key=self.api_key) if self.api_key else None

        # -------- AUDIO --------
        self.q = queue.Queue()
        self.get_logger().info(f"Opening input stream with device: {self.device_id} and sample rate: {self.sample_rate}")
        self.stream = sd.RawInputStream(
            device=self.device_id,
            samplerate=self.sample_rate,
            blocksize=8000,
            dtype='int16',
            channels=1,
            callback=self.audio_callback
        )
        self.stream.start()

        # -------- STATE --------
        self.state = "IDLE"
        self.wake_time = 0.0
        self.last_voice_time = 0.0
        self.has_spoken = False
        self.audio_record_buffer = []

        self.get_logger().info("🎤 VOICE COMMAND READY (Vosk local wake-word + Groq Whisper)")
        self.get_logger().info("Say something like 'buddy' to wake")

        self.timer = self.create_timer(0.05, self.process_audio)

    def speaking_cb(self, msg: Bool):
        self.is_speaking = msg.data
        if self.is_speaking:
            self.reset_to_idle()

    def audio_callback(self, indata, frames, time_info, status):
        if status:
            return
        
        # Noise Gate: Check volume
        audio_data = np.frombuffer(indata, dtype=np.int16)
        volume = np.abs(audio_data).mean()
        
        if volume < self.NOISE_THRESHOLD:
            silence = np.zeros_like(audio_data).tobytes()
            self.q.put(silence)
        else:
            self.q.put(bytes(indata))

    def reset_to_idle(self):
        self.state = "IDLE"
        self.rec.Reset()
        # Flush the queue to discard old audio
        while not self.q.empty():
            try:
                self.q.get_nowait()
            except queue.Empty:
                break

    def finalize_recording_and_transcribe(self):
        recording_bytes = b"".join(self.audio_record_buffer)
        self.audio_record_buffer = []
        self.state = "TRANSCRIBING"
        
        # Offload transcription to worker thread to prevent blocking ROS timer
        threading.Thread(
            target=self._transcribe_and_publish_worker,
            args=(recording_bytes,),
            daemon=True
        ).start()

    def _transcribe_and_publish_worker(self, recording_bytes):
        if not recording_bytes:
            self.reset_to_idle()
            return

        temp_wav = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        temp_filename = temp_wav.name
        temp_wav.close()

        try:
            with wave.open(temp_filename, "wb") as wf:
                wf.setnchannels(1)      # Mono
                wf.setsampwidth(2)      # 16-bit is 2 bytes
                wf.setframerate(self.sample_rate)
                wf.writeframes(recording_bytes)

            if not self.client:
                self.get_logger().error("Groq client not initialized. Cannot transcribe.")
                self.reset_to_idle()
                return

            self.get_logger().info("⚡ Sending audio to Groq Whisper...")
            with open(temp_filename, "rb") as audio_file:
                transcription = self.client.audio.transcriptions.create(
                    file=(temp_filename, audio_file.read()),
                    model="whisper-large-v3",
                )

            final_text = (transcription.text or "").strip().lower()
            if final_text:
                self.get_logger().info(f"🗣️ Groq Transcribed: '{final_text}'")
                self.publish_query(final_text)
            else:
                self.get_logger().info("⚠️ Groq transcription was empty.")
                self.reset_to_idle()

        except Exception as e:
            self.get_logger().error(f"Error during Groq transcription: {e}")
            self.reset_to_idle()

        finally:
            try:
                if os.path.exists(temp_filename):
                    os.remove(temp_filename)
            except OSError:
                pass

    def process_audio(self):
        now = time.time()

        # 1. Handle recording during LISTENING state
        if self.state == "LISTENING":
            duration = now - self.wake_time

            # Gather all buffered raw audio chunks from callback queue
            while not self.q.empty():
                data = self.q.get()
                self.audio_record_buffer.append(data)

                # Monitor voice presence using noise threshold
                audio_data = np.frombuffer(data, dtype=np.int16)
                if len(audio_data) > 0:
                    volume = np.abs(audio_data).mean()
                    if volume >= self.NOISE_THRESHOLD:
                        self.last_voice_time = now
                        self.has_spoken = True

            # Trigger conditions for ending the recording
            if duration > 8.0:
                self.get_logger().info("⏱ Timeout (8s) reached during recording. Processing...")
                self.finalize_recording_and_transcribe()
            elif self.has_spoken and (now - self.last_voice_time > 1.8):
                self.get_logger().info("🤫 Silence detected after speech. Processing...")
                self.finalize_recording_and_transcribe()
            elif not self.has_spoken and (duration > 3.0):
                self.get_logger().info("🤷 No speech detected. Returning to IDLE.")
                self.reset_to_idle()
            return

        # Ignore queue inputs if transcribing or speaking
        if self.state == "TRANSCRIBING" or self.is_speaking:
            while not self.q.empty():
                self.q.get()
            return

        # 2. IDLE State: Listen for Wake Word using Vosk
        while not self.q.empty():
            data = self.q.get()

            is_final = False
            if self.rec.AcceptWaveform(data):
                result = json.loads(self.rec.Result())
                text = result.get("text", "").strip().lower()
                is_final = True
            else:
                result = json.loads(self.rec.PartialResult())
                text = result.get("partial", "").strip().lower()
                is_final = False

            if not text:
                continue

            # Log every word heard by Vosk for visibility
            self.get_logger().info(f"👂 HEARD: {text}")

            is_trigger = False
            trigger_word = ""
            for t in self.wake_triggers:
                if t in text:
                    is_trigger = True
                    trigger_word = t
                    break

            if is_trigger:
                self.get_logger().info(f"🟢 WAKE DETECTED ('{trigger_word}')! Listening for command...")
                self.state = "LISTENING"
                self.wake_time = now
                self.last_voice_time = now
                self.audio_record_buffer = []
                self.has_spoken = False
                self.rec.Reset()
                break

    def publish_query(self, text):
        text = text.strip()
        if not text: 
            self.reset_to_idle()
            return
            
        if len(text) < 3 and text not in ["hi", "ok", "no"]:
            self.get_logger().info(f"Ignored short: {text}")
            self.reset_to_idle()
            return

        msg = String()
        msg.data = text
        self.pub.publish(msg)
        self.get_logger().info(f"📤 SENT: {text}")
        
        self.reset_to_idle()


def main():
    rclpy.init()
    node = VoiceCommandNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.stream.stop()
        node.stream.close()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()

