
import math
import time
from pathlib import Path

import psutil
import rclpy

from PyQt6.QtCore import (
    Qt, QTimer, QRectF
)
from PyQt6.QtGui import (
    QPainter, QColor, QFont, QMovie
)
from PyQt6.QtWidgets import QWidget

from .theme import *
from .animations import AnimationEngine


class AriaInterface(QWidget):

    def __init__(self, node):

        super().__init__()

        self.node = node
        self.engine = AnimationEngine()

        self.started = time.monotonic()

        self.page = 0
        self.movie = None
        self.movie_until = 0

        self.cpu = 0
        self.ram = 0
        self.ram_used = 0
        self.ram_total = 0
        self.temperature = None

        self.setWindowTitle("ARIA Yellow Interface")

        self.setCursor(
            Qt.CursorShape.BlankCursor
        )

        self.frame_timer = QTimer(self)
        self.frame_timer.timeout.connect(self.frame)
        self.frame_timer.start(int(1000 / FPS))

        self.ros_timer = QTimer(self)
        self.ros_timer.timeout.connect(self.process_ros)
        self.ros_timer.start(10)

        self.metrics_timer = QTimer(self)
        self.metrics_timer.timeout.connect(self.metrics)
        self.metrics_timer.start(1000)

        self.metrics()

    def process_ros(self):

        if not rclpy.ok():

            self.close()
            return

        for _ in range(5):

            rclpy.spin_once(
                self.node,
                timeout_sec=0
            )

    def metrics(self):

        self.cpu = psutil.cpu_percent()

        memory = psutil.virtual_memory()

        self.ram = memory.percent
        self.ram_used = memory.used / 1024 ** 3
        self.ram_total = memory.total / 1024 ** 3

        try:

            path = Path(
                "/sys/class/thermal/thermal_zone0/temp"
            )

            self.temperature = (
                float(path.read_text()) / 1000
            )

        except (OSError, ValueError):

            self.temperature = None

    def frame(self):

        if self.node.animation_request:

            if self.movie:
                self.movie.stop()

            self.movie = QMovie(
                str(self.node.animation_request)
            )

            self.node.animation_request = None

            if self.movie.isValid():

                self.movie.start()
                self.movie_until = time.monotonic() + 10

            else:

                self.movie = None

        if (
            self.movie
            and time.monotonic() > self.movie_until
        ):

            self.movie.stop()
            self.movie = None

        self.update()

    def text(
        self, p, x, y, w, h,
        value, size=14,
        color=FOREGROUND,
        center=False,
        bold=False
    ):

        font = QFont(FONT)
        font.setPixelSize(size)
        font.setBold(bold)

        p.setFont(font)
        p.setPen(QColor(color))

        value = p.fontMetrics().elidedText(
            str(value),
            Qt.TextElideMode.ElideRight,
            int(w)
        )

        alignment = (
            Qt.AlignmentFlag.AlignCenter
            if center else
            Qt.AlignmentFlag.AlignLeft |
            Qt.AlignmentFlag.AlignVCenter
        )

        p.drawText(
            QRectF(x, y, w, h),
            alignment,
            value
        )

    def panel(self, p, x, y, w, h):

        self.engine.rounded(
            p, x, y, w, h, 9, PANEL
        )

    def header(self, p, title):

        self.text(
            p, 16, 6, 340, 32,
            title, 20, bold=True
        )

        self.text(
            p, 365, 6, 100, 32,
            "ONLINE", 12,
            SUCCESS, True, True
        )

        self.engine.rounded(
            p, 16, 40, 448, 2,
            1, SECONDARY
        )

    def footer(self, p):

        self.engine.rounded(
            p, 16, 286, 448, 2,
            1, SECONDARY
        )

        temp = (
            f"{self.temperature:.0f} C"
            if self.temperature is not None
            else "N/A"
        )

        battery = (
            f"BAT {self.node.battery_percentage:.0f}%"
            if self.node.battery_percentage is not None
            else "BAT N/A"
        )

        self.text(
            p, 16, 290, 145, 25,
            f"CPU {self.cpu:.0f}%",
            11, MUTED
        )

        self.text(
            p, 160, 290, 160, 25,
            f"TEMP {temp}",
            11, MUTED, True
        )

        self.text(
            p, 325, 290, 140, 25,
            battery, 11, MUTED, True
        )

    def draw_face(self, p):

        self.header(p, "ARIA")

        state = self.node.get_state()

        self.engine.draw(p, state)

        messages = {
            "idle": "WAITING FOR HELLO BESHO",
            "startup": "INITIALIZING...",
            "shutdown": "SHUTTING DOWN...",
            "listening": "LISTENING...",
            "speaking": "SPEAKING...",
            "thinking": "THINKING...",
            "confirmation":
                self.node.command or "COMMAND RECEIVED",
            "greeting": "HELLO!",
            "moving": "MOVING",
            "stop": "STOP REQUESTED",
            "error": "SYSTEM ERROR",
            "low_battery": "LOW BATTERY",
            "charging": "CHARGING"
        }

        message = messages.get(
            state,
            state.replace("_", " ").upper()
        )

        color = (
            ERROR if state in (
                "error", "low_battery"
            ) else FOREGROUND
        )

        self.text(
            p, 20, 250, 440, 30,
            message, 15, color,
            True, True
        )

        self.footer(p)

    def draw_voice(self, p):

        self.header(p, "ARIA / VOICE")

        active = self.node.voice_status in (
            "ACTIVE", "LISTENING", "SPEAKING"
        )

        t = time.monotonic() - self.started

        for i in range(48):

            amplitude = (
                8 + abs(
                    math.sin(i * 0.55 + t * 6)
                    * math.sin(i * 0.12 + t * 2)
                ) * 95
            )

            if not active:
                amplitude *= 0.12

            self.engine.rounded(
                p,
                26 + i * 9,
                110 - amplitude / 2,
                5, amplitude,
                3, FOREGROUND
            )

        self.text(
            p, 20, 168, 440, 24,
            self.node.voice_status,
            14, FOREGROUND,
            True, True
        )

        self.panel(p, 16, 196, 448, 78)

        self.text(
            p, 26, 199, 428, 20,
            "RECOGNIZED COMMAND",
            11, MUTED, True
        )

        self.text(
            p, 26, 219, 428, 30,
            self.node.command or "Waiting for command",
            21, FOREGROUND, True, True
        )

        self.text(
            p, 26, 249, 428, 20,
            self.node.transcript,
            11, MUTED, True
        )

        self.footer(p)

    def metric_card(
        self, p, x, y, label, value, percent
    ):

        self.panel(p, x, y, 218, 64)

        self.text(
            p, x + 10, y + 4, 198, 18,
            label, 11, MUTED
        )

        self.text(
            p, x + 10, y + 20, 198, 29,
            value, 21, FOREGROUND,
            bold=True
        )

        self.engine.rounded(
            p, x + 10, y + 53,
            198, 5, 2, SECONDARY
        )

        percent = max(0, min(100, percent))

        self.engine.rounded(
            p, x + 10, y + 53,
            198 * percent / 100,
            5, 2, FOREGROUND
        )

    def draw_system(self, p):

        self.header(p, "ARIA / SYSTEM")

        self.metric_card(
            p, 16, 50,
            "CPU",
            f"{self.cpu:.0f}%",
            self.cpu
        )

        self.metric_card(
            p, 246, 50,
            "RAM",
            f"{self.ram_used:.1f} / "
            f"{self.ram_total:.1f} GB",
            self.ram
        )

        temp = (
            f"{self.temperature:.1f} C"
            if self.temperature is not None
            else "N/A"
        )

        self.metric_card(
            p, 16, 124,
            "TEMPERATURE",
            temp,
            self.temperature or 0
        )

        self.metric_card(
            p, 246, 124,
            "ROS TOPICS",
            str(len(self.node.topics)),
            100 if self.node.topics else 0
        )

        rows = [
            ("VOICE", self.node.voice_status),
            ("AI", self.node.ai_status),
            ("MOTION", self.node.motion_status)
        ]

        for i, (label, value) in enumerate(rows):

            y = 196 + i * 28

            self.text(
                p, 20, y, 90, 25,
                label, 12, MUTED,
                bold=True
            )

            self.text(
                p, 110, y, 350, 25,
                value, 13, FOREGROUND
            )

        self.footer(p)

    def draw_topics(self, p):

        self.header(p, "ARIA / ROS TOPICS")

        names = sorted(self.node.topics)

        page_size = 5

        pages = max(
            1,
            math.ceil(len(names) / page_size)
        )

        self.page %= pages

        visible = names[
            self.page * page_size:
            (self.page + 1) * page_size
        ]

        for i, name in enumerate(visible):

            info = self.node.topics[name]
            y = 48 + i * 45

            self.panel(p, 16, y, 448, 41)

            active = info["publishers"] > 0

            color = SUCCESS if active else MUTED

            self.engine.ellipse(
                p, 24, y + 10, 8, 8, color
            )

            self.text(
                p, 40, y + 1, 350, 20,
                name, 13, FOREGROUND,
                bold=True
            )

            self.text(
                p, 390, y + 1, 65, 20,
                info["count"], 11, MUTED
            )

            self.text(
                p, 40, y + 21, 410, 17,
                info["value"], 11, MUTED
            )

        self.text(
            p, 16, 274, 448, 12,
            f"PAGE {self.page + 1}/{pages}",
            10, MUTED, True
        )

        self.footer(p)

    def draw_gif(self, p):

        self.header(p, "ARIA / ANIMATION")

        pixmap = self.movie.currentPixmap()

        if not pixmap.isNull():

            pixmap = pixmap.scaled(
                448, 234,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )

            x = (480 - pixmap.width()) // 2
            y = 44 + (234 - pixmap.height()) // 2

            p.drawPixmap(x, y, pixmap)

        self.footer(p)

    def paintEvent(self, event):

        p = QPainter(self)

        p.setRenderHint(
            QPainter.RenderHint.Antialiasing
        )

        p.fillRect(
            self.rect(),
            QColor(BACKGROUND)
        )

        scale = min(
            self.width() / WIDTH,
            self.height() / HEIGHT
        )

        p.translate(
            (self.width() - WIDTH * scale) / 2,
            (self.height() - HEIGHT * scale) / 2
        )

        p.scale(scale, scale)

        if self.movie:

            self.draw_gif(p)

        elif self.node.mode == "voice":

            self.draw_voice(p)

        elif self.node.mode == "system":

            self.draw_system(p)

        elif self.node.mode == "topics":

            self.draw_topics(p)

        else:

            self.draw_face(p)

        p.end()

    def keyPressEvent(self, event):

        key = event.key()

        modes = {
            Qt.Key.Key_1: "face",
            Qt.Key.Key_2: "voice",
            Qt.Key.Key_3: "system",
            Qt.Key.Key_4: "topics"
        }

        if key in modes:

            self.node.mode = modes[key]

        elif key == Qt.Key.Key_Right:

            self.page += 1

        elif key == Qt.Key.Key_Left:

            self.page = max(0, self.page - 1)

        elif key == Qt.Key.Key_F:

            if self.isFullScreen():
                self.showNormal()
            else:
                self.showFullScreen()

        elif key == Qt.Key.Key_Escape:

            self.close()

    def mousePressEvent(self, event):

        modes = [
            "face", "voice", "system", "topics"
        ]

        index = modes.index(self.node.mode)

        self.node.mode = modes[
            (index + 1) % len(modes)
        ]

    def closeEvent(self, event):

        self.frame_timer.stop()
        self.ros_timer.stop()
        self.metrics_timer.stop()

        if self.movie:
            self.movie.stop()

        event.accept()

