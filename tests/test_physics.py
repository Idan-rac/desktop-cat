import random

from deskcat.physics import Rect, find_ground, find_jump_target, is_occluded

FLOOR = 1040.0
MIN_TOP = 70.0


def test_floor_when_no_windows():
    assert find_ground(500, 100, [], FLOOR, MIN_TOP) == (FLOOR, 0)


def test_lands_on_window_top():
    w = Rect(300, 400, 900, 800, hwnd=7)
    assert find_ground(500, 100, [w], FLOOR, MIN_TOP) == (400, 7)


def test_ignores_window_above_feet():
    w = Rect(300, 400, 900, 800, hwnd=7)
    assert find_ground(500, 600, [w], FLOOR, MIN_TOP) == (FLOOR, 0)


def test_ignores_window_outside_x():
    w = Rect(300, 400, 900, 800, hwnd=7)
    assert find_ground(100, 100, [w], FLOOR, MIN_TOP) == (FLOOR, 0)


def test_maximized_window_is_not_a_platform():
    w = Rect(0, 0, 1920, 1040, hwnd=1)
    assert find_ground(500, -50, [w], FLOOR, MIN_TOP) == (FLOOR, 0)


def test_occluded_top_edge_is_skipped():
    front = Rect(400, 300, 700, 700, hwnd=1)   # index 0 = top of Z-order
    back = Rect(300, 400, 900, 800, hwnd=2)    # its top edge at x=500 is hidden by `front`
    ground, hwnd = find_ground(500, 350, [front, back], FLOOR, MIN_TOP)
    assert (ground, hwnd) == (FLOOR, 0)
    # at x=800 the back window's edge is visible
    assert find_ground(800, 350, [front, back], FLOOR, MIN_TOP) == (400, 2)


def test_picks_closest_surface_below():
    a = Rect(0, 600, 1000, 900, hwnd=1)
    b = Rect(0, 300, 1000, 500, hwnd=2)
    assert find_ground(500, 100, [a, b], FLOOR, MIN_TOP) == (300, 2)


def test_standing_on_edge_with_tolerance():
    w = Rect(300, 400, 900, 800, hwnd=7)
    assert find_ground(500, 401, [w], FLOOR, MIN_TOP) == (400, 7)


def test_is_occluded():
    assert is_occluded(5, 5, [Rect(0, 0, 10, 10)])
    assert not is_occluded(5, 0, [Rect(0, 0, 10, 10)])  # exactly on the top edge


def test_jump_target_reachable():
    w = Rect(300, 800, 900, 1000, hwnd=3)
    t = find_jump_target(500, FLOOR, [w], MIN_TOP, rng=random.Random(1))
    assert t is not None
    tx, ty = t
    assert ty == 800 and 320 <= tx <= 880


def test_jump_target_too_high():
    w = Rect(300, 200, 900, 1000, hwnd=3)
    assert find_jump_target(500, FLOOR, [w], MIN_TOP) is None
