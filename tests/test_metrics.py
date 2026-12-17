import math

import numpy as np
import pytest

from fatigue_monitor.metrics import (
    LEFT_EYE,
    RIGHT_EYE,
    eye_aspect_ratio,
    head_angles,
    measure,
    mouth_aspect_ratio,
)


def face(eye_open=9.0, mouth_open=2.0):
    """Landmarks with 30 px wide eyes and a 60 px wide mouth."""
    p = np.zeros((478, 2))
    for eye, x in ((LEFT_EYE, 0), (RIGHT_EYE, 60)):
        a, up1, up2, b, low2, low1 = eye
        half = eye_open / 2
        p[a], p[b] = (x, 0), (x + 30, 0)
        p[up1], p[low1] = (x + 10, -half), (x + 10, half)
        p[up2], p[low2] = (x + 20, -half), (x + 20, half)
    p[78], p[308] = (15, 60), (75, 60)
    for x, (up, low) in zip((30, 45, 60), ((81, 178), (13, 14), (311, 402)), strict=True):
        p[up], p[low] = (x, 60 - mouth_open / 2), (x, 60 + mouth_open / 2)
    return p


def rotation(pitch=0.0, yaw=0.0, roll=0.0):
    x, y, z = (math.radians(v) for v in (pitch, yaw, roll))
    rx = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    m = np.eye(4)
    m[:3, :3] = ry @ rx @ rz
    return m


def test_ear_is_opening_over_width():
    assert eye_aspect_ratio(face(eye_open=9), LEFT_EYE) == pytest.approx(0.30)
    assert eye_aspect_ratio(face(eye_open=0), RIGHT_EYE) == 0


def test_mar_grows_with_opening_only():
    assert mouth_aspect_ratio(face(mouth_open=0)) == 0
    assert mouth_aspect_ratio(face(mouth_open=48)) == pytest.approx(0.8)


def test_ratios_do_not_depend_on_size_or_rotation():
    p = face()
    turned = p @ np.array([[0.8, -0.6], [0.6, 0.8]]) * 3 + 100
    assert eye_aspect_ratio(turned, LEFT_EYE) == pytest.approx(eye_aspect_ratio(p, LEFT_EYE))
    assert mouth_aspect_ratio(turned) == pytest.approx(mouth_aspect_ratio(p))


def test_degenerate_landmarks_do_not_divide_by_zero():
    assert eye_aspect_ratio(np.zeros((478, 2)), LEFT_EYE) == 0
    assert mouth_aspect_ratio(np.zeros((478, 2))) == 0


@pytest.mark.parametrize("angles", [(0, 0, 0), (25, 0, 0), (0, -40, 0), (0, 0, 18), (20, 30, -12), (-15, 10, 5)])
def test_head_angles_recover_the_rotation(angles):
    assert head_angles(rotation(*angles)) == pytest.approx(angles)


def test_head_angles_ignore_scale():
    m = rotation(10, 5, -8)
    m[:3, :3] *= 1.7
    assert head_angles(m) == pytest.approx((10, 5, -8))


def test_measure_combines_everything():
    m = measure(face(eye_open=6, mouth_open=30), rotation(12, 0, 3))
    assert (m.ear, m.mar, m.pitch, m.yaw, m.roll) == pytest.approx((0.2, 0.5, 12, 0, 3))
