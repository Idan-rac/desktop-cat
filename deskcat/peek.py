"""The 'time's up' moment: a big cat rises from the taskbar, says something, offers two buttons."""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QEasingCurve, QRect, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from . import sprites, theme
from .theme import BORDER, TEXT
from .widgets import OVERLAY_FLAGS


_fallback_cache: dict[str, QPixmap | None] = {}


def peek_pixmap(breed: str) -> QPixmap | None:
    """Dedicated peek art if present, otherwise the top of the sitting sprite."""
    if breed not in _fallback_cache:
        _fallback_cache[breed] = _load_peek(breed)
    return _fallback_cache[breed]


def _load_peek(breed: str) -> QPixmap | None:
    pix = sprites._image(breed, "peek")
    if pix is not None:
        return pix
    sit = sprites._image(breed, "sit")
    if sit is None:
        return None
    # crop to the cat itself, then keep the top 62% (a straight cut through the chest)
    img = sit.toImage()
    xs, ys = [], []
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            if img.pixelColor(x, y).alpha() > 40:
                xs.append(x)
                ys.append(y)
    if not xs:
        return sit
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    return sit.copy(QRect(left, top, right - left + 1, int((bottom - top) * 0.62)))


class PeekCat(QWidget):
    primary = Signal()
    secondary = Signal()
    closed = Signal()

    W = 400
    CAT_H = 300
    BUBBLE_H = 150

    def __init__(self, config):
        super().__init__(None, OVERLAY_FLAGS)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(self.W, self.BUBBLE_H + self.CAT_H)
        self.setStyleSheet(theme.BUTTONS)
        self.config = config
        self.title = ""
        self.text = ""
        self.phase = "focus"
        self.offset = 1.0          # 1 = hidden below the edge, 0 = fully up
        self.bubble_visible = False
        self.t0 = time.monotonic()

        self.buttons = QWidget(self)
        row = QHBoxLayout(self.buttons)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.btn_primary = QPushButton()
        self.btn_primary.setObjectName("primary")
        self.btn_secondary = QPushButton()
        self.btn_secondary.setObjectName("secondary")
        for b in (self.btn_primary, self.btn_secondary):
            b.setCursor(Qt.PointingHandCursor)
            row.addWidget(b, 1)
        self.btn_primary.clicked.connect(lambda: self._choose(self.primary))
        self.btn_secondary.clicked.connect(lambda: self._choose(self.secondary))
        self.buttons.setGeometry(40, self.BUBBLE_H - 70, self.W - 80, 40)
        self.buttons.hide()

        self.anim = QVariantAnimation(self)
        self._anim_done = None
        self.anim.valueChanged.connect(self._set_offset)
        self._bob = QTimer(self)
        self._bob.timeout.connect(self.update)

    # --------------------------------------------------------------- public
    def show_message(self, title: str, text: str, primary: str, secondary: str,
                     floor_y: float, center_x: float, phase: str = "focus") -> None:
        self.title, self.text, self.phase = title, text, phase
        self.btn_primary.setText(primary)
        self.btn_secondary.setText(secondary)
        self.btn_primary.setProperty("phase", phase)
        self.btn_primary.style().unpolish(self.btn_primary)
        self.btn_primary.style().polish(self.btn_primary)
        self.bubble_visible = False
        self.buttons.hide()
        self.move(int(center_x - self.W / 2), int(floor_y - self.height()))
        self.show()
        self.raise_()
        self._bob.start(33)
        self._animate(1.0, 0.0, 750, QEasingCurve.OutBack, self._risen)

    def dismiss(self) -> None:
        if not self.isVisible():
            return
        self.bubble_visible = False
        self.buttons.hide()
        self._animate(self.offset, 1.0, 400, QEasingCurve.InBack, self._gone)

    # -------------------------------------------------------------- internal
    def _animate(self, start: float, end: float, ms: int, curve, done) -> None:
        self.anim.stop()
        if self._anim_done is not None:
            self.anim.finished.disconnect(self._anim_done)
        self._anim_done = done
        self.anim.setStartValue(float(start))
        self.anim.setEndValue(float(end))
        self.anim.setDuration(ms)
        self.anim.setEasingCurve(curve)
        self.anim.finished.connect(done)
        self.anim.start()

    def _set_offset(self, v) -> None:
        self.offset = float(v)
        self.update()

    def _risen(self) -> None:
        self.offset = 0.0
        self.bubble_visible = True
        self.t0 = time.monotonic()
        self.buttons.show()
        self.update()

    def _gone(self) -> None:
        self._bob.stop()
        self.hide()
        self.closed.emit()

    def _choose(self, signal) -> None:
        signal.emit()
        self.dismiss()

    # --------------------------------------------------------------- drawing
    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)

        pix = peek_pixmap(self.config.data["breed"])
        if pix is not None:
            cat_w = self.W * 0.82
            cat_h = min(self.CAT_H, cat_w * pix.height() / pix.width())
            cat_w = cat_h * pix.width() / pix.height()
            bob = math.sin((time.monotonic() - self.t0) * 2.2) * 3 if self.bubble_visible else 0
            top = self.height() - cat_h + self.offset * (cat_h + 10) + bob
            p.save()
            p.setClipRect(QRectF(0, 0, self.width(), self.height()))
            p.drawPixmap(QRectF((self.W - cat_w) / 2, top, cat_w, cat_h + 4), pix, QRectF(pix.rect()))
            p.restore()

        if self.bubble_visible:
            self._draw_bubble(p)

    def _draw_bubble(self, p: QPainter) -> None:
        r = QRectF(14, 6, self.W - 28, self.BUBBLE_H - 24)
        path = QPainterPath()
        path.addRoundedRect(r, 20, 20)
        tail = QPainterPath()
        cx = self.W / 2
        tail.moveTo(cx - 14, r.bottom() - 2)
        tail.lineTo(cx, r.bottom() + 16)
        tail.lineTo(cx + 14, r.bottom() - 2)
        path = path.united(tail)
        p.setPen(QPen(QColor(BORDER), 2))
        p.setBrush(QColor(theme.CREAM))
        p.drawPath(path)
        p.setPen(QColor(TEXT))
        p.setFont(theme.font(19, bold=True))
        p.drawText(QRectF(r.left(), r.top() + 12, r.width(), 28), Qt.AlignHCenter, self.title)
        p.setPen(QColor(theme.MUTED))
        p.setFont(theme.font(13))
        p.drawText(QRectF(r.left() + 16, r.top() + 42, r.width() - 32, 22), Qt.AlignHCenter, self.text)
