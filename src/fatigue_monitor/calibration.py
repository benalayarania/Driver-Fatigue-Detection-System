"""Learns what "awake, looking at the road" looks like for one person."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from .metrics import Measurement
from .settings import data_dir


class CalibrationError(Exception):
    """The samples were not good enough. The message tells the user what to do."""


@dataclass(frozen=True)
class Calibration:
    open_ear: float = 0.30
    neutral_pitch: float = 0.0
    neutral_roll: float = 0.0
    personal: bool = False

    @classmethod
    def load(cls, path: Path | None = None) -> Calibration:
        try:
            raw = json.loads((path or data_dir() / "calibration.json").read_text("utf-8"))
            values = [float(raw[k]) for k in ("open_ear", "neutral_pitch", "neutral_roll")]
        except (OSError, ValueError, KeyError, TypeError):
            return cls()
        if not all(map(math.isfinite, values)) or not 0.12 <= values[0] <= 0.6:
            return cls()
        return cls(*values, personal=True)

    def save(self, path: Path | None = None) -> None:
        path = path or data_dir() / "calibration.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), "utf-8")


class Calibrator:
    """Collects a few seconds of samples. Medians are used, so normal blinks do not matter."""

    MIN_SAMPLES = 30
    MIN_COVERAGE = 0.7

    def __init__(self, duration_s: float = 5.0) -> None:
        self.duration_s = duration_s
        self._start: float | None = None
        self._frames = 0
        self._samples: list[Measurement] = []

    def add(self, t: float, m: Measurement | None) -> float:
        """Add a frame; returns progress from 0 to 1."""
        if self._start is None:
            self._start = t
        self._frames += 1
        if m is not None:
            self._samples.append(m)
        return min((t - self._start) / self.duration_s, 1.0)

    def result(self) -> Calibration:
        if len(self._samples) < self.MIN_SAMPLES or len(self._samples) < self.MIN_COVERAGE * self._frames:
            raise CalibrationError("Your face was not visible long enough. Face the camera and try again.")
        ear = float(np.median([m.ear for m in self._samples]))
        pitch = [m.pitch for m in self._samples]
        roll = [m.roll for m in self._samples]
        if np.std(pitch) > 6 or np.std(roll) > 6:
            raise CalibrationError("Your head moved too much. Keep still and try again.")
        if ear < 0.15:
            raise CalibrationError("Your eyes looked closed. Open them normally, add light, and try again.")
        return Calibration(ear, float(np.median(pitch)), float(np.median(roll)), personal=True)
