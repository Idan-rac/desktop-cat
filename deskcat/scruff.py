"""While you drag the cat: show it hanging from the scruff under the cursor, swinging as you move."""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from . import sprites
from .widgets import OVERLAY_FLAGS

TOP_PAD = 6          # px between the cursor tip and the top of the widget
SPRING = 55.0        # how strongly the swing returns to the target angle
DAMPING = 6.5        # how fast the swing calms down
SWING_PER_SPEED = 0.03   # degrees of lean per px/s of horizontal speed
MAX_ANGLE = 32.0

_anchors: dict[str, float] = {}
SPRITE_W = 192       # width of the walking/sitting sprite images
# sit-sprite px per scruff-image px. All scruff images share the same framing (head ~315 px wide),
# and the sitting cats' heads are ~70 px wide in their 192 px sprite, so 70/315 ~= 0.225.
HEAD_RATIO = 0.225


def scruff_pixmap(breed: str) -> QPixmap | None:
    return sprites._image(breed, "scruff")


def _anchor_x(breed: str, pix: QPixmap) -> float:
    """Horizontal position (0..1) of the pinch point: centre of the opaque pixels in the top rows."""
    if breed not in _anchors:
        img = pix.toImage()
        xs = [x for y in range(min(12, img.height())) for x in range(img.width())
              if img.pixelColor(x, y).alpha() > 60]
        _anchors[breed] = (sum(xs) / len(xs) / img.width()) if xs else 0.5
    return _anchors[breed]


class ScruffView(QWidget):
    def __init__(self):
        super().__init__(None, OVERLAY_FLAGS | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.pix: QPixmap | None = None
        self.anchor = 0.5
        self.cat_w = self.cat_h = 0.0
        self.cursor = QPoint()
        self.angle = 0.0
        self.ang_vel = 0.0
        self.speed = 0.0
        self._last_x = 0
        self._last_t = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    # --------------------------------------------------------------- public
    def start(self, breed: str, cat_window_width: float, cursor: QPoint) -> bool:
        """cat_window_width: width of the walking cat's window, so the hanging cat gets the same size."""
        pix = scruff_pixmap(breed)
        if pix is None:
            return False
        self.pix = pix
        self.anchor = _anchor_x(breed, pix)
        screen_px_per_sprite_px = cat_window_width / SPRITE_W
        self.cat_h = pix.height() * HEAD_RATIO * screen_px_per_sprite_px
        self.cat_w = self.cat_h * pix.width() / pix.height()
        # wide enough for the biggest swing: sin(42 deg) * height on each side, plus the body width
        reach = self.cat_h * math.sin(math.radians(MAX_ANGLE * 1.3)) + self.cat_w
        self.setFixedSize(int(2 * reach + 10), int(self.cat_h + TOP_PAD + 10))
        self.angle = self.ang_vel = self.speed = 0.0
        self.cursor = QPoint(cursor)
        self._last_x, self._last_t = cursor.x(), time.monotonic()
        self._place()
        self.show()
        self.raise_()
        self._timer.start(16)
        return True

    def move_to(self, cursor: QPoint) -> None:
        self.cursor = QPoint(cursor)
        self._place()

    def stop(self) -> None:
        self._timer.stop()
        self.hide()

    @property
    def feet_offset(self) -> float:
        """Distance from the cursor down to the cat's hind paws (used when you let go)."""
        return self.cat_h * 0.78

    # -------------------------------------------------------------- internal
    def _place(self) -> None:
        self.move(int(self.cursor.x() - self.width() / 2), int(self.cursor.y() - TOP_PAD))

    def _tick(self) -> None:
        now = time.monotonic()
        dt = max(1e-3, min(0.05, now - self._last_t))
        raw = (self.cursor.x() - self._last_x) / dt
        self.speed += (raw - self.speed) * min(1.0, dt * 12)   # smooth the cursor speed
        self._last_x, self._last_t = self.cursor.x(), now
        # moving right -> the body lags behind on the left -> clockwise (positive) angle
        target = max(-MAX_ANGLE, min(MAX_ANGLE, self.speed * SWING_PER_SPEED))
        acc = SPRING * (target - self.angle) - DAMPING * self.ang_vel
        self.ang_vel += acc * dt
        self.angle = max(-MAX_ANGLE * 1.3, min(MAX_ANGLE * 1.3, self.angle + self.ang_vel * dt))
        self.update()

    def paintEvent(self, _e) -> None:
        if self.pix is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.translate(self.width() / 2, TOP_PAD)
        p.rotate(self.angle)
        p.drawPixmap(QRectF(-self.cat_w * self.anchor, 0, self.cat_w, self.cat_h), self.pix, QRectF(self.pix.rect()))
