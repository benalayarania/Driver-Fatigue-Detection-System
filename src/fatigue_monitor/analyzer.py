"""Turns per-frame measurements into a fatigue level. Pure logic: no camera, no UI, no clock."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from enum import IntEnum

from .calibration import Calibration
from .metrics import Measurement
from .settings import Settings


class Level(IntEnum):
    NORMAL = 0
    LOW = 1
    MEDIUM = 2
    CRITICAL = 3


@dataclass(frozen=True)
class Sign:
    """One reason behind the current level."""

    kind: str
    level: Level
    message: str


@dataclass(frozen=True)
class Assessment:
    level: Level = Level.NORMAL
    signs: tuple[Sign, ...] = ()
    face_visible: bool = False
    reliable: bool = False  # False while the head is turned too far for the ratios to mean anything
    ear: float = 0.0
    ear_threshold: float = 0.0
    mar: float = 0.0
    pitch: float = 0.0  # relative to the calibrated position
    roll: float = 0.0
    yaw: float = 0.0
    eyes_closed_s: float = 0.0
    perclos: float = 0.0
    blinks_per_min: int = 0
    yawns: int = 0


@dataclass
class _Timer:
    """Measures for how long a condition has been true without interruption."""

    since: float | None = None

    def update(self, t: float, active: bool) -> float:
        if not active:
            self.since = None
            return 0.0
        if self.since is None:
            self.since = t
        return t - self.since


@dataclass
class FatigueAnalyzer:
    settings: Settings = field(default_factory=Settings)
    calibration: Calibration = field(default_factory=Calibration)

    PERCLOS_WINDOW_S = 60.0
    PERCLOS_MIN_DATA_S = 20.0
    YAWN_WINDOW_S = 300.0
    MAX_GAP_S = 0.5  # a longer gap between frames is not counted as observed time
    MAX_YAW_DEG = 35.0
    BLINK_S = (0.05, 0.5)

    def __post_init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._last_t: float | None = None
        self._recent_ear: deque[float] = deque(maxlen=3)
        self._eyes_closed = False
        self._closed, self._mouth, self._tilt, self._nod = _Timer(), _Timer(), _Timer(), _Timer()
        self._closed_for = 0.0
        self._yawn_counted = False
        self._observed: deque[tuple[float, float, bool]] = deque()  # (time, duration, closed)
        self._blinks: deque[float] = deque()
        self._yawns: deque[float] = deque()
        self._level = Level.NORMAL
        self._calm_since: float | None = None

    # ------------------------------------------------------------------ per frame
    def update(self, t: float, m: Measurement | None) -> Assessment:
        """`t` is a monotonic time in seconds; `m` is None when no face was found."""
        gap = 0.0 if self._last_t is None else t - self._last_t
        self._last_t = t
        observed = gap if 0 < gap <= self.MAX_GAP_S else 0.0
        if gap > self.MAX_GAP_S:
            self._clear_timers()
        threshold = self.calibration.open_ear * self.settings.eye_closed_ratio

        if m is None:
            self._clear_timers()
            self._expire(t)
            return Assessment(level=self._settle(t, Level.NORMAL), ear_threshold=threshold,
                              perclos=self._perclos(), blinks_per_min=len(self._blinks), yawns=len(self._yawns))

        reliable = abs(m.yaw) <= self.MAX_YAW_DEG
        pitch = m.pitch - self.calibration.neutral_pitch
        roll = m.roll - self.calibration.neutral_roll
        self._recent_ear.append(m.ear)
        ear = sorted(self._recent_ear)[len(self._recent_ear) // 2]  # median of 3 drops single-frame glitches

        closed_s = self._track_eyes(t, ear, threshold, observed) if reliable else self._pause_eyes()
        self._track_yawn(t, m.mar, reliable)
        tilt_s = self._tilt.update(t, abs(roll) > self.settings.head_tilt_deg)
        nod_s = self._nod.update(t, pitch > self.settings.head_nod_deg)
        self._expire(t)

        signs = self._signs(closed_s, tilt_s, nod_s)
        return Assessment(
            level=self._settle(t, self._combine(signs)), signs=tuple(signs), face_visible=True, reliable=reliable,
            ear=ear, ear_threshold=threshold, mar=m.mar, pitch=pitch, roll=roll, yaw=m.yaw, eyes_closed_s=closed_s,
            perclos=self._perclos(), blinks_per_min=len(self._blinks), yawns=len(self._yawns))

    # ------------------------------------------------------------------ eyes
    def _track_eyes(self, t: float, ear: float, threshold: float, observed: float) -> float:
        # Reopening needs a slightly higher value, so noise around the threshold cannot flicker.
        self._eyes_closed = ear < (threshold * 1.08 if self._eyes_closed else threshold)
        was_closed_for, now = self._closed_for, self._closed.update(t, self._eyes_closed)
        if not self._eyes_closed and self.BLINK_S[0] <= was_closed_for <= self.BLINK_S[1]:
            self._blinks.append(t)
        self._closed_for = now
        if observed:
            self._observed.append((t, observed, self._eyes_closed))
        return now

    def _pause_eyes(self) -> float:
        self._eyes_closed, self._closed_for = False, 0.0
        self._recent_ear.clear()
        return self._closed.update(0.0, False)

    def _perclos(self) -> float:
        total = sum(d for _, d, _ in self._observed)
        if total < self.PERCLOS_MIN_DATA_S:
            return 0.0
        return sum(d for _, d, closed in self._observed if closed) / total

    # ------------------------------------------------------------------ mouth
    def _track_yawn(self, t: float, mar: float, reliable: bool) -> None:
        open_for = self._mouth.update(t, reliable and mar > self.settings.yawn_mar)
        if open_for == 0:
            self._yawn_counted = False
        elif open_for >= self.settings.yawn_min_s and not self._yawn_counted:
            self._yawns.append(t)
            self._yawn_counted = True

    # ------------------------------------------------------------------ level
    def _signs(self, closed_s: float, tilt_s: float, nod_s: float) -> list[Sign]:
        s, signs, perclos = self.settings, [], self._perclos()
        if closed_s >= s.microsleep_critical_s:
            signs.append(Sign("eyes", Level.CRITICAL, f"Eyes closed for {closed_s:.1f} s"))
        elif closed_s >= s.microsleep_warn_s:
            signs.append(Sign("eyes", Level.MEDIUM, "Long eye closure"))
        if perclos >= s.perclos_medium:
            signs.append(Sign("perclos", Level.MEDIUM, f"Eyes closed {perclos:.0%} of the last minute"))
        elif perclos >= s.perclos_low:
            signs.append(Sign("perclos", Level.LOW, f"Eyes closed {perclos:.0%} of the last minute"))
        if len(self._yawns) >= s.yawns_medium:
            signs.append(Sign("yawn", Level.MEDIUM, f"{len(self._yawns)} yawns in five minutes"))
        elif self._yawns:
            signs.append(Sign("yawn", Level.LOW, "Yawning"))
        if nod_s >= s.head_hold_s:
            signs.append(Sign("nod", Level.MEDIUM, "Head dropped forward"))
        if tilt_s >= s.head_hold_s:
            signs.append(Sign("tilt", Level.LOW, "Head tilted sideways"))
        return signs

    @staticmethod
    def _combine(signs: list[Sign]) -> Level:
        """The strongest sign decides, except that two separate medium signs together are critical."""
        if not signs:
            return Level.NORMAL
        if len({s.kind for s in signs if s.level >= Level.MEDIUM}) >= 2:
            return Level.CRITICAL
        return max(s.level for s in signs)

    def _settle(self, t: float, raw: Level) -> Level:
        """Go up at once, go down only after the signs have been gone for a while."""
        if raw >= self._level:
            self._level, self._calm_since = raw, None
        elif self._calm_since is None:
            self._calm_since = t
        elif t - self._calm_since >= self.settings.alert_hold_s:
            self._level, self._calm_since = raw, None
        return self._level

    # ------------------------------------------------------------------ housekeeping
    def _clear_timers(self) -> None:
        self._pause_eyes()
        for timer in (self._mouth, self._tilt, self._nod):
            timer.update(0.0, False)
        self._yawn_counted = False

    def _expire(self, t: float) -> None:
        while self._observed and t - self._observed[0][0] > self.PERCLOS_WINDOW_S:
            self._observed.popleft()
        while self._blinks and t - self._blinks[0] > 60:
            self._blinks.popleft()
        while self._yawns and t - self._yawns[0] > self.YAWN_WINDOW_S:
            self._yawns.popleft()
