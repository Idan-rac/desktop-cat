"""Pure geometry helpers: where can the cat stand, where can it jump.

All coordinates are logical (Qt) pixels. y grows downwards.
`windows` is always ordered by Z-order: index 0 is the top-most window.
"""
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Rect:
    left: float
    top: float
    right: float
    bottom: float
    hwnd: int = 0


def is_occluded(x: float, y: float, windows_above: list[Rect]) -> bool:
    """True if point (x, y) is hidden under one of the windows above it."""
    for w in windows_above:
        if w.left < x < w.right and w.top < y < w.bottom:
            return True
    return False


def find_ground(
    x: float,
    feet_y: float,
    windows: list[Rect],
    floor_y: float,
    min_top: float,
    tolerance: float = 2.0,
) -> tuple[float, int]:
    """Return (ground_y, hwnd) of the closest surface at or below feet_y.

    hwnd is 0 when the ground is the floor (top of the taskbar).
    """
    best_y, best_hwnd = floor_y, 0
    for i, w in enumerate(windows):
        if not (w.left <= x <= w.right):
            continue
        if w.top < min_top:          # maximized windows: no head room
            continue
        if w.top < feet_y - tolerance:  # surface is above the cat
            continue
        if w.top >= best_y:
            continue
        if is_occluded(x, w.top, windows[:i]):
            continue
        best_y, best_hwnd = w.top, w.hwnd
    return best_y, best_hwnd


def find_jump_target(
    x: float,
    feet_y: float,
    windows: list[Rect],
    min_top: float,
    max_up: float = 320.0,
    max_side: float = 320.0,
    rng: random.Random | None = None,
) -> tuple[float, float] | None:
    """Pick a random reachable window top above the cat. Returns (x, y) or None."""
    rng = rng or random
    candidates: list[tuple[float, float]] = []
    for i, w in enumerate(windows):
        if w.top < min_top:
            continue
        up = feet_y - w.top
        if not (30 <= up <= max_up):
            continue
        lo = max(w.left + 20, x - max_side)
        hi = min(w.right - 20, x + max_side)
        if lo >= hi:
            continue
        tx = rng.uniform(lo, hi)
        if is_occluded(tx, w.top, windows[:i]):
            continue
        candidates.append((tx, w.top))
    return rng.choice(candidates) if candidates else None
