"""Where frames come from: a webcam, a video file, or a simulation that needs no camera."""

from __future__ import annotations

import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .metrics import Measurement


class SourceError(Exception):
    """The source cannot be used. The message tells the user what to do."""


@dataclass(frozen=True)
class Frame:
    t: float  # seconds, always increasing
    image: np.ndarray  # BGR
    simulated: Measurement | None = None


class CameraSource:
    """Live webcam, mirrored like a rear-view mirror."""

    is_simulation = False
    MAX_FAILURES = 30

    def __init__(self, index: int = 0) -> None:
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY  # opens much faster on Windows
        self._cap = cv2.VideoCapture(index, backend)
        if not self._cap.isOpened():
            self._cap.release()
            raise SourceError(
                f"Camera {index} could not be opened. Check that it is plugged in, that no other app is using it, "
                "and that desktop apps are allowed to use the camera in your system's privacy settings."
            )
        for prop, value in ((cv2.CAP_PROP_FRAME_WIDTH, 640), (cv2.CAP_PROP_FRAME_HEIGHT, 480),
                            (cv2.CAP_PROP_BUFFERSIZE, 1)):
            self._cap.set(prop, value)
        self._failures = 0

    def read(self) -> Frame | None:
        while True:
            ok, image = self._cap.read()
            if ok:
                self._failures = 0
                return Frame(time.monotonic(), cv2.flip(image, 1))
            self._failures += 1
            if self._failures >= self.MAX_FAILURES:
                raise SourceError("The camera stopped sending images. Reconnect it and press Start.")
            time.sleep(0.03)

    def close(self) -> None:
        self._cap.release()


class VideoSource:
    """A recorded video, played at its own speed."""

    is_simulation = False

    def __init__(self, path: str | Path, realtime: bool = True) -> None:
        self._cap = cv2.VideoCapture(str(path))
        if not self._cap.isOpened():
            raise SourceError(f"This video could not be opened: {path}")
        fps = self._cap.get(cv2.CAP_PROP_FPS)
        self._step = 1 / (fps if 1 <= fps <= 240 else 30)
        self._n, self._realtime, self._start = 0, realtime, time.monotonic()

    def read(self) -> Frame | None:
        ok, image = self._cap.read()
        if not ok:
            return None
        t = self._n * self._step
        self._n += 1
        if self._realtime and (wait := self._start + t - time.monotonic()) > 0:
            time.sleep(wait)
        return Frame(t, image)

    def close(self) -> None:
        self._cap.release()


class SimulatedSource:
    """A drawn face that blinks, yawns, nods and falls asleep on a fixed 60-second script.

    The measurements are made up, but they go through the same analyser as real ones.
    """

    is_simulation = True
    FPS = 30
    LENGTH_S = 60

    def __init__(self, realtime: bool = True) -> None:
        self._n, self._realtime, self._start = 0, realtime, time.monotonic()

    @classmethod
    def script(cls, t: float) -> Measurement:
        s = t % cls.LENGTH_S
        ear, mar = 0.31 + 0.008 * math.sin(s * 2.1), 0.04
        pitch, roll, yaw = 1.5 * math.sin(s * 0.7), 1.2 * math.sin(s * 0.5), 5 * math.sin(s * 0.35)
        if s % 4.0 < 0.17:  # normal blink
            ear = 0.07
        if 14 <= s < 16.5:  # yawn
            mar = 0.04 + 0.75 * math.sin((s - 14) / 2.5 * math.pi)
            ear = 0.25
        if 25 <= s < 26.1:  # long blink
            ear = 0.08
        if 34 <= s < 37:  # head drops
            pitch = 27 * math.sin((s - 34) / 3 * math.pi) ** 0.4
        if 44 <= s < 46.6:  # asleep
            ear = 0.05
            pitch = 9 * (s - 44)
        return Measurement(ear, mar, pitch, yaw, roll)

    def read(self) -> Frame | None:
        t = self._n / self.FPS
        self._n += 1
        if self._realtime and (wait := self._start + t - time.monotonic()) > 0:
            time.sleep(wait)
        m = self.script(t)
        return Frame(t, _draw_face(m), m)

    def close(self) -> None:
        pass


def _draw_face(m: Measurement) -> np.ndarray:
    image = np.full((480, 640, 3), (38, 28, 22), np.uint8)
    line, soft = (214, 200, 178), (120, 104, 88)
    dx, dy = 2.0 * m.yaw, 2.2 * m.pitch
    center = np.array([320.0 + dx * 0.5, 232.0 + dy])
    a = math.radians(m.roll)
    turn = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])

    def at(x: float, y: float) -> tuple[int, int]:
        return tuple(int(v) for v in center + turn @ np.array([x, y]))

    def ellipse(x, y, rx, ry, color, thick=2, start=0, end=360):
        cv2.ellipse(image, at(x, y), (max(int(rx), 1), max(int(ry), 1)), m.roll, start, end, color, thick, cv2.LINE_AA)

    ellipse(0, 250, 190, 110, soft, 2, 180, 360)
    ellipse(0, 0, 118, 152, line)
    for side in (-1, 1):
        x = side * 48 + dx
        opening = 27 * m.ear / 0.31 * 0.55
        ellipse(x, -28 + dy * 0.3, 27, opening, line)
        if opening > 6:
            cv2.circle(image, at(x + dx * 0.2, -28 + dy * 0.3), 7, line, -1, cv2.LINE_AA)
        ellipse(x, -58 + dy * 0.3, 30, 9, soft, 2, 200, 340)
    cv2.line(image, at(dx, -12 + dy * 0.4), at(dx * 1.4 - 5, 26 + dy * 0.4), soft, 2, cv2.LINE_AA)
    ellipse(dx, 74 + dy * 0.2, 36, 3 + 34 * m.mar, line)
    return image
