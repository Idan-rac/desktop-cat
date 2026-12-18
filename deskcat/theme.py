"""Cozy colour palette and shared widget styles."""
from PySide6.QtGui import QColor, QFont

CREAM = "#FFF7EC"
CARD = "#FFFFFF"
BORDER = "#EAD9C3"
TEXT = "#5B4636"
MUTED = "#9C8573"
FOCUS = "#E8913A"
FOCUS_DARK = "#D27A22"
FOCUS_SOFT = "#FFF0DE"
BREAK = "#6FAE7A"
BREAK_DARK = "#5A9665"
PAUSED = "#B3A497"
FONT_FAMILY = "Segoe UI"


def font(px: int, bold: bool = False) -> QFont:
    f = QFont(FONT_FAMILY)
    f.setPixelSize(px)
    f.setBold(bold)
    return f


def phase_color(phase: str, paused: bool = False) -> QColor:
    if paused:
        return QColor(PAUSED)
    return QColor(BREAK if phase == "break" else FOCUS)


def mmss(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 60:02d}:{s % 60:02d}"


BUTTONS = f"""
QPushButton#primary {{
    background: {FOCUS}; color: white; border: none; border-radius: 12px;
    padding: 10px 16px; font-size: 14px; font-weight: 700;
}}
QPushButton#primary:hover {{ background: {FOCUS_DARK}; }}
QPushButton#primary[phase="break"] {{ background: {BREAK}; }}
QPushButton#primary[phase="break"]:hover {{ background: {BREAK_DARK}; }}
QPushButton#secondary {{
    background: {CARD}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 12px;
    padding: 9px 14px; font-size: 13px;
}}
QPushButton#secondary:hover {{ background: {FOCUS_SOFT}; }}
"""
