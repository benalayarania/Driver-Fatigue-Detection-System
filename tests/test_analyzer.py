import pytest

from fatigue_monitor.analyzer import FatigueAnalyzer, Level
from fatigue_monitor.calibration import Calibration
from fatigue_monitor.metrics import Measurement
from fatigue_monitor.settings import Settings

OPEN, SHUT = 0.30, 0.06


class Drive:
    """Feeds an analyser with steady frames."""

    def __init__(self, fps=30, **kw):
        self.a, self.dt, self.n, self.last = FatigueAnalyzer(**kw), 1 / fps, 0, None

    def run(self, seconds, ear=OPEN, mar=0.05, pitch=0.0, yaw=0.0, roll=0.0, face=True):
        levels = []
        for _ in range(round(seconds / self.dt)):
            self.last = self.a.update(self.n * self.dt, Measurement(ear, mar, pitch, yaw, roll) if face else None)
            self.n += 1
            levels.append(self.last.level)
        return max(levels)

    def kinds(self):
        return {s.kind for s in self.last.signs}


def test_awake_with_normal_blinks_stays_normal():
    d = Drive()
    for _ in range(20):
        assert d.run(3.8) == Level.NORMAL
        assert d.run(0.2, ear=SHUT) == Level.NORMAL
    d.run(0.5)
    assert 13 <= d.last.blinks_per_min <= 15


@pytest.mark.parametrize("fps", [8, 15, 30, 60])
def test_closure_alerts_depend_on_time_not_on_frame_rate(fps):
    d = Drive(fps=fps)
    d.run(2)
    assert d.run(0.6, ear=SHUT) == Level.NORMAL
    assert d.run(0.6, ear=SHUT) == Level.MEDIUM
    assert d.run(0.7, ear=SHUT) == Level.CRITICAL


def test_level_goes_down_only_after_the_hold_time():
    d = Drive()
    d.run(1)
    d.run(2, ear=SHUT)
    assert d.last.level == Level.CRITICAL
    d.run(2.5)
    assert d.last.level == Level.CRITICAL
    d.run(1.5)
    assert d.last.level == Level.NORMAL


def test_perclos_rises_with_repeated_short_closures():
    d = Drive()
    for _ in range(40):
        d.run(1.2)
        d.run(0.4, ear=SHUT)
    assert d.last.perclos == pytest.approx(0.25, abs=0.04)
    assert "perclos" in d.kinds() and d.last.level == Level.MEDIUM


def test_perclos_waits_for_enough_data():
    d = Drive()
    d.run(3)
    d.run(0.6, ear=SHUT)
    assert d.last.perclos == 0


def test_yawn_counts_once_and_talking_does_not_count():
    d = Drive()
    for _ in range(10):
        d.run(0.3, mar=0.6)
        d.run(0.3)
    assert d.last.yawns == 0
    d.run(3, mar=0.8)
    assert d.last.yawns == 1 and d.last.level == Level.LOW


def test_three_yawns_are_medium_and_expire():
    d = Drive(fps=10)
    for _ in range(3):
        d.run(2, mar=0.8)
        d.run(5)
    assert d.last.level == Level.MEDIUM
    d.run(310)
    assert d.last.yawns == 0 and d.last.level == Level.NORMAL


def test_head_drop_and_tilt_need_to_last():
    d = Drive()
    assert d.run(1, pitch=30) == Level.NORMAL
    assert d.run(1, pitch=30) == Level.MEDIUM and d.kinds() == {"nod"}
    d = Drive()
    assert d.run(3, roll=-28) == Level.LOW and d.kinds() == {"tilt"}


def test_looking_up_is_not_a_head_drop():
    assert Drive().run(5, pitch=-30) == Level.NORMAL


def test_angles_are_relative_to_the_calibrated_position():
    d = Drive(calibration=Calibration(0.3, neutral_pitch=15, neutral_roll=-10, personal=True))
    assert d.run(5, pitch=25, roll=-18) == Level.NORMAL


def test_two_separate_medium_signs_are_critical():
    d = Drive()
    d.run(1.7, pitch=30)
    assert d.run(1.0, pitch=30, ear=SHUT) == Level.CRITICAL


def test_narrow_eyes_are_fine_once_calibrated():
    assert Drive().run(3, ear=0.20) == Level.CRITICAL
    assert Drive(calibration=Calibration(open_ear=0.20, personal=True)).run(3, ear=0.20) == Level.NORMAL


def test_head_turned_away_does_not_trigger_eye_alerts():
    d = Drive()
    assert d.run(4, ear=SHUT, yaw=50) == Level.NORMAL
    assert not d.last.reliable


def test_losing_the_face_resets_timers():
    d = Drive()
    d.run(0.7, ear=SHUT)
    d.run(0.3, face=False)
    assert not d.last.face_visible
    assert d.run(0.7, ear=SHUT) == Level.NORMAL


def test_a_frozen_video_is_not_a_long_closure():
    a = FatigueAnalyzer()
    a.update(0, Measurement(SHUT, 0, 0, 0, 0))
    assert a.update(10, Measurement(SHUT, 0, 0, 0, 0)).eyes_closed_s == 0


def test_single_bad_frame_is_filtered():
    d = Drive()
    d.run(1)
    d.run(1 / 30, ear=SHUT)
    d.run(1)
    assert d.last.blinks_per_min == 0


def test_thresholds_come_from_settings():
    d = Drive(settings=Settings(microsleep_warn_s=2.0, microsleep_critical_s=3.0))
    assert d.run(1.9, ear=SHUT) == Level.NORMAL
