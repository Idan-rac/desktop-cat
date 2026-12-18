"""Headless smoke test: boot the full app with fake windows, simulate time, check behaviour.

Usage: QT_QPA_PLATFORM=offscreen python tests/smoke_run.py [screenshot_dir]
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = "/tmp/deskcat-test"
SHOTS = sys.argv[1] if len(sys.argv) > 1 else "/tmp"

from deskcat import winapi

FAKE = [winapi.WinInfo(11, "Notes", 200, 600, 700, 900),
        winapi.WinInfo(22, "YouTube - Google Chrome", 0, 0, 800, 600)]
YOUTUBE = FAKE[1]
winapi.get_visible_windows = lambda: list(FAKE)
winapi.get_foreground_window = lambda: YOUTUBE

from PySide6.QtWidgets import QApplication  # noqa: E402

import main  # noqa: E402

app = main.App(ask_name=False)
app.config.set("user_name", "Idan")
cat, world, focus = app.cat, app.world, app.focus
world.refresh()
geo = app.qt.primaryScreen().availableGeometry()
floor = geo.top() + geo.height()


def pump(ms=0):
    end = time.monotonic() + ms / 1000
    while True:
        QApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


# 1) landing on a window, riding it, falling when it disappears
cat.x, cat.feet_y = 450, 100
cat.jumping = True
cat._start_air(0, 0)
for _ in range(90):
    cat._tick(1 / 30)
assert cat.feet_y == 600 and cat.platform_hwnd == 11, "should stand on Notes"
FAKE[0] = winapi.WinInfo(11, "Notes", 260, 650, 760, 950)
world.refresh()
x_before = cat.x
cat._tick(1 / 30)
assert cat.feet_y == 650 and abs(cat.x - x_before - 60) < 1e-6, "should ride the window"
FAKE.pop(0)
world.refresh()
for _ in range(120):
    cat._tick(1 / 30)
assert cat.feet_y == floor
print("1) physics OK")

# 2) panel: start a Medium preset
app.open_panel()
app.panel.preset_buttons["medium"].click()
app.panel.grab().save(f"{SHOTS}/panel_setup.png")
app.panel._start()
assert focus.phase == "focus" and focus.focus_minutes == 50 and focus.break_minutes == 10
assert app.pill.isVisible() and not app.panel.isVisible()
print("2) preset start OK, pill visible")

# 3) guard on a distraction, 5 clicks to dismiss
focus._check()
assert app.guard.isVisible() and cat.paused and not app.pill.isVisible()
for _ in range(5):
    app.guard.mousePressEvent(None)
assert not app.guard.isVisible() and not cat.paused and app.pill.isVisible()
print("3) guard OK")

# 4) pause / resume keeps the remaining time
focus.end_time = time.monotonic() + 17 * 60 + 42
focus.pause()
left = focus.remaining()
pump(300)
assert abs(focus.remaining() - left) < 1e-6, "paused timer must not move"
app.open_panel()
app.panel.grab().save(f"{SHOTS}/panel_paused.png")
focus.resume()
app.panel.refresh()
app.panel.grab().save(f"{SHOTS}/panel_running.png")
cat._place()
app.pill.grab().save(f"{SHOTS}/pill.png")
app.panel.hide()
print("4) pause/resume OK")

# 5) focus ends -> peek with the name, buttons work
focus.end_time = time.monotonic() - 1
focus._check()
assert focus.phase == "focus_done" and app.peek.isVisible() and cat.paused
pump(900)  # rise animation
assert app.peek.bubble_visible
print("5) peek title:", app.peek.title)
assert "Idan" in app.peek.title
app.peek.grab().save(f"{SHOTS}/peek_done.png")
app.peek.btn_secondary.click()          # 5 more minutes
assert focus.phase == "focus" and abs(focus.remaining() - 300) < 2
pump(600)
assert not app.peek.isVisible() and not cat.paused
focus.end_time = time.monotonic() - 1
focus._check()
pump(900)
app.peek.btn_primary.click()            # start break
assert focus.phase == "break" and focus.break_minutes == 10
pump(600)
print("6) extend + start break OK")

# 7) break ends -> second peek, 'Not now' returns to idle
focus.end_time = time.monotonic() - 1
focus._check()
assert focus.phase == "idle" and app.peek.isVisible()
pump(900)
app.peek.grab().save(f"{SHOTS}/peek_break_over.png")
app.peek.btn_secondary.click()
pump(600)
assert not app.peek.isVisible() and not app.pill.isVisible() and not cat.paused
print("7) break over OK")

# 8) custom preset values saved
app.open_panel()
app.panel.preset_buttons["custom"].click()
app.panel.focus_spin.setValue(37)
app.panel.break_spin.setValue(8)
app.panel._start()
assert focus.focus_minutes == 37 and app.config.data["focus_minutes"] == 37
focus.stop()
print("8) custom OK")

# 9) menu + sizes
app._refresh_menu()
print("menu status:", app.status_action.text())
for _, v in main.SCALES:
    app._set_scale(v)
print("SMOKE OK")
