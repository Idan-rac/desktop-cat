"""World model: what windows exist right now, where the floor is, user idle time."""
from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, QPoint
from PySide6.QtGui import QGuiApplication

from . import physics, winapi
from .physics import Rect



class World(QObject):
    def __init__(self, refresh_ms: int = 150):
        super().__init__()
        self.windows: list[Rect] = []
        self.idle_seconds: float = 0.0
        self.own_hwnds: set[int] = set()
        self.head_room: float = 70.0  # px needed above a window top; set from the cat height
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(refresh_ms)
        self.refresh()

    # --- refresh -----------------------------------------------------------
    def dpr(self) -> float:
        screen = QGuiApplication.primaryScreen()
        return screen.devicePixelRatio() if screen else 1.0

    def to_logical(self, info: winapi.WinInfo) -> Rect:
        d = self.dpr()
        return Rect(info.left / d, info.top / d, info.right / d, info.bottom / d, info.hwnd)

    def refresh(self) -> None:
        self.windows = [
            self.to_logical(w) for w in winapi.get_visible_windows() if w.hwnd not in self.own_hwnds
        ]
        self.idle_seconds = winapi.get_idle_seconds()

    def register_own(self, widget) -> None:
        self.own_hwnds.add(int(widget.winId()))

    # --- screens -----------------------------------------------------------
    def _screen_at_x(self, x: float):
        for s in QGuiApplication.screens():
            g = s.geometry()
            if g.left() <= x <= g.right():
                return s
        return QGuiApplication.primaryScreen()

    def floor_at(self, x: float) -> float:
        a = self._screen_at_x(x).availableGeometry()
        return float(a.top() + a.height())  # top edge of the taskbar

    def min_top_at(self, x: float) -> float:
        return float(self._screen_at_x(x).geometry().top() + self.head_room)

    def screen_center_x(self, x: float) -> float:
        return float(self._screen_at_x(x).availableGeometry().center().x())

    def screen_bounds_x(self, x: float) -> tuple[float, float]:
        g = self._screen_at_x(x).availableGeometry()
        return float(g.left()), float(g.left() + g.width())

    def virtual_rect(self):
        return QGuiApplication.primaryScreen().virtualGeometry()

    def top_of_screen_at(self, x: float) -> float:
        return float(self._screen_at_x(x).geometry().top())

    # --- queries used by the cat ------------------------------------------
    def ground(self, x: float, feet_y: float) -> tuple[float, int]:
        return physics.find_ground(x, feet_y, self.windows, self.floor_at(x), self.min_top_at(x))

    def jump_target(self, x: float, feet_y: float):
        return physics.find_jump_target(x, feet_y, self.windows, self.min_top_at(x))

    def live_rect(self, hwnd: int) -> Rect | None:
        """Fresh position of one window, read right now (used every frame while riding it)."""
        if not winapi.IS_WINDOWS:
            return self.rect(hwnd)
        info = winapi.get_window_rect(hwnd)
        if info is None:
            return None
        r = self.to_logical(info)
        self.windows = [r if w.hwnd == hwnd else w for w in self.windows]
        return r

    def rect(self, hwnd: int) -> Rect | None:
        for w in self.windows:
            if w.hwnd == hwnd:
                return w
        return None
