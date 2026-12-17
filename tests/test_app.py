"""Runs the real window, off screen, with fast sources in place of a webcam."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from fatigue_monitor.analyzer import Level
from fatigue_monitor.calibration import Calibration
from fatigue_monitor.settings import Settings
from fatigue_monitor.sources import SimulatedSource, SourceError
from fatigue_monitor.ui import main_window
from fatigue_monitor.ui.settings_dialog import SettingsDialog


class Player:
    """Records alert sounds in place of playing them."""

    available = True

    def __init__(self):
        self.played = []

    def play(self, level):
        self.played.append(level)

    def close(self):
        pass


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("FATIGUE_MONITOR_HOME", str(tmp_path))
    monkeypatch.setattr(main_window, "SoundPlayer", Player)
    monkeypatch.setattr(main_window, "SimulatedSource", lambda: SimulatedSource(realtime=False))
    app = QApplication.instance() or QApplication([])
    w = main_window.MainWindow()
    w.show()

    def wait_for(check, limit=30):
        end = time.monotonic() + limit
        while not check():
            assert time.monotonic() < end, "timed out"
            app.processEvents()
            time.sleep(0.001)

    w.wait_for = wait_for
    yield w
    w.close()


def simulate(window):
    window.source.setCurrentIndex(main_window.SIMULATION)
    window.toggle()


def test_simulation_shows_alerts_then_stops(window):
    simulate(window)
    assert window.start_button.text() == "Stop" and not window.source.isEnabled()
    window.wait_for(lambda: Level.CRITICAL in window.player.played)
    assert {Level.LOW, Level.MEDIUM} <= set(window.player.played)
    assert window.log.count() >= 3
    window.toggle()
    window.wait_for(lambda: window.monitor is None)
    assert window.start_button.text() == "Start" and window.level_name.text() == "Not monitoring"


def test_muting_is_respected_and_saved(window, tmp_path):
    window.sound_button.click()
    simulate(window)
    window.wait_for(lambda: window.log.count() >= 3)
    assert window.player.played == []
    assert Settings.load(tmp_path / "settings.json").sound_enabled is False


def test_simulation_calibration_does_not_replace_the_personal_one(window, tmp_path):
    simulate(window)
    window.calibrate_button.click()
    window.wait_for(lambda: any("Calibrated." in window.log.item(i).text() for i in range(window.log.count())))
    assert window.calibrate_button.isEnabled()
    assert not (tmp_path / "calibration.json").exists() and window.calibration == Calibration()


def test_camera_problem_is_explained_and_the_app_recovers(window, monkeypatch):
    def broken(index):
        raise SourceError("Camera 0 could not be opened.")

    monkeypatch.setattr(main_window, "CameraSource", broken)
    window.toggle()
    window.wait_for(lambda: window.monitor is None)
    assert window.video.message == "Camera 0 could not be opened."
    assert window.start_button.isEnabled() and window.start_button.text() == "Start"


def test_closing_the_window_while_running_stops_the_thread(window):
    simulate(window)
    monitor = window.monitor
    window.wait_for(lambda: window.fps.text() != "")
    window.close()
    assert monitor.isFinished()


def test_settings_dialog_blocks_contradictions(window):
    dialog = SettingsDialog(Settings())
    assert dialog.value() == Settings()
    dialog.inputs["microsleep_critical_s"].setValue(0.8)
    dialog.save()
    assert "longer" in dialog.error.text() and dialog.result() == 0
    dialog.fill(Settings())
    dialog.save()
    assert dialog.result() == 1
