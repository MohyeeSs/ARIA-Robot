import re
import time
import queue
import threading
import subprocess
from pathlib import Path
from collections import deque

import numpy as np
import rclpy

from rclpy.node import Node
from rclpy.executors import ExternalShutdownException
from std_msgs.msg import String
from faster_whisper import WhisperModel


class MicrophoneNode(Node):

    def __init__(self):
        super().__init__('microphone_node')

        self.declare_parameter(
            'model_path',
            str(Path.home() / 'aria_ws/models/whisper-tiny.en')
        )
        self.declare_parameter('device', 'hw:0,0')
        self.declare_parameter('channel', 1)
        self.declare_parameter('energy_threshold', 300.0)
        self.declare_parameter('command_timeout', 10.0)
        self.declare_parameter('silence_duration', 0.8)

        self.device = self.get_parameter('device').value
        self.channel = self.get_parameter('channel').value
        self.threshold = self.get_parameter('energy_threshold').value
        self.command_timeout = self.get_parameter('command_timeout').value
        self.silence_duration = self.get_parameter('silence_duration').value

        if self.channel not in (1, 2):
            raise ValueError('Microphone channel must be 1 or 2')

        self.sample_rate = 16000
        self.chunk_duration = 0.1
        self.chunk_bytes = int(
            self.sample_rate * self.chunk_duration * 2
        )

        self.max_duration = 12.0
        self.min_speech_duration = 0.3

        self.wake_phrases = [
            'hello besho',
            'hello bisho',
            'hello basho',
            'hello be show',
            'hello beshow',
            'hello bee show',
            'hello becho'
        ]

        self.active = False
        self.deadline = 0.0

        self.running = threading.Event()
        self.running.set()

        self.audio_queue = queue.Queue(maxsize=4)

        self.arecord_process = None
        self.sox_process = None

        self.command_pub = self.create_publisher(
            String, '/voice/command', 10
        )

        self.transcript_pub = self.create_publisher(
            String, '/voice/transcript', 10
        )

        self.status_pub = self.create_publisher(
            String, '/voice/status', 10
        )

        self.get_logger().info('Loading local Whisper model...')

        self.model = WhisperModel(
            self.get_parameter('model_path').value,
            device='cpu',
            compute_type='int8',
            cpu_threads=4,
            num_workers=1,
            local_files_only=True
        )

        self.get_logger().info('Whisper model loaded successfully')

        self.capture_thread = threading.Thread(
            target=self.capture_audio,
            daemon=True
        )

        self.recognition_thread = threading.Thread(
            target=self.recognize_audio,
            daemon=True
        )

        self.capture_thread.start()
        self.recognition_thread.start()

        self.publish_status('IDLE')

        self.get_logger().info(
            'Waiting for wake phrase: Hello Besho'
        )

    def publish_status(self, status):
        msg = String()
        msg.data = status
        self.status_pub.publish(msg)

    def publish_command(self, command):
        msg = String()
        msg.data = command
        self.command_pub.publish(msg)

        self.get_logger().info(
            f'COMMAND: {command}'
        )

    def publish_transcript(self, text):
        msg = String()
        msg.data = text
        self.transcript_pub.publish(msg)

    def normalize(self, text):
        text = text.lower()
        text = re.sub(r'[^a-z0-9\s]', ' ', text)
        return ' '.join(text.split())

    def start_audio(self):

        self.arecord_process = subprocess.Popen(
            [
                'arecord',
                '-D', self.device,
                '-f', 'S32_LE',
                '-r', '48000',
                '-c', '2',
                '-t', 'raw',
                '-q'
            ],
            stdout=subprocess.PIPE
        )

        self.sox_process = subprocess.Popen(
            [
                'sox',
                '-t', 'raw',
                '-r', '48000',
                '-e', 'signed-integer',
                '-b', '32',
                '-L',
                '-c', '2',
                '-',
                '-t', 'raw',
                '-e', 'signed-integer',
                '-b', '16',
                '-L',
                '-',
                'remix', str(self.channel),
                'rate', '16000'
            ],
            stdin=self.arecord_process.stdout,
            stdout=subprocess.PIPE
        )

        self.arecord_process.stdout.close()

    def enqueue_audio(self, frames):

        audio = b''.join(frames)

        try:
            self.audio_queue.put_nowait(
                (audio, time.monotonic())
            )

        except queue.Full:
            self.get_logger().warning(
                'Audio queue full; utterance discarded'
            )

    def capture_audio(self):

        pre_roll = deque(maxlen=3)
        frames = []

        recording = False
        silence_time = 0.0
        speech_time = 0.0

        try:
            self.start_audio()

            while self.running.is_set():

                raw = self.sox_process.stdout.read(
                    self.chunk_bytes
                )

                if len(raw) != self.chunk_bytes:
                    if self.running.is_set():
                        self.get_logger().error(
                            'Microphone audio stream stopped'
                        )
                        self.publish_status('AUDIO_ERROR')

                    self.running.clear()
                    break

                samples = np.frombuffer(
                    raw, dtype='<i2'
                ).astype(np.float32)

                rms = float(
                    np.sqrt(np.mean(samples ** 2))
                )

                speech = rms >= self.threshold

                if not recording:

                    if speech:
                        recording = True
                        frames = list(pre_roll)
                        frames.append(raw)

                        speech_time = self.chunk_duration
                        silence_time = 0.0

                        pre_roll.clear()

                    else:
                        pre_roll.append(raw)

                    continue

                frames.append(raw)

                if speech:
                    speech_time += self.chunk_duration
                    silence_time = 0.0
                else:
                    silence_time += self.chunk_duration

                duration = len(frames) * self.chunk_duration

                if (
                    silence_time >= self.silence_duration
                    or duration >= self.max_duration
                ):

                    if speech_time >= self.min_speech_duration:
                        self.enqueue_audio(frames)

                    frames = []
                    recording = False
                    silence_time = 0.0
                    speech_time = 0.0

        except Exception as error:
            if self.running.is_set():
                self.get_logger().error(str(error))
                self.publish_status('AUDIO_ERROR')

            self.running.clear()

    def recognize_audio(self):

        while self.running.is_set():

            try:
                raw, captured_at = self.audio_queue.get(
                    timeout=0.2
                )

            except queue.Empty:

                if (
                    self.active
                    and time.monotonic() > self.deadline
                ):
                    self.reset_state()

                continue

            try:
                audio = np.frombuffer(
                    raw, dtype='<i2'
                ).astype(np.float32) / 32768.0

                segments, _ = self.model.transcribe(
                    audio,
                    language='en',
                    beam_size=1,
                    temperature=0.0,
                    vad_filter=True,
                    condition_on_previous_text=False
                )

                text = ' '.join(
                    segment.text.strip()
                    for segment in segments
                ).strip()

                if text:
                    self.publish_transcript(text)

                    self.get_logger().info(
                        f'Heard: {text}'
                    )

                    self.handle_text(text, captured_at)

            except Exception as error:
                self.get_logger().error(
                    f'Recognition error: {error}'
                )

            finally:
                self.audio_queue.task_done()

    def handle_text(self, text, captured_at):

        text = self.normalize(text)

        if not text:
            return

        if self.active and captured_at > self.deadline:
            self.reset_state()

        for phrase in self.wake_phrases:

            match = re.search(
                r'\b' + re.escape(phrase) + r'\b',
                text
            )

            if match:

                self.active = True

                self.deadline = (
                    time.monotonic() + self.command_timeout
                )

                self.publish_status('ACTIVE')

                self.get_logger().info(
                    'Wake phrase detected. Listening for command...'
                )

                remaining = text[match.end():].strip()

                if remaining:
                    self.publish_command(remaining)
                    self.reset_state()

                return

        if self.active:
            self.publish_command(text)
            self.reset_state()

    def reset_state(self):

        self.active = False
        self.deadline = 0.0

        self.publish_status('IDLE')

        self.get_logger().info(
            'Waiting for Hello Besho'
        )

    def stop(self):

        self.running.clear()

        for process in [
            self.arecord_process,
            self.sox_process
        ]:

            if process is not None:

                if process.poll() is None:
                    process.terminate()

                    try:
                        process.wait(timeout=2)

                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()

        self.capture_thread.join()
        self.recognition_thread.join()


def main(args=None):

    rclpy.init(args=args)

    node = None

    try:
        node = MicrophoneNode()
        rclpy.spin(node)

    except (KeyboardInterrupt, ExternalShutdownException):
        pass

    finally:
        if node is not None:
            node.stop()
            node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()

