"""Settings, calibration, sound schedule, sources and the model file."""

import io
import json
import wave

import cv2
import numpy as np
import pytest

from fatigue_monitor import model
from fatigue_monitor.analyzer import FatigueAnalyzer, Level
from fatigue_monitor.calibration import Calibration, CalibrationError, Calibrator
from fatigue_monitor.metrics import Measurement
from fatigue_monitor.settings import Settings
from fatigue_monitor.sound import PATTERNS, AlertSchedule, tone_wav
from fatigue_monitor.sources import SimulatedSource, SourceError, VideoSource


def test_settings_round_trip(tmp_path):
    path = tmp_path / "deep" / "settings.json"
    Settings(yawns_medium=5, sound_enabled=False).save(path)
    assert Settings.load(path) == Settings(yawns_medium=5, sound_enabled=False)


@pytest.mark.parametrize("content", ["", "not json", "[]", "null", '{"yawn_mar": "x", "head_hold_s": 999, "zzz": 1}',
                                     '{"microsleep_warn_s": 2.9, "microsleep_critical_s": 1.0}',
                                     '{"sound_enabled": 1, "camera_index": true}'])
def test_bad_settings_files_fall_back_to_defaults(tmp_path, content):
    path = tmp_path / "s.json"
    path.write_text(content, "utf-8")
    assert Settings.load(path) == Settings()


def test_settings_validation_messages():
    assert Settings().validate() == []
    assert len(Settings(microsleep_warn_s=2, microsleep_critical_s=1.5, perclos_low=0.3).validate()) == 2
    assert "Yawn length" in Settings(yawn_min_s=0).validate()[0]


def samples(c, seconds=5.0, fps=30, m=None, **kw):
    for i in range(round(seconds * fps) + 1):
        c.add(i / fps, m(i) if m else Measurement(kw.get("ear", 0.27), 0.05, kw.get("pitch", 8), 0, kw.get("roll", -3)))
    return c


def test_calibration_uses_medians_so_blinks_do_not_matter():
    c = samples(Calibrator(), m=lambda i: Measurement(0.05 if i % 30 < 5 else 0.27, 0, 8, 0, -3))
    assert c.result() == Calibration(0.27, 8, -3, personal=True)


def test_calibration_reports_progress():
    c = Calibrator(4)
    assert c.add(10, None) == 0
    assert c.add(12, None) == 0.5
    assert c.add(20, None) == 1


@pytest.mark.parametrize(("build", "text"), [
    (lambda c: samples(c, m=lambda i: None), "not visible"),
    (lambda c: samples(c, ear=0.08), "closed"),
    (lambda c: samples(c, m=lambda i: Measurement(0.3, 0, i % 40, 0, 0)), "moved"),
])
def test_calibration_refuses_bad_samples(build, text):
    with pytest.raises(CalibrationError, match=text):
        build(Calibrator()).result()


def test_calibration_file_is_checked(tmp_path):
    path = tmp_path / "c.json"
    Calibration(0.25, 4, 1, personal=True).save(path)
    assert Calibration.load(path) == Calibration(0.25, 4, 1, personal=True)
    path.write_text(json.dumps({"open_ear": 9, "neutral_pitch": 0, "neutral_roll": 0}))
    assert Calibration.load(path) == Calibration()


def test_alert_schedule_sounds_on_rise_then_repeats():
    s = AlertSchedule()
    assert not s.due(0, Level.NORMAL)
    assert s.due(1, Level.LOW)
    assert not s.due(2, Level.LOW)
    assert s.due(3, Level.CRITICAL)  # rising level does not wait
    assert not s.due(4, Level.CRITICAL)
    assert s.due(5.1, Level.CRITICAL)
    assert not s.due(6, Level.MEDIUM)  # falling level is quiet


@pytest.mark.parametrize("level", PATTERNS)
def test_tones_are_valid_wav_files(level):
    with wave.open(io.BytesIO(tone_wav(PATTERNS[level]))) as w:
        assert w.getnframes() / w.getframerate() == pytest.approx(sum(s for _, s in PATTERNS[level]), abs=0.01)


def test_simulation_goes_through_every_level():
    source, analyzer, seen = SimulatedSource(realtime=False), FatigueAnalyzer(), {}
    for _ in range(50 * source.FPS):
        f = source.read()
        seen.setdefault(analyzer.update(f.t, f.simulated).level, f.t)
    assert set(seen) == set(Level)
    assert 14 < seen[Level.LOW] < 17 and 25 < seen[Level.MEDIUM] < 27 and 45 < seen[Level.CRITICAL] < 47


def test_video_source_reads_frames_then_ends(tmp_path):
    path = str(tmp_path / "clip.avi")
    out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 20, (64, 48))
    for _ in range(5):
        out.write(np.zeros((48, 64, 3), np.uint8))
    out.release()
    source = VideoSource(path, realtime=False)
    times = [f.t for f in iter(source.read, None)]
    source.close()
    assert times == pytest.approx([0, 0.05, 0.1, 0.15, 0.2])


def test_missing_video_is_a_clear_error(tmp_path):
    with pytest.raises(SourceError, match="could not be opened"):
        VideoSource(tmp_path / "nope.mp4")


def test_model_download_rejects_a_wrong_file(tmp_path, monkeypatch):
    class Response(io.BytesIO):
        headers = {"Content-Length": "5"}

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(model.urllib.request, "urlopen", lambda *a, **k: Response(b"wrong"))
    with pytest.raises(model.ModelError, match="damaged"):
        model.ensure_model(folder=tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_model_offline_message(tmp_path, monkeypatch):
    def offline(*a, **k):
        raise OSError("no network")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(model.urllib.request, "urlopen", offline)
    with pytest.raises(model.ModelError, match="Connect to the internet"):
        model.ensure_model(folder=tmp_path)
