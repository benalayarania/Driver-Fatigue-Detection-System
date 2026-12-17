"""Regenerates the README pictures from the simulation: `python tools/screenshots.py`."""

import os
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from fatigue_monitor.settings import Settings
from fatigue_monitor.sources import SimulatedSource
from fatigue_monitor.ui import main_window, theme
from fatigue_monitor.ui.settings_dialog import SettingsDialog

OUT = Path(__file__).parent.parent / "docs"
MOMENTS = {"normal": 12.0, "medium": 26.0, "critical": 46.4}  # seconds into the simulation


class PausedSource(SimulatedSource):
    """Runs at full speed up to a moment, then stays there."""

    def __init__(self, until):
        super().__init__(realtime=False)
        self.until = until

    def read(self):
        while self._n / self.FPS >= self.until:
            time.sleep(0.05)
            return self.last
        self.last = super().read()
        time.sleep(0.002)  # lets the window draw the timeline
        return self.last


def main():
    with tempfile.TemporaryDirectory() as home:
        os.environ["FATIGUE_MONITOR_HOME"] = home
        Settings(sound_enabled=False).save()
        app = QApplication([])
        app.setStyle("Fusion")
        app.setStyleSheet(theme.STYLE)
        for name, until in MOMENTS.items():
            main_window.SimulatedSource = lambda until=until: PausedSource(until)
            w = main_window.MainWindow()
            w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            w.source.setCurrentIndex(main_window.SIMULATION)
            w.show()
            w.start()
            w.fps.hide()  # the simulation does not run at real speed here
            limit = time.monotonic() + 60
            while w.timeline.last_time < until - 0.1:
                assert time.monotonic() < limit, f"{name} was not reached"
                app.processEvents()
                time.sleep(0.001)
            w.grab().save(str(OUT / f"{name}.png"))
            w.close()
        dialog = SettingsDialog(Settings())
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.show()
        app.processEvents()
        dialog.grab().save(str(OUT / "settings.png"))


if __name__ == "__main__":
    main()
