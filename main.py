"""Desktop Cat - entry point. Run: python main.py"""
import sys

from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction, QActionGroup, QIcon
from PySide6.QtWidgets import QApplication, QInputDialog, QMenu, QSystemTrayIcon

from deskcat import sprites
from deskcat.cat_window import CatWindow
from deskcat.config import Config
from deskcat.focus import BreakReminder, FocusController
from deskcat.peek import PeekCat
from deskcat.sounds import Sounds
from deskcat.theme import mmss
from deskcat.timer_ui import TimerPanel, TimerPill
from deskcat.widgets import GuardOverlay
from deskcat.world import World

SCALES = [("Small", 2.0), ("Medium", 2.5), ("Large", 3.0)]
REMINDER_OPTIONS = [30, 50, 90]       # minutes of continuous work before a reminder


class App:
    def __init__(self, ask_name: bool = True):
        self.qt = QApplication.instance() or QApplication(sys.argv)
        self.qt.setQuitOnLastWindowClosed(False)

        self.config = Config()
        self._migrate_config()
        self.world = World()
        self.cat = CatWindow(self.world, self.config)
        self.focus = FocusController(self.world, self.config)
        self.reminder = BreakReminder(self.world, self.config)
        self.guard = GuardOverlay(self.config, self.focus.remaining)
        self.pill = TimerPill(self.focus)
        self.cat.pill = self.pill
        self.panel = TimerPanel(self.focus, self.config,
                                lambda size: sprites.make_icon_pixmap(self.config.data["breed"], size))
        self.peek = PeekCat(self.config)
        self.sounds = Sounds(self.config)
        self._peek_actions = (None, None)

        self.menu = self._build_menu()
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(QIcon(sprites.make_icon_pixmap(self.config.data["breed"])))
            self.tray.setToolTip("Desktop Cat")
            self.tray.setContextMenu(self.menu)
            self.tray.activated.connect(self._on_tray_activated)
            self.tray.show()

        self._wire()
        for widget in (self.cat, self.cat.bubble, self.guard, self.pill, self.panel, self.peek):
            widget.winId()  # force native handle so the world can ignore our own windows
            self.world.register_own(widget)
        self.cat.show()
        if ask_name and not self.config.data["user_name"]:
            QTimer.singleShot(1500, self._ask_name)

    def _migrate_config(self):
        d = self.config.data
        if d["breed"] not in sprites.BREEDS:            # e.g. old "white" from v0.1
            self.config.set("breed", "orange")
        if d["scale"] not in [v for _, v in SCALES]:    # old sizes 1.0 / 1.5 / 2.0
            self.config.set("scale", 2.5)

    @property
    def name_suffix(self) -> str:
        name = self.config.data["user_name"].strip()
        return f", {name}" if name else ""

    # ----------------------------------------------------------------- wiring
    def _wire(self):
        f = self.focus
        self.cat.menu_requested.connect(lambda pos: self.menu.popup(pos))
        self.cat.petted.connect(self.sounds.purr)
        self.pill.clicked.connect(self.open_panel)

        f.changed.connect(self._update_pill)
        f.started.connect(lambda fm, bm: self.sounds.meow())
        f.started.connect(lambda fm, bm: (self.panel.hide(),
                                          self.cat.say(f"{fm} minutes of focus.\nI've got your back.", 4)))
        f.stopped.connect(self._on_stopped)
        f.guard_needed.connect(self._on_guard_needed)
        f.guard_cleared.connect(lambda: (self.guard.hide(), self.cat.resume(), self._update_pill()))
        f.focus_finished.connect(self._on_focus_finished)
        f.break_started.connect(self._on_break_started)
        f.break_finished.connect(self._on_break_finished)
        self.guard.dismissed.connect(self._on_guard_dismissed)

        self.peek.primary.connect(lambda: self._run_peek_action(0))
        self.peek.secondary.connect(lambda: self._run_peek_action(1))
        self.peek.closed.connect(self._on_peek_closed)

        self.reminder.remind.connect(self._on_break_reminder)

    def _update_pill(self):
        self.pill.setVisible(self.focus.running and not self.cat.paused)
        self.cat._place()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.open_panel()

    def open_panel(self):
        self.panel.open_near(self.cat.x, self.cat.feet_y - self.cat.height())

    def _on_stopped(self):
        self.guard.hide()
        self.peek.dismiss()
        self.cat.resume()
        self._update_pill()
        self.cat.say("Timer stopped.", 3)

    def _on_guard_needed(self, rect, hwnd):
        self.cat.hide_for_guard()
        self.guard.show_on(rect, hwnd)

    def _on_guard_dismissed(self, hwnd):
        self.focus.grant_pass(hwnd)
        self.cat.resume()
        self._update_pill()
        minutes = self.config.data["guard_pass_minutes"]
        self.cat.say(f"Fine... only {minutes} minutes.", 3)

    def _on_break_started(self, minutes):
        self.reminder.reset()
        self.panel.hide()
        self.cat.say(f"Break time{self.name_suffix}.\nSee you in {minutes} minutes.", 4)

    # ------------------------------------------------------------ peek moment
    def _show_peek(self, title, text, primary, secondary, phase):
        self.guard.hide()
        self.cat.hide_for_guard()  # the small cat steps aside while the big one talks
        self._peek_actions = (primary[1], secondary[1])
        floor = self.world.floor_at(self.cat.x)
        center = self.world.screen_center_x(self.cat.x)
        self.peek.show_message(title, text, primary[0], secondary[0], floor, center, phase)
        self.sounds.meow()

    def _run_peek_action(self, i):
        action = self._peek_actions[i]
        if action is not None:
            action()

    def _on_focus_finished(self, focus_minutes, break_minutes):
        self._show_peek(
            f"Time's up{self.name_suffix}!",
            f"{focus_minutes} minutes of focus. Time for a {break_minutes} minute break.",
            ("Start break", self.focus.start_break),
            ("5 more minutes", lambda: self.focus.extend(5)),
            "break",
        )

    def _on_break_finished(self):
        self.reminder.reset()
        self._show_peek(
            f"Break's over{self.name_suffix}!",
            "Ready for another round?",
            ("Start focus", self.focus.start),
            ("Not now", None),
            "focus",
        )

    def _on_peek_closed(self):
        self.cat.resume()
        self._update_pill()

    def _on_break_reminder(self, minutes):
        if self.focus.phase != "idle":
            return
        self.cat.go_center_and_stretch(
            f"{minutes} minutes without a break{self.name_suffix}.\nStand up, drink water, rest your eyes.")

    # ------------------------------------------------------------------- menu
    def _build_menu(self) -> QMenu:
        menu = QMenu()

        self.status_action = QAction("", menu)
        self.status_action.setEnabled(False)
        menu.addAction(self.status_action)
        timer_action = QAction("Focus timer...", menu)
        timer_action.triggered.connect(self.open_panel)
        menu.addAction(timer_action)
        self.stop_action = QAction("Stop timer", menu)
        self.stop_action.triggered.connect(self.focus.stop)
        menu.addAction(self.stop_action)
        menu.addSeparator()

        reminder_menu = menu.addMenu("Break reminder")
        enabled = QAction("Enabled", reminder_menu, checkable=True)
        enabled.setChecked(self.config.data["break_reminder_enabled"])
        enabled.toggled.connect(lambda on: self.config.set("break_reminder_enabled", on))
        reminder_menu.addAction(enabled)
        reminder_menu.addSeparator()
        self.reminder_group = self._minutes_menu(reminder_menu, REMINDER_OPTIONS, "work_minutes_before_reminder",
                                                 "Remind me after", label="After {} min of work")
        menu.addSeparator()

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

        sound_action = QAction("Sounds", menu, checkable=True)
        sound_action.setChecked(self.config.data["sound_enabled"])
        sound_action.toggled.connect(self._set_sound)
        menu.addAction(sound_action)

        name_action = QAction("Your name...", menu)
        name_action.triggered.connect(self._ask_name)
        menu.addAction(name_action)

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

    def _sync_minutes_group(self, key, group, custom):
        current = int(self.config.data[key])
        preset = next((a for a in group.actions() if a.data() == current), None)
        (preset or custom).setChecked(True)
        custom.setText("Custom..." if preset else f"Custom ({current} min)...")

    def _ask_custom(self, key, title, group, custom):
        value, ok = QInputDialog.getInt(None, title, "Minutes (1-240):", int(self.config.data[key]), 1, 240, 1)
        if ok:
            self.config.set(key, value)
        self._sync_minutes_group(key, group, custom)

    def _ask_name(self):
        name, ok = QInputDialog.getText(None, "Desktop Cat", "Hi! What should I call you?",
                                        text=self.config.data["user_name"])
        if ok:
            self.config.set("user_name", name.strip())
            if name.strip():
                self.cat.say(f"Nice to meet you, {name.strip()}!", 4)

    def _refresh_menu(self):
        f = self.focus
        if f.phase in ("focus", "break"):
            label = "Paused" if f.paused else f.phase.capitalize()
            self.status_action.setText(f"{label} - {mmss(f.remaining())} left")
        elif f.phase == "focus_done":
            self.status_action.setText("Focus done - waiting for you")
        else:
            self.status_action.setText("No timer running")
        self.stop_action.setVisible(f.phase != "idle")

    def _set_breed(self, key):
        self.config.set("breed", key)
        self.cat.set_breed(key)
        if self.tray:
            self.tray.setIcon(QIcon(sprites.make_icon_pixmap(key)))
        self.panel.refresh()

    def _set_sound(self, on):
        self.config.set("sound_enabled", on)
        if not on:
            self.sounds.stop_all()

    def _set_scale(self, value):
        self.config.set("scale", value)
        self.cat.set_scale(value)

    def run(self) -> int:
        return self.qt.exec()


if __name__ == "__main__":
    sys.exit(App().run())
