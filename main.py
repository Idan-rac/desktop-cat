"""Desktop Cat - entry point. Run: python main.py"""
import sys

from PySide6.QtGui import QAction, QActionGroup, QIcon
from PySide6.QtWidgets import QApplication, QInputDialog, QMenu, QSystemTrayIcon

from deskcat import sprites
from deskcat.cat_window import CatWindow
from deskcat.config import Config
from deskcat.focus import BreakReminder, FocusController
from deskcat.widgets import GuardOverlay
from deskcat.world import World

SCALES = [("Small", 2.0), ("Medium", 2.5), ("Large", 3.0)]
FOCUS_OPTIONS = [25, 50, 90]          # minutes
BREAK_OPTIONS = [5, 10, 15]           # minutes
REMINDER_OPTIONS = [30, 50, 90]       # minutes of continuous work before a reminder


def mmss(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60:02d}:{s % 60:02d}"


class App:
    def __init__(self):
        self.qt = QApplication(sys.argv)
        self.qt.setQuitOnLastWindowClosed(False)

        self.config = Config()
        self._migrate_config()
        self.world = World()
        self.cat = CatWindow(self.world, self.config)
        self.focus = FocusController(self.world, self.config)
        self.reminder = BreakReminder(self.world, self.config)
        self.guard = GuardOverlay(self.config, self.focus.remaining)

        self.menu = self._build_menu()
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(QIcon(sprites.make_icon_pixmap(self.config.data["breed"])))
            self.tray.setToolTip("Desktop Cat")
            self.tray.setContextMenu(self.menu)
            self.tray.show()

        self._wire()
        for widget in (self.cat, self.cat.bubble, self.guard):
            widget.winId()  # force native handle so the world can ignore our own windows
            self.world.register_own(widget)
        self.cat.show()

    def _migrate_config(self):
        d = self.config.data
        if d["breed"] not in sprites.BREEDS:            # e.g. old "white" from v0.1
            self.config.set("breed", "orange")
        if d["scale"] not in [v for _, v in SCALES]:    # old sizes 1.0 / 1.5 / 2.0
            self.config.set("scale", 2.5)

    # ----------------------------------------------------------------- wiring
    def _wire(self):
        self.cat.menu_requested.connect(lambda pos: self.menu.popup(pos))

        self.focus.started.connect(
            lambda f, b: self.cat.say(f"Focus: {f} min, then a {b} min break.\nI'm watching you.", 4))
        self.focus.stopped.connect(self._on_focus_stopped)
        self.focus.guard_needed.connect(self._on_guard_needed)
        self.focus.guard_cleared.connect(lambda: (self.guard.hide(), self.cat.resume()))
        self.focus.focus_finished.connect(self._on_focus_finished)
        self.focus.break_started.connect(lambda m: self.reminder.reset())
        self.focus.break_finished.connect(self._on_break_finished)
        self.guard.dismissed.connect(self._on_guard_dismissed)

        self.reminder.remind.connect(self._on_break_reminder)

    def _on_focus_stopped(self):
        self.guard.hide()
        self.cat.resume()
        self.cat.say("Timer stopped.", 3)

    def _on_guard_needed(self, rect, hwnd):
        self.cat.hide_for_guard()
        self.guard.show_on(rect, hwnd)

    def _on_guard_dismissed(self, hwnd):
        self.focus.grant_pass(hwnd)
        self.cat.resume()
        minutes = self.config.data["guard_pass_minutes"]
        self.cat.say(f"Fine... only {minutes} minutes.", 3)

    def _on_focus_finished(self, focus_minutes, break_minutes):
        self.guard.hide()
        self.cat.resume()
        self.cat.go_center_and_stretch(f"{focus_minutes} minutes of focus done!\nTake a {break_minutes} minute break.")

    def _on_break_finished(self):
        self.reminder.reset()
        self.cat.say("Break's over.\nBack to work!", 6)

    def _on_break_reminder(self, minutes):
        if self.focus.phase != "idle":
            return
        self.cat.go_center_and_stretch(
            f"{minutes} minutes of work without a break.\nStand up, drink water, look far away for 20 seconds.")

    # ------------------------------------------------------------------- menu
    def _build_menu(self) -> QMenu:
        menu = QMenu()

        # --- timer status + start/stop
        self.status_action = QAction("", menu)
        self.status_action.setEnabled(False)
        menu.addAction(self.status_action)
        self.focus_action = QAction("", menu)
        self.focus_action.triggered.connect(self._toggle_focus)
        menu.addAction(self.focus_action)
        self.break_now_action = QAction("Take a break now", menu)
        self.break_now_action.triggered.connect(lambda: self.focus.start_break())
        menu.addAction(self.break_now_action)

        # --- focus length
        self.focus_menu = menu.addMenu("Focus length")
        self.focus_group = self._minutes_menu(self.focus_menu, FOCUS_OPTIONS, "focus_minutes", "Focus length")
        # --- break length
        self.break_menu = menu.addMenu("Break length")
        self.break_group = self._minutes_menu(self.break_menu, BREAK_OPTIONS, "break_minutes", "Break length")
        menu.addSeparator()

        # --- break reminder
        reminder_menu = menu.addMenu("Break reminder")
        enabled = QAction("Enabled", reminder_menu, checkable=True)
        enabled.setChecked(self.config.data["break_reminder_enabled"])
        enabled.toggled.connect(lambda on: self.config.set("break_reminder_enabled", on))
        reminder_menu.addAction(enabled)
        reminder_menu.addSeparator()
        self._minutes_menu(reminder_menu, REMINDER_OPTIONS, "work_minutes_before_reminder",
                           "Remind me after", label="After {} min of work")
        menu.addSeparator()

        # --- cat
        breeds = menu.addMenu("Choose cat")
        group = QActionGroup(breeds)
        for key, b in sprites.BREEDS.items():
            act = QAction(QIcon(sprites.make_icon_pixmap(key, 32)), b["name"], breeds, checkable=True)
            act.setChecked(key == self.config.data["breed"])
            act.triggered.connect(lambda _=False, k=key: self._set_breed(k))
            group.addAction(act)
            breeds.addAction(act)

        sizes = menu.addMenu("Size")
        size_group = QActionGroup(sizes)
        for label, value in SCALES:
            act = QAction(label, sizes, checkable=True)
            act.setChecked(abs(value - self.config.data["scale"]) < 0.01)
            act.triggered.connect(lambda _=False, v=value: self._set_scale(v))
            size_group.addAction(act)
            sizes.addAction(act)

        menu.addSeparator()
        quit_action = QAction("Quit", menu)
        quit_action.triggered.connect(self.qt.quit)
        menu.addAction(quit_action)
        menu.aboutToShow.connect(self._refresh_menu)
        self._refresh_menu()
        return menu

    def _minutes_menu(self, menu: QMenu, options, key: str, title: str, label: str = "{} minutes"):
        """Radio list of preset minutes + 'Custom...'. The minutes are stored in each action's data()."""
        group = QActionGroup(menu)
        for minutes in options:
            act = QAction(label.format(minutes), menu, checkable=True)
            act.setData(minutes)
            act.triggered.connect(lambda _=False, m=minutes: self.config.set(key, m))
            group.addAction(act)
            menu.addAction(act)
        custom = QAction("Custom...", menu, checkable=True)
        custom.triggered.connect(lambda _=False: self._ask_custom(key, title, group, custom))
        group.addAction(custom)
        menu.addAction(custom)
        self._sync_minutes_group(key, group, custom)
        return group

    def _sync_minutes_group(self, key: str, group: QActionGroup, custom: QAction):
        current = int(self.config.data[key])
        preset = next((a for a in group.actions() if a.data() == current), None)
        (preset or custom).setChecked(True)
        custom.setText("Custom..." if preset else f"Custom ({current} min)...")

    def _ask_custom(self, key: str, title: str, group: QActionGroup, custom: QAction):
        value, ok = QInputDialog.getInt(None, title, "Minutes (1-240):", int(self.config.data[key]), 1, 240, 1)
        if ok:
            self.config.set(key, value)
        self._sync_minutes_group(key, group, custom)

    def _refresh_menu(self):
        phase = self.focus.phase
        if phase == "focus":
            self.status_action.setText(f"Focus - {mmss(self.focus.remaining())} left")
            self.focus_action.setText("Stop timer")
        elif phase == "break":
            self.status_action.setText(f"Break - {mmss(self.focus.remaining())} left")
            self.focus_action.setText("Stop timer")
        else:
            self.status_action.setText("No timer running")
            self.focus_action.setText(
                f"Start focus ({self.config.data['focus_minutes']} min + {self.config.data['break_minutes']} min break)")
        self.break_now_action.setVisible(phase == "idle")

    def _toggle_focus(self):
        if self.focus.phase == "idle":
            self.focus.start()
        else:
            self.focus.stop()
        self._refresh_menu()

    def _set_breed(self, key):
        self.config.set("breed", key)
        self.cat.set_breed(key)
        if self.tray:
            self.tray.setIcon(QIcon(sprites.make_icon_pixmap(key)))

    def _set_scale(self, value):
        self.config.set("scale", value)
        self.cat.set_scale(value)

    def run(self) -> int:
        return self.qt.exec()


if __name__ == "__main__":
    sys.exit(App().run())
