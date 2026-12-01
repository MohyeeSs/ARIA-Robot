import json
import socket
import threading
import time


class CameraClient:

    def __init__(self, host, port):
        self.host = host
        self.port = port

        self.running = threading.Event()
        self.lock = threading.Lock()

        self.latest = None
        self.received_at = 0.0
        self.connected = False
        self.connection = None
        self.thread = None

    def start(self):
        self.running.set()

        self.thread = threading.Thread(
            target=self.receive_loop,
            daemon=True
        )

        self.thread.start()

    def receive_loop(self):
        while self.running.is_set():
            try:
                with socket.create_connection(
                    (self.host, self.port),
                    timeout=3.0
                ) as connection:

                    connection.settimeout(3.0)

                    with self.lock:
                        self.connection = connection
                        self.connected = True

                    buffer = b""

                    while self.running.is_set():
                        chunk = connection.recv(65536)

                        if not chunk:
                            raise ConnectionError(
                                "Server disconnected"
                            )

                        buffer += chunk

                        if len(buffer) > 2 * 1024 * 1024:
                            raise ValueError(
                                "Message buffer too large"
                            )

                        while b"\n" in buffer:
                            line, buffer = buffer.split(
                                b"\n", 1
                            )

                            try:
                                data = json.loads(
                                    line.decode("utf-8")
                                )
                            except (
                                ValueError,
                                UnicodeDecodeError
                            ):
                                continue

                            if not isinstance(data, dict):
                                continue

                            with self.lock:
                                self.latest = data
                                self.received_at = (
                                    time.monotonic()
                                )

            except (OSError, ValueError):
                pass

            finally:
                with self.lock:
                    self.connected = False
                    self.connection = None
                    self.latest = None

            if self.running.is_set():
                time.sleep(1.0)

    def get_latest(self, timeout=2.0):
        with self.lock:
            age = (
                time.monotonic() - self.received_at
            )

            if (
                not self.connected
                or self.latest is None
                or age > timeout
            ):
                return None

            return self.latest

    def stop(self):
        self.running.clear()

        with self.lock:
            connection = self.connection

        if connection is not None:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        if self.thread is not None:
            self.thread.join(timeout=5.0)
