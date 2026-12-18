"""Cat drawing.

1. Image sprites from deskcat/assets/cats/<breed>_<pose>.png (192 x 180, paws at y = 174).
2. If an image is missing: procedural drawing with QPainter (fallback).

Design canvas is 64 x 60 (the image canvas is exactly 3x that). The cat itself is drawn in a 64 x 48 box shifted 12 px down,
so the top 12 px are free for overlays (hearts, Zz, "!"). Feet touch y = 58.
The cat faces right; facing left is a horizontal mirror.
"""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

ASSET_DIR = Path(__file__).parent / "assets" / "cats"

# Which way the cat looks in each image: 1 = right, -1 = left, 0 = towards the viewer (never flipped).
IMAGE_FACING = {"sit": 0, "angry": 0, "happy": 0, "walk1": -1, "walk2": -1, "sleep": 1, "stretch": 1}
_pixmaps: dict[str, QPixmap | None] = {}


def _image(breed: str, key: str) -> QPixmap | None:
    name = f"{breed}_{key}"
    if name not in _pixmaps:
        path = ASSET_DIR / f"{name}.png"
        pix = QPixmap(str(path)) if path.exists() else None
        _pixmaps[name] = pix if pix is not None and not pix.isNull() else None
    return _pixmaps[name]


def _image_key(pose: str, frame: int, mood: str) -> str:
    if pose == "sit":
        return mood if mood in ("angry", "happy") else "sit"
    if pose == "walk":
        return "walk1" if frame % 4 < 2 else "walk2"
    if pose == "fall":
        return "walk2"
    return pose  # sleep, stretch


def _draw_image(p: QPainter, width: float, height: float, pix: QPixmap, key: str, facing: int) -> None:
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    native = IMAGE_FACING.get(key, 0)
    if native != 0 and facing != native:
        p.translate(width, 0)
        p.scale(-1, 1)
    p.drawPixmap(QRectF(0, 0, width, height), pix, QRectF(pix.rect()))
    p.restore()

DESIGN_W, DESIGN_H, FEET_Y, CAT_OFFSET_Y = 64, 60, 58, 12

BREEDS: dict[str, dict] = {
    "orange":  {"name": "Orange Tabby", "body": "#E8913A", "accent": "#F6D7A7", "stripes": "#B8611C", "eye": "#5DAA3E"},
    "black":   {"name": "Black", "body": "#2B2B2E", "accent": "#3B3B40", "eye": "#E8C33A"},
    "gray":    {"name": "Russian Blue", "body": "#7D8B99", "accent": "#97A4B0", "eye": "#4CAF50"},
    "ragdoll": {"name": "Ragdoll", "body": "#F1E8DC", "accent": "#FFFFFF", "points": "#8A6A55", "eye": "#4A90D9"},
    "tuxedo":  {"name": "Tuxedo", "body": "#26262A", "accent": "#F4F1EC", "eye": "#9CCC65", "white_paws": True},
    "siamese": {"name": "Siamese", "body": "#EADBC4", "accent": "#F5EDE0", "points": "#5A4234", "eye": "#4A90D9"},
    "calico":  {"name": "Calico", "body": "#F4F1EC", "accent": "#FFFFFF", "patches": ["#E8913A", "#2B2B2E"], "eye": "#C9A227"},
}

OUTLINE = QColor(32, 26, 26)
EAR_INNER = QColor("#F2A7A0")
NOSE = QColor("#E57F86")


def _pen(width: float = 1.2, color: QColor = OUTLINE) -> QPen:
    pen = QPen(color, width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def _darker(hex_color: str, factor: int = 125) -> QColor:
    return QColor(hex_color).darker(factor)


def _point_color(b: dict) -> str:
    """Color for tail / legs / ears (siamese points)."""
    return b.get("points", b["body"])


# --- body parts ----------------------------------------------------------------

def _stroke_part(p: QPainter, path: QPainterPath, color: QColor, width: float) -> None:
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(width + 2.4))
    p.drawPath(path)
    p.setPen(_pen(width, color))
    p.drawPath(path)


def _tail(p: QPainter, b: dict, pts, width: float = 3.5) -> None:
    path = QPainterPath(QPointF(*pts[0]))
    path.cubicTo(QPointF(*pts[1]), QPointF(*pts[2]), QPointF(*pts[3]))
    _stroke_part(p, path, QColor(_point_color(b)), width)


def _leg(p: QPainter, b: dict, x0, y0, x1, y1, far: bool = False) -> None:
    color = QColor(_point_color(b))
    if far:
        color = color.darker(118)
    path = QPainterPath(QPointF(x0, y0))
    path.lineTo(QPointF(x1, y1))
    _stroke_part(p, path, color, 4.0)
    if b.get("white_paws") and not far:
        p.setPen(_pen(0.8))
        p.setBrush(QColor(b["accent"]))
        p.drawEllipse(QPointF(x1, y1 - 0.6), 2.3, 1.7)


def _body(p: QPainter, b: dict, rect: QRectF, chest_side: str = "right") -> None:
    path = QPainterPath()
    path.addEllipse(rect)
    p.setPen(_pen())
    p.setBrush(QColor(b["body"]))
    p.drawPath(path)

    p.save()
    p.setClipPath(path)
    p.setPen(Qt.NoPen)
    # belly / chest
    p.setBrush(QColor(b["accent"]))
    if chest_side == "right":
        p.drawEllipse(QRectF(rect.right() - rect.width() * 0.45, rect.center().y(), rect.width() * 0.5, rect.height() * 0.7))
    else:
        p.drawEllipse(QRectF(rect.left() + rect.width() * 0.25, rect.center().y() - rect.height() * 0.1, rect.width() * 0.5, rect.height() * 0.8))
    if "stripes" in b:
        p.setPen(_pen(1.6, QColor(b["stripes"])))
        for i in range(4):
            x = rect.left() + rect.width() * (0.2 + i * 0.16)
            p.drawLine(QPointF(x, rect.top() - 1), QPointF(x + 2, rect.top() + rect.height() * 0.45))
    if "patches" in b:
        p.setBrush(QColor(b["patches"][0]))
        p.drawEllipse(QRectF(rect.left() + rect.width() * 0.1, rect.top() - 2, rect.width() * 0.35, rect.height() * 0.55))
        p.setBrush(QColor(b["patches"][1]))
        p.drawEllipse(QRectF(rect.left() + rect.width() * 0.5, rect.top() - 3, rect.width() * 0.25, rect.height() * 0.45))
    p.restore()
    # redraw outline on top of the clipped details
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen())
    p.drawPath(path)


def _head(p: QPainter, b: dict, cx: float, cy: float, r: float, mood: str, blink: bool, face_dx: float = 0.15) -> None:
    ear_color = QColor(_point_color(b))
    ears = [
        [(cx - r * 0.9, cy - r * 0.3), (cx - r * 0.62, cy - r * 1.38), (cx - r * 0.08, cy - r * 0.86)],
        [(cx + r * 0.08, cy - r * 0.86), (cx + r * 0.62, cy - r * 1.38), (cx + r * 0.9, cy - r * 0.3)],
    ]
    for ear in ears:
        p.setPen(_pen())
        p.setBrush(ear_color)
        p.drawPolygon(QPolygonF([QPointF(*pt) for pt in ear]))
        (ax, ay), (bx, by), (qx, qy) = ear
        mx, my = (ax + bx + qx) / 3, (ay + by + qy) / 3
        inner = [QPointF(mx + (x - mx) * 0.5, my + (y - my) * 0.5) for x, y in ear]
        p.setPen(Qt.NoPen)
        p.setBrush(EAR_INNER)
        p.drawPolygon(QPolygonF(inner))

    head = QPainterPath()
    head.addEllipse(QPointF(cx, cy), r, r * 0.92)
    p.setPen(_pen())
    p.setBrush(QColor(b["body"]))
    p.drawPath(head)

    p.save()
    p.setClipPath(head)
    p.setPen(Qt.NoPen)
    fx = cx + r * face_dx
    if "points" in b:  # siamese mask
        p.setBrush(QColor(b["points"]))
        p.drawEllipse(QPointF(fx, cy + r * 0.35), r * 0.62, r * 0.55)
    if "patches" in b:
        p.setBrush(QColor(b["patches"][0]))
        p.drawEllipse(QPointF(cx - r * 0.6, cy - r * 0.6), r * 0.7, r * 0.6)
        p.setBrush(QColor(b["patches"][1]))
        p.drawEllipse(QPointF(cx + r * 0.75, cy - r * 0.7), r * 0.5, r * 0.45)
    if "stripes" in b:
        p.setPen(_pen(1.3, QColor(b["stripes"])))
        for dx in (-0.25, 0.0, 0.25):
            p.drawLine(QPointF(fx + r * dx, cy - r * 0.95), QPointF(fx + r * dx * 0.8, cy - r * 0.55))
    if b.get("white_paws"):  # tuxedo muzzle
        p.setBrush(QColor(b["accent"]))
        p.drawEllipse(QPointF(fx, cy + r * 0.5), r * 0.5, r * 0.4)
    p.restore()
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen())
    p.drawPath(head)

    _face(p, b, fx, cy, r, mood, blink)


def _face(p: QPainter, b: dict, fx: float, cy: float, r: float, mood: str, blink: bool) -> None:
    eye_y = cy - r * 0.05
    eyes = [fx - r * 0.38, fx + r * 0.38]
    line_color = QColor(230, 230, 230) if QColor(b["body"]).lightness() < 70 and "points" not in b else OUTLINE
    if mood in ("sleep",) or blink:
        p.setPen(_pen(1.1, line_color))
        for ex in eyes:
            path = QPainterPath(QPointF(ex - r * 0.18, eye_y))
            path.quadTo(QPointF(ex, eye_y + r * 0.16), QPointF(ex + r * 0.18, eye_y))
            p.drawPath(path)
    elif mood == "happy":
        p.setPen(_pen(1.1, line_color))
        for ex in eyes:
            path = QPainterPath(QPointF(ex - r * 0.18, eye_y + r * 0.06))
            path.quadTo(QPointF(ex, eye_y - r * 0.2), QPointF(ex + r * 0.18, eye_y + r * 0.06))
            p.drawPath(path)
    else:
        er = r * (0.25 if mood == "surprised" else 0.21)
        for ex in eyes:
            p.setPen(_pen(0.8))
            p.setBrush(QColor(b["eye"]))
            p.drawEllipse(QPointF(ex, eye_y), er, er)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(15, 15, 15))
            pw = er * (0.55 if mood == "surprised" else 0.3)
            p.drawEllipse(QPointF(ex, eye_y), pw, er * 0.85)
            p.setBrush(QColor(255, 255, 255))
            p.drawEllipse(QPointF(ex + er * 0.3, eye_y - er * 0.35), er * 0.22, er * 0.22)
        if mood == "angry":
            p.setPen(_pen(1.3, line_color))
            p.drawLine(QPointF(eyes[0] - r * 0.25, eye_y - r * 0.38), QPointF(eyes[0] + r * 0.18, eye_y - r * 0.2))
            p.drawLine(QPointF(eyes[1] + r * 0.25, eye_y - r * 0.38), QPointF(eyes[1] - r * 0.18, eye_y - r * 0.2))

    # nose + mouth
    ny = cy + r * 0.3
    p.setPen(Qt.NoPen)
    p.setBrush(NOSE)
    p.drawPolygon(QPolygonF([QPointF(fx - r * 0.12, ny), QPointF(fx + r * 0.12, ny), QPointF(fx, ny + r * 0.12)]))
    p.setPen(_pen(0.9, line_color))
    if mood == "yawn":
        p.setBrush(QColor("#8C2F39"))
        p.drawEllipse(QPointF(fx, ny + r * 0.38), r * 0.17, r * 0.24)
    else:
        path = QPainterPath(QPointF(fx - r * 0.2, ny + r * 0.22))
        path.quadTo(QPointF(fx - r * 0.1, ny + r * 0.3), QPointF(fx, ny + r * 0.12))
        path.quadTo(QPointF(fx + r * 0.1, ny + r * 0.3), QPointF(fx + r * 0.2, ny + r * 0.22))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
    # whiskers
    p.setPen(_pen(0.6, line_color))
    for side in (-1, 1):
        for dy in (-0.05, 0.12):
            p.drawLine(QPointF(fx + side * r * 0.35, ny + r * 0.1), QPointF(fx + side * r * 1.15, ny + r * (dy - 0.02)))


# --- poses (all in the 64 x 48 cat box, feet at y = 46) ------------------------

def _pose_walk(p, b, frame, mood, blink):
    swing = [-2.5, 0.0, 2.5, 0.0][frame % 4]
    sway = math.sin(frame * math.pi / 2) * 1.5
    _leg(p, b, 21, 32, 21 - swing, 45.5, far=True)
    _leg(p, b, 40, 32, 40 + swing, 45.5, far=True)
    _tail(p, b, [(15, 27), (5, 24), (3 + sway, 12), (9 + sway, 7)])
    _body(p, b, QRectF(13, 20, 35, 16))
    _leg(p, b, 18, 32, 18 + swing, 45.5)
    _leg(p, b, 43, 32, 43 - swing, 45.5)
    _head(p, b, 49, 17, 9, mood, blink, face_dx=0.3)


def _pose_sit(p, b, frame, mood, blink):
    puff = 6.0 if mood == "angry" else 3.5
    _tail(p, b, [(22, 45), (11, 47), (4, 42), (8, 33)], width=puff)
    _body(p, b, QRectF(15, 22, 28, 24), chest_side="center")
    p.setPen(_pen())
    p.setBrush(QColor(_point_color(b)))
    p.drawEllipse(QRectF(14, 40, 11, 6.5))  # back paw
    _leg(p, b, 31, 35, 31, 45.5)
    _leg(p, b, 37, 35, 37, 45.5)
    _head(p, b, 34, 15, 9.8, mood, blink, face_dx=0.1)


def _pose_sleep(p, b, frame, mood, blink):
    breathe = 0.7 if frame % 2 else 0.0
    _body(p, b, QRectF(9, 29 - breathe, 44, 17 + breathe), chest_side="center")
    _head(p, b, 45, 33, 8.5, "sleep", True, face_dx=0.05)
    _tail(p, b, [(11, 41), (12, 49), (38, 49), (47, 43)], width=4.0)


def _pose_fall(p, b, frame, mood, blink):
    _leg(p, b, 22, 30, 13, 40, far=True)
    _leg(p, b, 40, 30, 50, 39, far=True)
    _tail(p, b, [(15, 25), (9, 18), (10, 9), (13, 3)])
    _body(p, b, QRectF(13, 18, 35, 16))
    _leg(p, b, 19, 31, 15, 43)
    _leg(p, b, 43, 31, 47, 43)
    _head(p, b, 49, 15, 9, "surprised" if mood == "normal" else mood, False, face_dx=0.25)


def _pose_stretch(p, b, frame, mood, blink):
    _leg(p, b, 21, 30, 21, 45.5, far=True)
    _tail(p, b, [(14, 25), (8, 17), (12, 8), (18, 5)])
    p.save()
    p.translate(31, 32)
    p.rotate(14)
    _body(p, b, QRectF(-17, -8, 34, 15))
    p.restore()
    _leg(p, b, 25, 31, 25, 45.5)
    _leg(p, b, 41, 41, 55, 45.5, far=True)
    _leg(p, b, 43, 41, 59, 45.5)
    _head(p, b, 52, 35, 8.3, "yawn", True, face_dx=0.3)


POSES = {
    "walk": _pose_walk,
    "sit": _pose_sit,
    "sleep": _pose_sleep,
    "fall": _pose_fall,
    "stretch": _pose_stretch,
}


def draw_cat(p: QPainter, width: float, height: float, breed: str, pose: str,
             frame: int = 0, facing: int = 1, mood: str = "normal", blink: bool = False) -> None:
    key = _image_key(pose, frame, mood)
    pix = _image(breed, key)
    if pix is not None:
        _draw_image(p, width, height, pix, key, facing)
        return
    b = BREEDS.get(breed, BREEDS["orange"])
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(width / DESIGN_W, height / DESIGN_H)
    if facing < 0:
        p.translate(DESIGN_W, 0)
        p.scale(-1, 1)
    p.translate(0, CAT_OFFSET_Y)
    POSES.get(pose, _pose_sit)(p, b, frame, mood, blink)
    p.restore()


def draw_overlay(p: QPainter, width: float, height: float, kind: str, facing: int, t: float) -> None:
    """Symbols above the cat. Not mirrored, so text stays readable."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(width / DESIGN_W, height / DESIGN_H)
    if kind == "heart":
        cx, cy = 32 + 10 * facing, 9 - (t % 1.0) * 4
        path = QPainterPath(QPointF(cx, cy + 4))
        path.cubicTo(QPointF(cx - 7, cy - 1), QPointF(cx - 3, cy - 6), QPointF(cx, cy - 2))
        path.cubicTo(QPointF(cx + 3, cy - 6), QPointF(cx + 7, cy - 1), QPointF(cx, cy + 4))
        p.setPen(_pen(0.8, QColor("#8C1D2C")))
        p.setBrush(QColor("#E8455B"))
        p.drawPath(path)
    elif kind == "zz":
        x = 48 if facing > 0 else 10
        p.setPen(QColor(120, 145, 210))
        font = QFont("Segoe UI", 1)
        font.setPixelSize(7)
        font.setBold(True)
        p.setFont(font)
        bob = math.sin(t * 2) * 1.5
        p.drawText(QPointF(x, 22 + bob), "z")
        font.setPixelSize(9)
        p.setFont(font)
        p.drawText(QPointF(x + 5, 15 + bob), "Z")
    elif kind == "angry":
        x = 44 if facing > 0 else 14
        p.setPen(_pen(1.0, QColor("#8C1D2C")))
        p.setBrush(QColor("#E8455B"))
        p.drawRoundedRect(QRectF(x, 1, 5, 8), 1.5, 1.5)
        p.drawEllipse(QPointF(x + 2.5, 11.5), 1.8, 1.8)
    p.restore()


def make_icon_pixmap(breed: str, size: int = 64) -> QPixmap:
    icon = _image(breed, "icon")
    if icon is not None:
        return icon.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 24, size / 24)
    _head(p, BREEDS.get(breed, BREEDS["orange"]), 12, 13.5, 9, "normal", False, face_dx=0.0)
    p.end()
    return pix
