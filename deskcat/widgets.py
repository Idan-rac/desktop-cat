"""Speech bubble and the focus-mode guard overlay."""
from __future__ import annotations

import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import sprites

OVERLAY_FLAGS = (
    Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
)


def _font(px: int, bold: bool = False) -> QFont:
    f = QFont("Segoe UI")
    f.setPixelSize(px)
    f.setBold(bold)
    return f


class SpeechBubble(QWidget):
    """Small rounded bubble that follows the cat."""

    PAD, TAIL = 10, 8

    def __init__(self):
        super().__init__(None, OVERLAY_FLAGS | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.text = ""
        self.font_ = _font(14)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def show_text(self, text: str, seconds: float = 4.0) -> None:
        self.text = text
        fm = QFontMetrics(self.font_)
        lines = text.split("\n")
        w = max(fm.horizontalAdvance(line) for line in lines) + self.PAD * 2
        h = fm.height() * len(lines) + self.PAD * 2 + self.TAIL
        self.setFixedSize(max(w, 60), h)
        self.update()
        self.show()
        self._hide_timer.start(int(seconds * 1000))

    def follow(self, cat_x: float, cat_top: float) -> None:
        if self.isVisible():
            self.move(int(cat_x - self.width() / 2), int(cat_top - self.height()))

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        body = QRectF(1, 1, self.width() - 2, self.height() - self.TAIL - 2)
        path = QPainterPath()
        path.addRoundedRect(body, 10, 10)
        cx = self.width() / 2
        tail = QPainterPath()
        tail.moveTo(cx - 6, body.bottom() - 1)
        tail.lineTo(cx, self.height() - 1)
        tail.lineTo(cx + 6, body.bottom() - 1)
        path = path.united(tail)
        p.setPen(QPen(QColor(40, 40, 40), 1.5))
        p.setBrush(QColor(255, 255, 255, 245))
        p.drawPath(path)
        p.setFont(self.font_)
        p.setPen(QColor(30, 30, 30))
        p.drawText(body, Qt.AlignCenter, self.text)


class GuardOverlay(QWidget):
    """Big sleeping cat that lies on top of a distracting window during focus mode."""

    dismissed = Signal(int)  # hwnd

    def __init__(self, config, remaining_fn):
        super().__init__(None, OVERLAY_FLAGS)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.config = config
        self.remaining_fn = remaining_fn
        self.hwnd = 0
        self.clicks_left = 0
        self.shake_until = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.start(100)

    def show_on(self, rect, hwnd: int) -> None:
        if hwnd != self.hwnd or not self.isVisible():
            self.hwnd = hwnd
            self.clicks_left = int(self.config.data["guard_clicks"])
        self.setGeometry(int(rect.left), int(rect.top), int(rect.right - rect.left), int(rect.bottom - rect.top))
        self.show()
        self.raise_()

    def mousePressEvent(self, _event) -> None:
        self.clicks_left -= 1
        self.shake_until = time.monotonic() + 0.25
        if self.clicks_left <= 0:
            self.hide()
            self.dismissed.emit(self.hwnd)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(20, 24, 32, 215))

        cat_w = min(w * 0.45, 420)
        cat_h = cat_w * sprites.DESIGN_H / sprites.DESIGN_W
        shake = 6 if time.monotonic() < self.shake_until else 0
        p.save()
        p.translate((w - cat_w) / 2 + (shake if int(time.monotonic() * 30) % 2 else -shake), h * 0.42 - cat_h / 2)
        sprites.draw_cat(p, cat_w, cat_h, self.config.data["breed"], "sleep", frame=int(time.monotonic()) % 2)
        sprites.draw_overlay(p, cat_w, cat_h, "zz", 1, time.monotonic())
        p.restore()

        remaining = max(0, int(self.remaining_fn()))
        lines_y = h * 0.42 + cat_h / 2 + 10
        p.setPen(QColor(255, 255, 255))
        p.setFont(_font(28, bold=True))
        p.drawText(QRectF(0, lines_y, w, 40), Qt.AlignHCenter, "Focus mode")
        p.setFont(_font(20))
        p.drawText(QRectF(0, lines_y + 42, w, 30), Qt.AlignHCenter, f"{remaining // 60:02d}:{remaining % 60:02d} left")
        p.setPen(QColor(190, 200, 215))
        p.setFont(_font(15))
        p.drawText(QRectF(0, lines_y + 78, w, 26), Qt.AlignHCenter,
                   f"Click the cat {self.clicks_left} more times to move it")
