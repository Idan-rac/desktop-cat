"""Render every breed x pose to one PNG sheet, for visual checking.

Usage: python tools/render_sprites.py out.png
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from deskcat import sprites

app = QApplication(sys.argv)
poses = [("sit", "normal"), ("walk", "normal"), ("sleep", "sleep"), ("fall", "normal"),
         ("stretch", "normal"), ("sit", "angry"), ("sit", "happy")]
breeds = list(sprites.BREEDS)
cell_w, cell_h = 64 * 3, 60 * 3
img = QImage(cell_w * len(poses), cell_h * len(breeds), QImage.Format_ARGB32)
img.fill(QColor("#DDE6EE"))
p = QPainter(img)
for r, breed in enumerate(breeds):
    for c, (pose, mood) in enumerate(poses):
        p.save()
        p.translate(c * cell_w, r * cell_h)
        p.setPen(QColor("#9AA8B5"))
        p.drawLine(QPointF(0, cell_h * 58 / 60), QPointF(cell_w, cell_h * 58 / 60))
        sprites.draw_cat(p, cell_w, cell_h, breed, pose, frame=1, facing=1 if c % 2 == 0 else -1, mood=mood)
        overlay = {"sleep": "zz"}.get(pose) or {"angry": "angry", "happy": "heart"}.get(mood)
        if overlay:
            sprites.draw_overlay(p, cell_w, cell_h, overlay, 1 if c % 2 == 0 else -1, 0.3)
        p.restore()
p.end()
img.save(sys.argv[1] if len(sys.argv) > 1 else "sprites.png")
print("saved")
