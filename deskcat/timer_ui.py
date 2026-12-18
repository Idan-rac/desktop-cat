"""Cozy focus timer: a panel to pick and control the timer, and a small countdown pill above the cat."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton,
    QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from . import theme
from .theme import BORDER, CARD, CREAM, FOCUS, FOCUS_SOFT, MUTED, TEXT, mmss
from .widgets import OVERLAY_FLAGS

PRESETS = [  # key, label, focus min, break min
    ("short", "Short", 25, 5),
    ("medium", "Medium", 50, 10),
    ("long", "Long", 90, 15),
]

PANEL_STYLE = f"""
QFrame#panel {{ background: {CREAM}; border: 1px solid {BORDER}; border-radius: 20px; }}
QLabel {{ color: {TEXT}; background: transparent; }}
QLabel#title {{ font-size: 20px; font-weight: 700; }}
QLabel#subtitle, QLabel#hint {{ color: {MUTED}; font-size: 12px; }}
QLabel#time {{ font-size: 56px; font-weight: 700; }}
QLabel#phase {{ font-size: 15px; font-weight: 700; }}
QPushButton#preset {{
    background: {CARD}; color: {TEXT}; border: 2px solid {BORDER}; border-radius: 14px;
    padding: 10px 14px; text-align: left; font-size: 13px;
}}
QPushButton#preset:hover {{ border-color: #E9C9A0; }}
QPushButton#preset:checked {{ border-color: {FOCUS}; background: {FOCUS_SOFT}; }}
QPushButton#close {{ background: transparent; border: none; color: {MUTED}; font-size: 20px; padding: 0 4px; }}
QPushButton#close:hover {{ color: {TEXT}; }}
QSpinBox {{
    background: {CARD}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 4px 6px; font-size: 13px; min-width: 56px;
}}
""" + theme.BUTTONS


def _button(text: str, name: str) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    return b


def _label(text: str, name: str = "") -> QLabel:
    lab = QLabel(text)
    if name:
        lab.setObjectName(name)
    return lab


class ProgressBar(QWidget):
    def __init__(self, height: int = 10):
        super().__init__()
        self.value = 0.0
        self.color = QColor(FOCUS)
        self.setFixedHeight(height)

    def set(self, value: float, color: QColor) -> None:
        self.value, self.color = value, color
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())
        radius = self.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(BORDER))
        p.drawRoundedRect(r, radius, radius)
        if self.value > 0:
            p.setBrush(self.color)
            p.drawRoundedRect(QRectF(0, 0, max(self.height(), r.width() * self.value), r.height()), radius, radius)


class TimerPanel(QWidget):
    """Small floating window: pick a rhythm, then watch / pause / stop the countdown."""

    def __init__(self, focus, config, icon_fn):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Focus timer")
        self.focus = focus
        self.config = config
        self.icon_fn = icon_fn
        self._drag: QPoint | None = None
        self._actions = [None, None]

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        self.frame = QFrame()
        self.frame.setObjectName("panel")
        shadow = QGraphicsDropShadowEffect(self.frame)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(80, 50, 20, 70))
        self.frame.setGraphicsEffect(shadow)
        outer.addWidget(self.frame)
        self.setStyleSheet(PANEL_STYLE)
        self.setFont(theme.font(13))

        lay = QVBoxLayout(self.frame)
        lay.setContentsMargins(22, 16, 22, 22)
        lay.setSpacing(12)

        # header: cat icon + title + close
        head = QHBoxLayout()
        self.icon = QLabel()
        head.addWidget(self.icon)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        self.title = _label("Focus time", "title")
        self.subtitle = _label("Pick a rhythm. I'll keep you company.", "subtitle")
        titles.addWidget(self.title)
        titles.addWidget(self.subtitle)
        head.addLayout(titles, 1)
        close = _button("×", "close")
        close.clicked.connect(self.hide)
        head.addWidget(close, 0, Qt.AlignTop)
        lay.addLayout(head)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_setup())
        self.stack.addWidget(self._build_running())
        lay.addWidget(self.stack)

        self.setFixedWidth(380)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(500)
        focus.changed.connect(self.refresh)
        self.refresh()

    # ------------------------------------------------------------ setup page
    def _build_setup(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.preset_group = QButtonGroup(page)
        self.preset_buttons: dict[str, QPushButton] = {}
        for key, label, f, b in PRESETS:
            btn = _button(f"{label}\n{f} min focus  ·  {b} min break", "preset")
            btn.setCheckable(True)
            self.preset_group.addButton(btn)
            self.preset_buttons[key] = btn
            lay.addWidget(btn)
        custom = _button("Custom\nChoose your own times", "preset")
        custom.setCheckable(True)
        self.preset_group.addButton(custom)
        self.preset_buttons["custom"] = custom
        lay.addWidget(custom)

        self.custom_row = QWidget()
        row = QHBoxLayout(self.custom_row)
        row.setContentsMargins(6, 2, 6, 2)
        self.focus_spin = QSpinBox()
        self.focus_spin.setRange(1, 240)
        self.focus_spin.setValue(int(self.config.data["focus_minutes"]))
        self.break_spin = QSpinBox()
        self.break_spin.setRange(1, 60)
        self.break_spin.setValue(int(self.config.data["break_minutes"]))
        for text, spin in (("Focus", self.focus_spin), ("Break", self.break_spin)):
            row.addWidget(_label(text))
            row.addWidget(spin)
            row.addWidget(_label("min", "hint"))
            row.addSpacing(10)
        row.addStretch(1)
        lay.addWidget(self.custom_row)

        self.preset_group.buttonClicked.connect(lambda _b: self._sync_custom_row())
        self.preset_buttons.get(self.config.data.get("timer_preset", "short"), self.preset_buttons["short"]).setChecked(True)
        self._sync_custom_row()

        lay.addSpacing(6)
        start = _button("Start focusing", "primary")
        start.clicked.connect(self._start)
        lay.addWidget(start)
        return page

    def _selected_preset(self) -> str:
        for key, btn in self.preset_buttons.items():
            if btn.isChecked():
                return key
        return "short"

    def _sync_custom_row(self) -> None:
        self.custom_row.setVisible(self._selected_preset() == "custom")
        self.adjustSize()

    def _start(self) -> None:
        key = self._selected_preset()
        if key == "custom":
            f, b = self.focus_spin.value(), self.break_spin.value()
            self.config.set("focus_minutes", f)
            self.config.set("break_minutes", b)
        else:
            _, _, f, b = next(p for p in PRESETS if p[0] == key)
        self.config.set("timer_preset", key)
        self.focus.start(f, b)

    # ---------------------------------------------------------- running page
    def _build_running(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(6)
        self.phase_label = _label("", "phase")
        self.phase_label.setAlignment(Qt.AlignHCenter)
        self.time_label = _label("00:00", "time")
        self.time_label.setAlignment(Qt.AlignHCenter)
        self.bar = ProgressBar()
        self.hint = _label("", "hint")
        self.hint.setAlignment(Qt.AlignHCenter)
        lay.addWidget(self.phase_label)
        lay.addWidget(self.time_label)
        lay.addWidget(self.bar)
        lay.addWidget(self.hint)
        lay.addSpacing(8)
        row = QHBoxLayout()
        self.btn_a = _button("", "primary")
        self.btn_b = _button("", "secondary")
        self.btn_a.clicked.connect(lambda: self._run_action(0))
        self.btn_b.clicked.connect(lambda: self._run_action(1))
        row.addWidget(self.btn_a, 1)
        row.addWidget(self.btn_b, 1)
        lay.addLayout(row)
        return page

    def _run_action(self, i: int) -> None:
        action = self._actions[i]
        if action:
            action()
        self.refresh()

    def _set_buttons(self, a: tuple[str, object], b: tuple[str, object], phase: str) -> None:
        self.btn_a.setText(a[0])
        self.btn_b.setText(b[0])
        self._actions = [a[1], b[1]]
        if self.btn_a.property("phase") != phase:
            self.btn_a.setProperty("phase", phase)
            self.btn_a.style().unpolish(self.btn_a)
            self.btn_a.style().polish(self.btn_a)

    # ---------------------------------------------------------------- refresh
    def refresh(self) -> None:
        f = self.focus
        self.icon.setPixmap(self.icon_fn(40))
        if f.phase == "idle":
            self.stack.setCurrentIndex(0)
            self.title.setText("Focus time")
            self.subtitle.setText("Pick a rhythm. I'll keep you company.")
            return

        self.stack.setCurrentIndex(1)
        color = theme.phase_color(f.phase, f.paused)
        self.phase_label.setStyleSheet(f"color: {color.name()};")
        pause = ("Resume", f.resume) if f.paused else ("Pause", f.pause)

        if f.phase == "focus":
            self.title.setText("Focusing")
            self.subtitle.setText("I'll keep distractions away.")
            self.phase_label.setText("Paused" if f.paused else "Focus")
            self.hint.setText(f"Then a {f.break_minutes} minute break")
            self._set_buttons(pause, ("Stop", f.stop), "focus")
        elif f.phase == "break":
            self.title.setText("Break time")
            self.subtitle.setText("Stretch, drink water, rest your eyes.")
            self.phase_label.setText("Paused" if f.paused else "Break")
            self.hint.setText("Back to focus after this")
            self._set_buttons(pause, ("Skip break", f.stop), "break")
        else:  # focus_done
            self.title.setText("Time's up!")
            self.subtitle.setText(f"{f.focus_minutes} minutes of focus. Nice work.")
            self.phase_label.setText("Done")
            self.hint.setText("Ready for your break?")
            self._set_buttons((f"Start {f.break_minutes} min break", f.start_break),
                              ("5 more minutes", lambda: f.extend(5)), "break")
        self.time_label.setText(mmss(f.remaining()))
        self.bar.set(1.0 if f.phase == "focus_done" else f.progress(), color)

    # ------------------------------------------------------------- show / drag
    def open_near(self, x: float, y: float) -> None:
        self.refresh()
        self.adjustSize()
        screen = self.screen().availableGeometry() if self.screen() else None
        px, py = int(x - self.width() / 2), int(y - self.height() - 10)
        if screen is not None:
            px = max(screen.left(), min(px, screen.right() - self.width()))
            py = max(screen.top(), min(py, screen.bottom() - self.height()))
        self.move(px, py)
        self.show()
        self.raise_()
        self.activateWindow()

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e) -> None:
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _e) -> None:
        self._drag = None


class TimerPill(QWidget):
    """Little countdown tag that floats above the cat while a timer runs."""

    clicked = Signal()
    W, H = 118, 34

    def __init__(self, focus):
        super().__init__(None, OVERLAY_FLAGS)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(self.W, self.H)
        self.focus = focus
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.start(500)

    def follow(self, cat_x: float, cat_top: float) -> None:
        self.move(int(cat_x - self.W / 2), int(cat_top - self.H + 4))

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _e) -> None:
        f = self.focus
        color = theme.phase_color(f.phase, f.paused)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(2, 2, self.W - 4, self.H - 4)
        p.setPen(QPen(color, 2))
        p.setBrush(QColor(CREAM))
        p.drawRoundedRect(r, 14, 14)
        # progress along the bottom edge
        inner = QRectF(r.left() + 10, r.bottom() - 6, r.width() - 20, 3)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(BORDER))
        p.drawRoundedRect(inner, 1.5, 1.5)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(inner.left(), inner.top(), inner.width() * f.progress(), inner.height()), 1.5, 1.5)
        # dot + text
        p.drawEllipse(QPointF(r.left() + 14, r.center().y() - 2), 4, 4)
        label = "Paused" if f.paused else ("Break" if f.phase == "break" else "Focus")
        p.setPen(QColor(TEXT))
        p.setFont(theme.font(13, bold=True))
        p.drawText(QRectF(r.left() + 22, r.top(), r.width() - 26, r.height() - 6), Qt.AlignVCenter | Qt.AlignLeft,
                   f"{label} {mmss(f.remaining())}")
