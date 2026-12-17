"""The main window."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..analyzer import Assessment, Level
from ..calibration import Calibration
from ..settings import Settings
from ..sound import AlertSchedule, SoundPlayer
from ..sources import CameraSource, SimulatedSource, VideoSource
from ..worker import Monitor
from . import theme
from .settings_dialog import SettingsDialog
from .widgets import Gauge, Timeline, VideoView, card

CAMERA, VIDEO, SIMULATION = range(3)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Driver Fatigue Monitor")
        self.resize(1240, 800)
        self.settings = Settings.load()
        self.calibration = Calibration.load()
        self.player = SoundPlayer()
        self.monitor: Monitor | None = None
        self._schedule = AlertSchedule()
        self._video_path = ""
        self._failure = ""
        self._level = Level.NORMAL
        self._calibrating = False
        self._build()
        self._set_running(False)
        self._show_level(None)

    # ------------------------------------------------------------------ layout
    def _build(self) -> None:
        left = QVBoxLayout()
        left.setSpacing(12)
        self.video = VideoView()
        self.status, self.fps = QLabel(objectName="muted"), QLabel(objectName="muted")
        foot = QHBoxLayout()
        foot.addWidget(self.status, 1)
        foot.addWidget(self.fps)
        chart_card, chart_layout = card()
        self.timeline = Timeline()
        chart_layout.addWidget(QLabel("Eye opening (EAR)", objectName="section"))
        chart_layout.addWidget(self.timeline)
        left.addWidget(self.video, 1)
        left.addLayout(foot)
        left.addWidget(chart_card)

        side_box = QWidget()
        side = QVBoxLayout(side_box)
        side.setContentsMargins(0, 0, 6, 0)
        side.setSpacing(12)
        side.addWidget(self._level_card())
        side.addWidget(self._values_card())
        side.addWidget(self._log_card(), 1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(372)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(side_box)
        body = QHBoxLayout()
        body.setSpacing(16)
        body.addLayout(left, 1)
        body.addWidget(scroll)

        note = QLabel(
            "Student project for demonstration. Not a medical or certified safety device. "
            "Never rely on it to stay safe while driving.",
            objectName="muted",
        )
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(20, 16, 20, 12)
        layout.setSpacing(14)
        layout.addLayout(self._header())
        layout.addLayout(body, 1)
        layout.addWidget(note)
        self.setCentralWidget(root)
        QShortcut(QKeySequence("F5"), self, self.toggle)

    def _header(self) -> QHBoxLayout:
        self.source = QComboBox()
        self.source.addItems(["Webcam", "Video file…", "Simulation (no camera)"])
        self.source.setAccessibleName("Source")
        self.start_button = QPushButton("Start", objectName="primary")
        self.start_button.setToolTip("F5")
        self.calibrate_button = QPushButton("Recalibrate" if self.calibration.personal else "Calibrate")
        self.calibrate_button.setToolTip("Look at the road normally for five seconds.")
        self.settings_button, self.sound_button = QPushButton("Settings"), QPushButton()
        self.source.activated.connect(self._source_chosen)
        self.start_button.clicked.connect(self.toggle)
        self.calibrate_button.clicked.connect(self._calibrate)
        self.settings_button.clicked.connect(self._open_settings)
        self.sound_button.clicked.connect(self._toggle_sound)
        self._refresh_sound_button()
        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(QLabel("Driver Fatigue Monitor", objectName="title"))
        header.addStretch()
        for w in (self.source, self.start_button, self.calibrate_button, self.settings_button, self.sound_button):
            header.addWidget(w)
        return header

    def _level_card(self) -> QWidget:
        frame, layout = card()
        self.level_name, self.level_advice = QLabel(), QLabel()
        self.level_signs = QLabel(objectName="muted")
        self.level_signs.setMinimumHeight(40)
        self.level_signs.setAlignment(Qt.AlignmentFlag.AlignTop)
        for label in (self.level_name, self.level_advice, self.level_signs):
            label.setWordWrap(True)
            layout.addWidget(label)
        return frame

    def _values_card(self) -> QWidget:
        frame, layout = card()
        layout.setSpacing(12)
        self.gauges = {
            "ear": Gauge("Eye opening (EAR)", 0.45, tip="Eyelid opening divided by eye width."),
            "perclos": Gauge("Eyes closed, last minute", 0.5, "{:.0%}", "PERCLOS. Needs 20 seconds of data."),
            "mar": Gauge("Mouth opening (MAR)", 1.0, tip="Lip opening divided by mouth width."),
            "pitch": Gauge("Head drop", 45, "{:+.0f}°", "Down is positive, from your neutral position."),
            "roll": Gauge("Sideways tilt", 45, "{:+.0f}°", "From your neutral position."),
        }
        for gauge in self.gauges.values():
            layout.addWidget(gauge)
        self.blinks, self.yawns = QLabel("–"), QLabel("–")
        counts = QGridLayout()
        for row, (text, value) in enumerate((("Blinks per minute", self.blinks), ("Yawns, last 5 min", self.yawns))):
            counts.addWidget(QLabel(text, objectName="muted"), row, 0)
            counts.addWidget(value, row, 1, Qt.AlignmentFlag.AlignRight)
        layout.addLayout(counts)
        return frame

    def _log_card(self) -> QWidget:
        frame, layout = card()
        self.log_empty = QLabel("No alerts yet.", objectName="muted")
        self.log = QListWidget()
        self.log.setAccessibleName("Session log")
        self.log.setWordWrap(True)
        self.log.setMinimumHeight(90)
        layout.addWidget(QLabel("Session log", objectName="section"))
        layout.addWidget(self.log_empty)
        layout.addWidget(self.log, 1)
        return frame

    # ------------------------------------------------------------------ actions
    def _source_chosen(self, index: int) -> None:
        if index != VIDEO:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open a video", "", "Videos (*.mp4 *.avi *.mov *.mkv *.webm)")
        if path:
            self._video_path = path
        elif not self._video_path:
            self.source.setCurrentIndex(CAMERA)

    def use_video(self, path: str) -> None:
        self._video_path = path
        self.source.setCurrentIndex(VIDEO)

    def toggle(self) -> None:
        if self.monitor:
            self.start_button.setEnabled(False)
            self.monitor.stop()
        else:
            self.start()

    def start(self) -> None:
        kind, index, path = self.source.currentIndex(), self.settings.camera_index, self._video_path
        make_source = {
            CAMERA: lambda: CameraSource(index),
            VIDEO: lambda: VideoSource(path),
            SIMULATION: lambda: SimulatedSource(),
        }[kind]
        # Personal calibration belongs to the person at the webcam, not to a recording or a drawing.
        calibration = self.calibration if kind == CAMERA else Calibration()
        self._schedule, self._level, self._failure = AlertSchedule(), Level.NORMAL, ""
        self.timeline.clear()
        self.monitor = m = Monitor(make_source, self.settings, calibration)
        m.status.connect(self.video.show_message)
        m.assessed.connect(self._on_level_change)
        m.updated.connect(self._on_update)
        m.calibrating.connect(self._on_calibrating)
        m.calibrated.connect(self._on_calibrated)
        m.calibration_failed.connect(self._on_calibration_failed)
        m.failed.connect(self._on_failed)
        m.finished.connect(self._on_finished)
        self._set_running(True)
        m.start()

    def _calibrate(self) -> None:
        if self.monitor:
            self.calibrate_button.setEnabled(False)
            self._calibrating = True
            self.monitor.calibrate()

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._save_settings(dialog.value())

    def _toggle_sound(self) -> None:
        self._save_settings(replace(self.settings, sound_enabled=not self.settings.sound_enabled))

    def _save_settings(self, settings: Settings) -> None:
        self.settings = settings
        if self.monitor:
            self.monitor.apply_settings(settings)
        self._refresh_sound_button()
        try:
            settings.save()
        except OSError as e:
            self._add_log(f"Settings work for now but could not be saved: {e}")

    # ------------------------------------------------------------------ monitor events
    def _on_level_change(self, a: Assessment, t: float) -> None:
        """Sent for every change, so a short alert is never missed even if the picture skips frames."""
        if a.level > self._level:
            reason = max(a.signs, key=lambda s: s.level).message if a.signs else ""
            self._add_log(f"{theme.LEVEL_NAME[a.level]}: {reason}")
        self._level = a.level
        self._sound(t, a.level)

    def _on_update(self, image: QImage, a: Assessment, t: float, fps: float) -> None:
        banner = None
        if a.level >= Level.MEDIUM:
            banner = (f"{theme.LEVEL_NAME[a.level]}. {theme.LEVEL_ADVICE[a.level]}", theme.LEVEL_COLOR[a.level])
        self.video.show_frame(image, banner, "Simulation" if self.source.currentIndex() == SIMULATION else "")
        self._show_level(a)
        self._show_values(a)
        eyes = a.face_visible and a.reliable
        self.timeline.add(t, a.ear if eyes else None, a.ear_threshold)
        self.fps.setText(f"{fps:.0f} frames per second")
        if not self._calibrating:
            if not a.face_visible:
                self.status.setText("No face found. Sit in front of the camera, in good light.")
            else:
                self.status.setText("" if eyes else "Head turned away: eyes and mouth are not measured.")
        self._sound(t, a.level)
        if self.monitor:
            self.monitor.frame_shown()

    def _on_calibrating(self, progress: float) -> None:
        self.status.setText(f"Calibrating: look at the road normally… {progress:.0%}")

    def _on_calibrated(self, calibration: Calibration) -> None:
        self._end_calibration()
        self._add_log(f"Calibrated. Open-eye EAR: {calibration.open_ear:.2f}.")
        if self.source.currentIndex() != CAMERA:
            return
        self.calibration = calibration
        self.calibrate_button.setText("Recalibrate")
        try:
            calibration.save()
        except OSError as e:
            self._add_log(f"Calibration works for now but could not be saved: {e}")

    def _on_calibration_failed(self, message: str) -> None:
        self._end_calibration()
        self._add_log(f"Calibration failed. {message}")

    def _on_failed(self, message: str) -> None:
        self._failure = message

    def _on_finished(self) -> None:
        self.monitor = None
        self._calibrating = False
        self._set_running(False)
        self._show_level(None)
        self.video.show_message(self._failure or "Stopped. Press Start to monitor again.")
        self.status.clear()
        self.fps.clear()

    # ------------------------------------------------------------------ helpers
    def _sound(self, t: float, level: Level) -> None:
        if self._schedule.due(t, level) and self.settings.sound_enabled:
            self.player.play(level)

    def _add_log(self, text: str) -> None:
        self.log_empty.hide()
        self.log.insertItem(0, f"{datetime.now():%H:%M:%S}  {text}")

    def _end_calibration(self) -> None:
        self._calibrating = False
        self.calibrate_button.setEnabled(self.monitor is not None)

    def _set_running(self, running: bool) -> None:
        self.start_button.setText("Stop" if running else "Start")
        self.start_button.setEnabled(True)
        self.calibrate_button.setEnabled(running)
        self.source.setEnabled(not running)

    def _show_values(self, a: Assessment) -> None:
        s, g, seen = self.settings, self.gauges, a.face_visible
        eyes = seen and a.reliable
        g["ear"].set_value(a.ear if eyes else None, a.ear_threshold, a.ear < a.ear_threshold)
        g["perclos"].set_value(a.perclos, s.perclos_low, a.perclos >= s.perclos_low)
        g["mar"].set_value(a.mar if eyes else None, s.yawn_mar, a.mar > s.yawn_mar)
        g["pitch"].set_value(a.pitch if seen else None, s.head_nod_deg, a.pitch > s.head_nod_deg)
        g["roll"].set_value(a.roll if seen else None, s.head_tilt_deg, abs(a.roll) > s.head_tilt_deg)
        self.blinks.setText(str(a.blinks_per_min))
        self.yawns.setText(str(a.yawns))

    def _show_level(self, a: Assessment | None) -> None:
        if a is None:
            name, color, advice, signs = "Not monitoring", theme.MUTED, "Press Start to begin.", ""
        elif not a.face_visible and a.level == Level.NORMAL:
            name, color, advice, signs = "No face", theme.MUTED, "Nothing can be measured right now.", ""
        else:
            name, color, advice = theme.LEVEL_NAME[a.level], theme.LEVEL_COLOR[a.level], theme.LEVEL_ADVICE[a.level]
            signs = "\n".join(s.message for s in a.signs)
        self.level_name.setText(name)
        self.level_name.setStyleSheet(f"font-size: 30px; font-weight: 600; color: {color};")
        self.level_advice.setText(advice)
        self.level_signs.setText(signs)

    def _refresh_sound_button(self) -> None:
        self.sound_button.setText("Sound on" if self.settings.sound_enabled else "Sound off")
        self.sound_button.setEnabled(self.player.available)
        if not self.player.available:
            self.sound_button.setToolTip("No audio player was found on this system.")

    def closeEvent(self, event) -> None:
        if monitor := self.monitor:
            monitor.stop()
            monitor.wait(5000)
        self.player.close()
        super().closeEvent(event)
