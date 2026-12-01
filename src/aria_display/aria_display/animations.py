
import math
import time
import random

from PyQt6.QtCore import QRectF, QPointF, Qt
from PyQt6.QtGui import QColor, QPen, QPainterPath, QFont

from .theme import *


EXPRESSIONS = (
    "idle",
    "happy",
    "sad",
    "angry",
    "surprised",
    "sleeping",
    "thinking",
    "listening",
    "speaking",
    "confused",
    "excited",
    "greeting",
    "moving",
    "turn_left",
    "turn_right",
    "error",
    "charging",
    "low_battery",
    "stop",
    "startup",
    "shutdown",
    "waking_up",
    "confirmation",
    "warning"
)


class AnimationEngine:

    def __init__(self):
        self.started = time.monotonic()
        self.state_started = self.started

        self.state = "startup"
        self.next_blink = self.started + 3
        self.blink_started = -100

        self.current_width = 90.0
        self.current_height = 105.0
        self.current_x = 0.0
        self.current_y = 0.0

    def rounded(self, p, x, y, w, h, radius=20,
                color=FOREGROUND):

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))

        p.drawRoundedRect(
            QRectF(x, y, w, h),
            radius, radius
        )

    def ellipse(self, p, x, y, w, h,
                color=FOREGROUND):

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(x, y, w, h))

    def pen(self, p, width=7, color=FOREGROUND):

        pen = QPen(QColor(color))
        pen.setWidthF(width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)

        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def line(self, p, x1, y1, x2, y2, width=7):

        self.pen(p, width)

        p.drawLine(
            QPointF(x1, y1),
            QPointF(x2, y2)
        )

    def curve(self, p, x1, y1, cx, cy, x2, y2,
              width=7):

        self.pen(p, width)

        path = QPainterPath()
        path.moveTo(x1, y1)
        path.quadTo(cx, cy, x2, y2)

        p.drawPath(path)

    def blink(self, now):

        if now >= self.next_blink:
            self.blink_started = now
            self.next_blink = now + random.uniform(3, 7)

        elapsed = now - self.blink_started

        if 0 <= elapsed < 0.25:
            return max(
                0.06,
                abs(math.cos(math.pi * elapsed / 0.25))
            )

        return 1.0

    def eye(self, p, cx, cy, w, h, angle=0):

        p.save()
        p.translate(cx, cy)
        p.rotate(angle)

        self.rounded(
            p,
            -w / 2,
            -h / 2,
            w,
            h,
            min(30, h / 2)
        )

        p.restore()

    def smile(self, p, amount=30):

        self.curve(
            p,
            210, 210,
            240, 210 + amount,
            270, 210
        )

    def frown(self, p):

        self.curve(
            p,
            210, 230,
            240, 195,
            270, 230
        )

    def happy_eyes(self, p, offset=0):

        for cx in (145, 335):

            self.curve(
                p,
                cx - 38, 145 + offset,
                cx, 65 + offset,
                cx + 38, 145 + offset,
                15
            )

    def cross_eye(self, p, cx, cy):

        self.line(
            p, cx - 30, cy - 30,
            cx + 30, cy + 30, 13
        )

        self.line(
            p, cx + 30, cy - 30,
            cx - 30, cy + 30, 13
        )

    def battery(self, p, level):

        level = max(0.0, min(1.0, level))

        self.pen(p, 8)

        p.drawRoundedRect(
            QRectF(130, 78, 210, 110),
            15, 15
        )

        self.rounded(
            p, 344, 110, 17, 45, 5
        )

        self.rounded(
            p, 142, 90,
            186 * level, 86, 8
        )

    def draw(self, p, state):

        now = time.monotonic()

        if state != self.state:
            self.state = state
            self.state_started = now

        t = now - self.started
        elapsed = now - self.state_started

        blink = self.blink(now)

        width = 90.0
        height = 105.0
        dx = 5 * math.sin(t * 0.8)
        dy = 3 * math.sin(t * 1.1)

        pulse = 1 + 0.035 * math.sin(t * 2)

        left_angle = 0
        right_angle = 0

        # Startup and shutdown animations
        if state in ("startup", "shutdown"):

            for i in range(3):

                size = 18 + 12 * (
                    1 + math.sin(t * 5 - i)
                )

                self.ellipse(
                    p,
                    160 + i * 80 - size / 2,
                    140 - size / 2,
                    size,
                    size
                )

            return

        # Battery animations
        if state == "charging":

            level = (elapsed % 3) / 3
            self.battery(p, level)
            self.smile(p)
            return

        if state == "low_battery":

            self.battery(p, 0.10)
            self.frown(p)
            return

        # Error animation
        if state == "error":

            self.cross_eye(p, 145, 130)
            self.cross_eye(p, 335, 130)
            self.frown(p)
            return

        # Happy and greeting animations
        if state in (
            "happy", "excited",
            "greeting", "confirmation"
        ):

            offset = 0

            if state == "excited":
                offset = 10 * math.sin(t * 7)

            elif state == "greeting":
                offset = 5 * math.sin(t * 4)

            self.happy_eyes(p, offset)
            self.smile(p, 55)
            return

        # Sleeping animation
        if state == "sleeping":

            self.eye(p, 145, 140, 90, 10)
            self.eye(p, 335, 140, 90, 10)

            font = QFont(FONT)
            font.setPixelSize(25)
            font.setBold(True)

            p.setFont(font)
            p.setPen(QColor(FOREGROUND))

            for i in range(3):

                y = 100 - i * 20 - (
                    elapsed * 12 % 20
                )

                p.drawText(
                    QPointF(385 + i * 12, y),
                    "Z"
                )

            self.ellipse(p, 232, 212, 16, 12)
            return

        # Configure normal eye geometry
        if state == "listening":

            pulse = 1 + 0.12 * math.sin(t * 6)
            height = 112

        elif state == "speaking":

            pulse = 1 + 0.04 * math.sin(t * 8)

        elif state == "thinking":

            dx = 25 * math.sin(t * 1.5)
            dy = -15

        elif state == "confused":

            left_angle = -15
            right_angle = 12
            dx = 10 * math.sin(t * 2)

        elif state == "sad":

            left_angle = 15
            right_angle = -15
            height = 78
            dy = 12

        elif state == "angry":

            left_angle = 22
            right_angle = -22
            height = 65

        elif state == "surprised":

            width = 78
            height = 135

        elif state == "moving":

            dy = 9 * math.sin(t * 8)

        elif state == "turn_left":

            dx = -35

        elif state == "turn_right":

            dx = 35

        elif state == "stop":

            height = 55
            dx = 0
            dy = 0

        elif state == "warning":

            height = 85
            dx = 8 * math.sin(t * 10)

        elif state == "waking_up":

            height = min(105, 10 + elapsed * 65)

        # Smooth interpolation between states
        self.current_width += (
            width - self.current_width
        ) * 0.18

        self.current_height += (
            height - self.current_height
        ) * 0.18

        self.current_x += (
            dx - self.current_x
        ) * 0.18

        self.current_y += (
            dy - self.current_y
        ) * 0.18

        w = self.current_width * pulse
        h = self.current_height * pulse * blink

        self.eye(
            p,
            145 + self.current_x,
            130 + self.current_y,
            w, h, left_angle
        )

        self.eye(
            p,
            335 + self.current_x,
            130 + self.current_y,
            w, h, right_angle
        )

        # Mouth animations
        if state in ("sad", "angry"):

            self.frown(p)

        elif state == "surprised":

            self.ellipse(p, 224, 202, 32, 39)

        elif state == "speaking":

            mouth_height = 10 + abs(
                math.sin(t * 13)
            ) * 28

            self.ellipse(
                p,
                215,
                220 - mouth_height / 2,
                50,
                mouth_height
            )

        elif state == "listening":

            size = 12 + abs(math.sin(t * 5)) * 9

            self.ellipse(
                p,
                240 - size / 2,
                220 - size / 2,
                size, size
            )

        elif state in (
            "thinking", "confused",
            "stop", "warning"
        ):

            self.line(p, 220, 220, 260, 220)

        else:

            self.smile(p)

import math
import time
import random

from PyQt6.QtCore import QRectF, QPointF, Qt
from PyQt6.QtGui import QColor, QPen, QPainterPath, QFont

from .theme import *


EXPRESSIONS = (
    "idle",
    "happy",
    "sad",
    "angry",
    "surprised",
    "sleeping",
    "thinking",
    "listening",
    "speaking",
    "confused",
    "excited",
    "greeting",
    "moving",
    "turn_left",
    "turn_right",
    "error",
    "charging",
    "low_battery",
    "stop",
    "startup",
    "shutdown",
    "waking_up",
    "confirmation",
    "warning"
)


class AnimationEngine:

    def __init__(self):
        self.started = time.monotonic()
        self.state_started = self.started

        self.state = "startup"
        self.next_blink = self.started + 3
        self.blink_started = -100

        self.current_width = 90.0
        self.current_height = 105.0
        self.current_x = 0.0
        self.current_y = 0.0

    def rounded(self, p, x, y, w, h, radius=20,
                color=FOREGROUND):

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))

        p.drawRoundedRect(
            QRectF(x, y, w, h),
            radius, radius
        )

    def ellipse(self, p, x, y, w, h,
                color=FOREGROUND):

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(x, y, w, h))

    def pen(self, p, width=7, color=FOREGROUND):

        pen = QPen(QColor(color))
        pen.setWidthF(width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)

        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def line(self, p, x1, y1, x2, y2, width=7):

        self.pen(p, width)

        p.drawLine(
            QPointF(x1, y1),
            QPointF(x2, y2)
        )

    def curve(self, p, x1, y1, cx, cy, x2, y2,
              width=7):

        self.pen(p, width)

        path = QPainterPath()
        path.moveTo(x1, y1)
        path.quadTo(cx, cy, x2, y2)

        p.drawPath(path)

    def blink(self, now):

        if now >= self.next_blink:
            self.blink_started = now
            self.next_blink = now + random.uniform(3, 7)

        elapsed = now - self.blink_started

        if 0 <= elapsed < 0.25:
            return max(
                0.06,
                abs(math.cos(math.pi * elapsed / 0.25))
            )

        return 1.0

    def eye(self, p, cx, cy, w, h, angle=0):

        p.save()
        p.translate(cx, cy)
        p.rotate(angle)

        self.rounded(
            p,
            -w / 2,
            -h / 2,
            w,
            h,
            min(30, h / 2)
        )

        p.restore()

    def smile(self, p, amount=30):

        self.curve(
            p,
            210, 210,
            240, 210 + amount,
            270, 210
        )

    def frown(self, p):

        self.curve(
            p,
            210, 230,
            240, 195,
            270, 230
        )

    def happy_eyes(self, p, offset=0):

        for cx in (145, 335):

            self.curve(
                p,
                cx - 38, 145 + offset,
                cx, 65 + offset,
                cx + 38, 145 + offset,
                15
            )

    def cross_eye(self, p, cx, cy):

        self.line(
            p, cx - 30, cy - 30,
            cx + 30, cy + 30, 13
        )

        self.line(
            p, cx + 30, cy - 30,
            cx - 30, cy + 30, 13
        )

    def battery(self, p, level):

        level = max(0.0, min(1.0, level))

        self.pen(p, 8)

        p.drawRoundedRect(
            QRectF(130, 78, 210, 110),
            15, 15
        )

        self.rounded(
            p, 344, 110, 17, 45, 5
        )

        self.rounded(
            p, 142, 90,
            186 * level, 86, 8
        )

    def draw(self, p, state):

        now = time.monotonic()

        if state != self.state:
            self.state = state
            self.state_started = now

        t = now - self.started
        elapsed = now - self.state_started

        blink = self.blink(now)

        width = 90.0
        height = 105.0
        dx = 5 * math.sin(t * 0.8)
        dy = 3 * math.sin(t * 1.1)

        pulse = 1 + 0.035 * math.sin(t * 2)

        left_angle = 0
        right_angle = 0

        # Startup and shutdown animations
        if state in ("startup", "shutdown"):

            for i in range(3):

                size = 18 + 12 * (
                    1 + math.sin(t * 5 - i)
                )

                self.ellipse(
                    p,
                    160 + i * 80 - size / 2,
                    140 - size / 2,
                    size,
                    size
                )

            return

        # Battery animations
        if state == "charging":

            level = (elapsed % 3) / 3
            self.battery(p, level)
            self.smile(p)
            return

        if state == "low_battery":

            self.battery(p, 0.10)
            self.frown(p)
            return

        # Error animation
        if state == "error":

            self.cross_eye(p, 145, 130)
            self.cross_eye(p, 335, 130)
            self.frown(p)
            return

        # Happy and greeting animations
        if state in (
            "happy", "excited",
            "greeting", "confirmation"
        ):

            offset = 0

            if state == "excited":
                offset = 10 * math.sin(t * 7)

            elif state == "greeting":
                offset = 5 * math.sin(t * 4)

            self.happy_eyes(p, offset)
            self.smile(p, 55)
            return

        # Sleeping animation
        if state == "sleeping":

            self.eye(p, 145, 140, 90, 10)
            self.eye(p, 335, 140, 90, 10)

            font = QFont(FONT)
            font.setPixelSize(25)
            font.setBold(True)

            p.setFont(font)
            p.setPen(QColor(FOREGROUND))

            for i in range(3):

                y = 100 - i * 20 - (
                    elapsed * 12 % 20
                )

                p.drawText(
                    QPointF(385 + i * 12, y),
                    "Z"
                )

            self.ellipse(p, 232, 212, 16, 12)
            return

        # Configure normal eye geometry
        if state == "listening":

            pulse = 1 + 0.12 * math.sin(t * 6)
            height = 112

        elif state == "speaking":

            pulse = 1 + 0.04 * math.sin(t * 8)

        elif state == "thinking":

            dx = 25 * math.sin(t * 1.5)
            dy = -15

        elif state == "confused":

            left_angle = -15
            right_angle = 12
            dx = 10 * math.sin(t * 2)

        elif state == "sad":

            left_angle = 15
            right_angle = -15
            height = 78
            dy = 12

        elif state == "angry":

            left_angle = 22
            right_angle = -22
            height = 65

        elif state == "surprised":

            width = 78
            height = 135

        elif state == "moving":

            dy = 9 * math.sin(t * 8)

        elif state == "turn_left":

            dx = -35

        elif state == "turn_right":

            dx = 35

        elif state == "stop":

            height = 55
            dx = 0
            dy = 0

        elif state == "warning":

            height = 85
            dx = 8 * math.sin(t * 10)

        elif state == "waking_up":

            height = min(105, 10 + elapsed * 65)

        # Smooth interpolation between states
        self.current_width += (
            width - self.current_width
        ) * 0.18

        self.current_height += (
            height - self.current_height
        ) * 0.18

        self.current_x += (
            dx - self.current_x
        ) * 0.18

        self.current_y += (
            dy - self.current_y
        ) * 0.18

        w = self.current_width * pulse
        h = self.current_height * pulse * blink

        self.eye(
            p,
            145 + self.current_x,
            130 + self.current_y,
            w, h, left_angle
        )

        self.eye(
            p,
            335 + self.current_x,
            130 + self.current_y,
            w, h, right_angle
        )

        # Mouth animations
        if state in ("sad", "angry"):

            self.frown(p)

        elif state == "surprised":

            self.ellipse(p, 224, 202, 32, 39)

        elif state == "speaking":

            mouth_height = 10 + abs(
                math.sin(t * 13)
            ) * 28

            self.ellipse(
                p,
                215,
                220 - mouth_height / 2,
                50,
                mouth_height
            )

        elif state == "listening":

            size = 12 + abs(math.sin(t * 5)) * 9

            self.ellipse(
                p,
                240 - size / 2,
                220 - size / 2,
                size, size
            )

        elif state in (
            "thinking", "confused",
            "stop", "warning"
        ):

            self.line(p, 220, 220, 260, 220)

        else:

            self.smile(p)
