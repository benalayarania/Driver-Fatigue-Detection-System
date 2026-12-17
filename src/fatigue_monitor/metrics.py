"""Geometry on face landmarks: eye and mouth aspect ratios, head angles.

Landmark numbers refer to the 478-point MediaPipe face mesh.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# Corner, two upper-lid points, corner, two lower-lid points (Soukupová & Čech, 2016).
LEFT_EYE = (33, 160, 158, 133, 153, 144)
RIGHT_EYE = (362, 385, 387, 263, 373, 380)
# Inner-lip corners, then three upper/lower pairs.
MOUTH_CORNERS = (78, 308)
MOUTH_PAIRS = ((81, 178), (13, 14), (311, 402))


@dataclass(frozen=True)
class Measurement:
    """What was measured on one frame. Angles are in degrees; positive pitch means the head is down."""

    ear: float
    mar: float
    pitch: float
    yaw: float
    roll: float


def _distance(points: np.ndarray, a: int, b: int) -> float:
    return float(np.linalg.norm(points[a] - points[b]))


def eye_aspect_ratio(points: np.ndarray, eye: tuple[int, ...]) -> float:
    """Eyelid opening divided by eye width: about 0.3 when open, close to 0 when shut."""
    corner_a, up_a, up_b, corner_b, low_b, low_a = eye
    width = _distance(points, corner_a, corner_b)
    if width < 1e-6:
        return 0.0
    return (_distance(points, up_a, low_a) + _distance(points, up_b, low_b)) / (2 * width)


def mouth_aspect_ratio(points: np.ndarray) -> float:
    """Inner-lip opening divided by mouth width: near 0 when closed, high in a yawn."""
    width = _distance(points, *MOUTH_CORNERS)
    if width < 1e-6:
        return 0.0
    return sum(_distance(points, a, b) for a, b in MOUTH_PAIRS) / (len(MOUTH_PAIRS) * width)


def head_angles(matrix: np.ndarray) -> tuple[float, float, float]:
    """(pitch, yaw, roll) in degrees from MediaPipe's 4x4 face transformation matrix.

    The rotation is read as yaw, then pitch, then roll. The third column is where the nose points.
    """
    r = np.asarray(matrix, dtype=float)[:3, :3]
    r = r / np.linalg.norm(r, axis=0)
    pitch = np.arcsin(np.clip(-r[1, 2], -1, 1))
    yaw = np.arctan2(r[0, 2], r[2, 2])
    roll = np.arctan2(r[1, 0], r[1, 1])
    return tuple(float(np.degrees(v)) for v in (pitch, yaw, roll))


def measure(points: np.ndarray, matrix: np.ndarray) -> Measurement:
    """All measurements for one face. `points` is an (N, 2) array in pixels, so ratios are undistorted."""
    ear = (eye_aspect_ratio(points, LEFT_EYE) + eye_aspect_ratio(points, RIGHT_EYE)) / 2
    pitch, yaw, roll = head_angles(matrix)
    return Measurement(ear, mouth_aspect_ratio(points), pitch, yaw, roll)
