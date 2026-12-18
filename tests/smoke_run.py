"""Headless smoke test: boot the full app with fake windows, simulate time, check behaviour.

Usage: QT_QPA_PLATFORM=offscreen python tests/smoke_run.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = "/tmp/deskcat-test"

from deskcat import winapi

FAKE = [winapi.WinInfo(11, "Notes", 200, 600, 700, 900),
        winapi.WinInfo(22, "YouTube - Google Chrome", 0, 0, 800, 600)]
winapi.get_visible_windows = lambda: list(FAKE)
YOUTUBE = FAKE[1]
winapi.get_foreground_window = lambda: YOUTUBE

import main  # noqa: E402

app = main.App()
cat, world = app.cat, app.world
world.refresh()
geo = app.qt.primaryScreen().availableGeometry()
print("screen", geo, "windows", world.windows)

# 1) drop the cat above the Notes window -> it must land on top of it (y=600)
cat.x, cat.feet_y = 450, 100
cat.jumping = True
cat._start_air(0, 0)
for _ in range(90):
    cat._tick(1/30)
print("landed state", cat.state, "feet", cat.feet_y, "platform", cat.platform_hwnd)
assert cat.feet_y == 600 and cat.platform_hwnd == 11, "should stand on Notes"

# 2) move the window -> cat rides along
FAKE[0] = winapi.WinInfo(11, "Notes", 260, 650, 760, 950)
world.refresh()
x_before = cat.x
cat._tick(1/30)
print("after window move feet", cat.feet_y, "dx", cat.x - x_before)
assert cat.feet_y == 650 and abs(cat.x - x_before - 60) < 1e-6

# 3) minimize the window -> cat falls to the floor, angry
FAKE.pop(0)
world.refresh()
for _ in range(120):
    cat._tick(1/30)
floor = geo.top() + geo.height()
print("after minimize feet", cat.feet_y, "floor", floor)
assert cat.feet_y == floor

# 3b) thrown from high up (not an intentional jump) -> lands angry
cat.feet_y = 100
cat.jumping = False
cat._start_air(0, 0)
for _ in range(120):
    cat._tick(1/30)
print("after big fall mood", cat.mood)
assert cat.feet_y == floor and cat.mood == "angry"

# 4) focus mode -> the YouTube window gets guarded
app.focus.start(25)
app.focus._check()
print("guard visible", app.guard.isVisible(), "cat paused", cat.paused, "geom", app.guard.geometry())
assert app.guard.isVisible() and cat.paused
for _ in range(5):
    app.guard.mousePressEvent(None)
print("after 5 clicks guard visible", app.guard.isVisible(), "cat paused", cat.paused)
assert not app.guard.isVisible() and not cat.paused
app.focus._check()
assert not app.guard.isVisible(), "pass should keep the guard away"

# 5) render a frame of each widget to make sure painting does not crash
from PySide6.QtGui import QPixmap  # noqa: E402
app.guard.resize(800, 600)
app.guard.grab().save("/tmp/deskcat_guard.png")
cat.grab().save("/tmp/deskcat_cat.png")
app.focus.stop()
# 6) focus -> break -> idle
import time as _t
app.focus.start(25, 10)
app.focus.end_time = _t.monotonic() - 1
app.focus._check()
print("phase after focus", app.focus.phase, "break min", app.focus.break_minutes)
assert app.focus.phase == "break" and app.focus.break_minutes == 10
app.focus.end_time = _t.monotonic() - 1
app.focus._check()
assert app.focus.phase == "idle"

# 7) menu texts are English and refresh in every phase
app._refresh_menu(); print("menu:", app.focus_action.text(), "|", app.status_action.text())
app.focus.start_break(5); app._refresh_menu(); print("menu:", app.focus_action.text(), "|", app.status_action.text())
app.focus.stop()

# 8) custom minutes sync
app.config.set("focus_minutes", 37)
app._sync_minutes_group("focus_minutes", app.focus_group, app.focus_group.actions()[-1])
print("custom label:", app.focus_group.checkedAction().text())
assert app.focus_group.checkedAction().text() == "Custom (37 min)..."
app.config.set("focus_minutes", 50)
app._sync_minutes_group("focus_minutes", app.focus_group, app.focus_group.actions()[-1])
assert app.focus_group.checkedAction().data() == 50

# 9) sizes
for _, v in main.SCALES:
    app._set_scale(v); print("scale", v, "window", cat.width(), "x", cat.height(), "head room", world.head_room)
print("SMOKE OK")
