"""The cat: a transparent always-on-top window with a small behaviour state machine.

States: sit, walk, sleep, stretch, air (falling / jumping), dragged.
Coordinates: self.x = horizontal center of the cat, self.feet_y = y of its paws.
"""
from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QPainter
from PySide6.QtWidgets import QWidget

from . import sprites
from .scruff import ScruffView
from .widgets import OVERLAY_FLAGS, SpeechBubble

FPS = 60
GRAVITY = 1900.0          # px / s^2
WALK_SPEED = 75.0         # px / s
ANGRY_FALL_HEIGHT = 220   # px
JUMP_CLEARANCE = 25       # px above target at the top of the jump


class CatWindow(QWidget):
    petted = Signal()
    menu_requested = Signal(QPoint)

    def __init__(self, world, config):
        super().__init__(None, OVERLAY_FLAGS)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.world = world
        self.config = config
        self.breed = config.data["breed"]
        self.scale_ = 1.5
        self.set_scale(config.data["scale"])

        self.bubble = SpeechBubble()
        self.pill = None  # TimerPill, set by the app

        start_x = world.screen_center_x(0)
        self.x = start_x
        self.feet_y = world.top_of_screen_at(start_x) + 40
        self.vx = self.vy = 0.0
        self.air_start_y = self.feet_y
        self.jumping = False

        self.state = "air"
        self.state_time = 0.0
        self.next_decision = 2.0
        self.anim_time = 0.0
        self.facing = 1
        self.target_x: float | None = None
        self.on_arrive = None
        self.platform_hwnd = 0
        self.platform_rect = None

        self.mood = "normal"
        self.mood_until = 0.0
        self.overlay_kind = ""
        self.overlay_until = 0.0
        self.blink_until = 0.0
        self.next_blink = time.monotonic() + 3
        self.user_idle_before = 0.0
        self.paused = False

        self.press_global: QPoint | None = None
        self.drag_dx = self.drag_dy = 0.0
        self.drag_hist: list[tuple[float, float, float]] = []
        self.scruff = ScruffView()
        self.scruff_active = False

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(int(1000 / FPS))

    # ------------------------------------------------------------------ public
    def set_scale(self, scale: float) -> None:
        self.scale_ = float(scale)
        self.setFixedSize(int(sprites.DESIGN_W * self.scale_), int(sprites.DESIGN_H * self.scale_))
        self.world.head_room = self.height() + 10

    def set_breed(self, breed: str) -> None:
        self.breed = breed
        self.update()

    def say(self, text: str, seconds: float = 4.0) -> None:
        self.bubble.show_text(text, seconds)
        self._place()

    def pet(self) -> None:
        if self.state == "sleep":
            self._enter("sit")
        self._set_mood("happy", 1.5)
        self._set_overlay("heart", 1.5)
        self.petted.emit()

    def go_center_and_stretch(self, text: str) -> None:
        """Walk to the middle of the current screen, stretch, yawn and say `text`."""
        def arrive():
            self._enter("stretch")
            self.say(text, 8)

        if self.state in ("air", "dragged") or self.paused:
            self.say(text, 8)
            return
        self.walk_to(self.world.screen_center_x(self.x), arrive)

    def hide_for_guard(self) -> None:
        if not self.paused:
            self.paused = True
            self.bubble.hide()
            if self.pill is not None:
                self.pill.hide()
            self.hide()

    def resume(self) -> None:
        """Come back after guarding: drop in from the top of the screen."""
        if not self.paused:
            return
        self.paused = False
        self.feet_y = self.world.top_of_screen_at(self.x) + 40
        self.jumping = True  # no angry landing for an intentional drop-in
        self._start_air(0.0, 0.0)
        self._place()
        self.show()

    def walk_to(self, target_x: float, on_arrive=None) -> None:
        self.target_x = target_x
        self.on_arrive = on_arrive
        self._enter("walk")

    # ------------------------------------------------------------- main loop
    def _tick(self, dt: float | None = None) -> None:
        now = time.monotonic()
        if dt is None:  # real elapsed time, so a late timer does not slow the cat down
            dt = min(0.05, max(0.0, now - getattr(self, "_last_tick", now - 1.0 / FPS)))
        self._last_tick = now
        if self.paused:
            return
        self.anim_time += dt
        self.state_time += dt
        if now > self.next_blink:
            self.blink_until = now + 0.15
            self.next_blink = now + random.uniform(2.5, 6.0)

        if self.state == "dragged":
            pass  # position is set by mouse events
        elif self.state == "air":
            self._update_air(dt)
        else:
            self._ride_platform()
            ground_y, hwnd = self.world.ground(self.x, self.feet_y)
            if ground_y > self.feet_y + 2:
                self.jumping = False
                self._start_air(0.0, 0.0)  # platform vanished or we walked off an edge
            else:
                self.feet_y = ground_y
                self._set_platform(hwnd)
                self._update_ground(dt)

        self._clamp()
        self._place()
        self.update()

    def _enter(self, state: str) -> None:
        self.state = state
        self.state_time = 0.0
        if state == "sit":
            self.next_decision = random.uniform(2.0, 6.0)
        elif state == "sleep":
            self.next_decision = random.uniform(15.0, 45.0)

    def _set_mood(self, mood: str, seconds: float) -> None:
        self.mood, self.mood_until = mood, time.monotonic() + seconds

    def _set_overlay(self, kind: str, seconds: float) -> None:
        self.overlay_kind, self.overlay_until = kind, time.monotonic() + seconds

    # ---------------------------------------------------------------- physics
    def _set_platform(self, hwnd: int) -> None:
        if hwnd != self.platform_hwnd:
            self.platform_hwnd = hwnd
            self.platform_rect = self.world.rect(hwnd) if hwnd else None

    def _ride_platform(self) -> None:
        """If the window under the cat moved, move the cat with it."""
        if not self.platform_hwnd:
            return
        r = self.world.live_rect(self.platform_hwnd)
        if r is None:
            self.platform_hwnd, self.platform_rect = 0, None
            return
        old = self.platform_rect
        if old is not None and (r.left != old.left or r.top != old.top):
            self.x += r.left - old.left
            self.feet_y += r.top - old.top
        self.platform_rect = r

    def _start_air(self, vx: float, vy: float) -> None:
        self.state = "air"
        self.state_time = 0.0
        self.vx, self.vy = vx, vy
        self.air_start_y = self.feet_y
        self.platform_hwnd, self.platform_rect = 0, None

    def _update_air(self, dt: float) -> None:
        self.vy += GRAVITY * dt
        prev = self.feet_y
        self.x += self.vx * dt
        new = self.feet_y + self.vy * dt
        if self.vy > 0:
            ground_y, hwnd = self.world.ground(self.x, prev)
            if new >= ground_y:
                self.feet_y = ground_y
                self._land(hwnd)
                return
        self.feet_y = new

    def _land(self, hwnd: int) -> None:
        fall = self.feet_y - self.air_start_y
        self.vx = self.vy = 0.0
        self._set_platform(hwnd)
        if fall > ANGRY_FALL_HEIGHT and not self.jumping:
            self._set_mood("angry", 2.5)
            self._set_overlay("angry", 2.5)
        self.jumping = False
        self._enter("sit")

    def _jump_to(self, tx: float, ty: float) -> None:
        h = (self.feet_y - ty) + JUMP_CLEARANCE
        vy = -math.sqrt(2 * GRAVITY * h)
        t_total = (-vy / GRAVITY) + math.sqrt(2 * JUMP_CLEARANCE / GRAVITY)
        self.facing = 1 if tx > self.x else -1
        self.jumping = True
        self._start_air((tx - self.x) / t_total, vy)

    def _clamp(self) -> None:
        v = self.world.virtual_rect()
        half = self.width() / 2
        lo, hi = v.left() + half, v.left() + v.width() - half
        if self.x < lo or self.x > hi:
            self.x = min(max(self.x, lo), hi)
            self.vx = 0.0
            if self.state == "walk":
                self.target_x = None
        if self.feet_y > v.top() + v.height() + 200:  # lost below the screen: reset
            self.feet_y = self.world.top_of_screen_at(self.x) + 40
            self._start_air(0.0, 0.0)

    # --------------------------------------------------------------- behaviour
    def _update_ground(self, dt: float) -> None:
        idle = self.world.idle_seconds
        if self.state == "walk":
            if self.target_x is None:
                self._enter("sit")
            else:
                d = self.target_x - self.x
                if abs(d) < 3:
                    callback, self.on_arrive, self.target_x = self.on_arrive, None, None
                    self._enter("sit")
                    if callback:
                        callback()
                else:
                    self.facing = 1 if d > 0 else -1
                    self.x += math.copysign(min(abs(d), WALK_SPEED * dt), d)
        elif self.state == "stretch":
            if self.state_time > 2.5:
                self._enter("sit")
        elif self.state == "sleep":
            woke_up = self.user_idle_before > 30 and idle < 1   # you started typing again
            if woke_up or (self.state_time > self.next_decision and idle < 30):
                self._enter("sit")
        elif self.state == "sit":
            self._watch_cursor()
            if self.state_time > self.next_decision:
                self._decide(idle)
        self.user_idle_before = idle

    def _watch_cursor(self) -> None:
        c = QCursor.pos()
        if abs(c.x() - self.x) < 260 and abs(c.y() - self.feet_y) < 200:
            self.facing = 1 if c.x() > self.x else -1
            if random.random() < 0.004:
                self.walk_to(float(c.x()))

    def _decide(self, idle: float) -> None:
        r = random.random()
        if idle > 60 and r < 0.6:
            self._enter("sleep")
        elif r < 0.12:
            self._enter("sleep")
        elif r < 0.35:
            target = self.world.jump_target(self.x, self.feet_y)
            if target:
                self._jump_to(*target)
            else:
                self._random_walk()
        elif r < 0.8:
            self._random_walk()
        else:
            self._enter("sit")

    def _random_walk(self) -> None:
        lo, hi = self.world.screen_bounds_x(self.x)
        half = self.width() / 2
        tx = self.x + random.uniform(-400, 400)
        self.walk_to(min(max(tx, lo + half), hi - half))

    # ------------------------------------------------------------------ mouse
    def mousePressEvent(self, e) -> None:
        g = e.globalPosition().toPoint()
        if e.button() == Qt.LeftButton:
            self.press_global = g
            self.drag_dx, self.drag_dy = self.x - g.x(), self.feet_y - g.y()
        elif e.button() == Qt.RightButton:
            self.menu_requested.emit(g)

    def mouseMoveEvent(self, e) -> None:
        if self.press_global is None:
            return
        g = e.globalPosition().toPoint()
        if self.state != "dragged" and (g - self.press_global).manhattanLength() > 6:
            self.state = "dragged"
            self.state_time = 0.0
            self.platform_hwnd, self.platform_rect = 0, None
            self.drag_hist.clear()
            # carried by the scruff, like a mother cat does (if this breed has the image)
            self.scruff_active = self.scruff.start(self.breed, self.height() * 1.8, g)
            if self.scruff_active:
                self.bubble.hide()
                self.update()
        if self.state == "dragged":
            self.x, self.feet_y = g.x() + self.drag_dx, g.y() + self.drag_dy
            if self.scruff_active:
                self.scruff.move_to(g)
            self.drag_hist.append((time.monotonic(), self.x, self.feet_y))
            self.drag_hist = self.drag_hist[-6:]
            self._place()

    def mouseReleaseEvent(self, e) -> None:
        if e.button() != Qt.LeftButton:
            return
        if self.state == "dragged":
            vx = vy = 0.0
            if len(self.drag_hist) >= 2:
                (t0, x0, y0), (t1, x1, y1) = self.drag_hist[0], self.drag_hist[-1]
                if t1 - t0 > 0.001:
                    vx = max(-900.0, min(900.0, (x1 - x0) / (t1 - t0)))
                    vy = max(-900.0, min(0.0, (y1 - y0) / (t1 - t0)))
            if self.scruff_active:  # drop from where the hanging cat's paws are
                g = e.globalPosition().toPoint()
                self.x, self.feet_y = float(g.x()), g.y() + self.scruff.feet_offset
                self.scruff.stop()
                self.scruff_active = False
                self._place()
            self.jumping = False
            self._start_air(vx, vy)
        else:
            self.pet()
        self.press_global = None

    # ---------------------------------------------------------------- drawing
    def _pose(self) -> tuple[str, int]:
        if self.state == "walk":
            return "walk", int(self.anim_time * 8) % 4
        if self.state in ("air", "dragged"):
            return ("walk", 2) if (self.state == "air" and self.jumping and self.vy < 0) else ("fall", 0)
        if self.state == "sleep":
            return "sleep", int(self.anim_time * 1.2) % 2
        if self.state == "stretch":
            return "stretch", 0
        return "sit", 0

    def _place(self) -> None:
        top = self.feet_y - sprites.FEET_Y * self.scale_
        self.move(int(self.x - self.width() / 2), int(top))
        head_top = top + 8 * self.scale_
        if self.pill is not None and self.pill.isVisible():
            self.pill.follow(self.x, head_top)
            head_top = self.pill.y()
        self.bubble.follow(self.x, head_top)

    def paintEvent(self, _event) -> None:
        if self.scruff_active:
            return  # the ScruffView draws the cat while it is carried
        now = time.monotonic()
        pose, frame = self._pose()
        mood = self.mood if now < self.mood_until else "normal"
        p = QPainter(self)
        sprites.draw_cat(p, self.width(), self.height(), self.breed, pose, frame, self.facing,
                         mood, blink=now < self.blink_until)
        if now < self.overlay_until:
            sprites.draw_overlay(p, self.width(), self.height(), self.overlay_kind, self.facing, self.anim_time)
        elif pose == "sleep":
            sprites.draw_overlay(p, self.width(), self.height(), "zz", self.facing, self.anim_time)
