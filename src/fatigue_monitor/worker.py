"""Background thread: read a frame, measure it, judge it, tell the window."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

import cv2
import numpy as np
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from .analyzer import Assessment, FatigueAnalyzer, Level
from .calibration import Calibration, CalibrationError, Calibrator
from .metrics import LEFT_EYE, RIGHT_EYE
from .model import ModelError, ensure_model
from .settings import Settings
from .sources import SourceError

log = logging.getLogger(__name__)
EYE_BGR = {
    Level.NORMAL: (138, 195, 76),
    Level.LOW: (76, 201, 242),
    Level.MEDIUM: (74, 153, 242),
    Level.CRITICAL: (107, 107, 255),
}


class Monitor(QThread):
    status = Signal(str)
    assessed = Signal(object, float)  # Assessment, time: sent for every change of level
    updated = Signal(QImage, object, float, float)  # picture, Assessment, time, frames per second
    calibrating = Signal(float)
    calibrated = Signal(object)
    calibration_failed = Signal(str)
    failed = Signal(str)

    def __init__(self, make_source: Callable, settings: Settings, calibration: Calibration) -> None:
        super().__init__()
        self._make_source = make_source
        self._analyzer = FatigueAnalyzer(settings, calibration)
        self._stop, self._want_calibration = threading.Event(), threading.Event()
        self._shown = threading.Event()  # set when the window has drawn the last picture
        self._shown.set()

    # Called from the window.
    def stop(self) -> None:
        self._stop.set()

    def calibrate(self) -> None:
        self._want_calibration.set()

    def frame_shown(self) -> None:
        self._shown.set()

    def apply_settings(self, settings: Settings) -> None:
        self._analyzer.settings = settings

    def run(self) -> None:
        source = detector = None
        try:
            self.status.emit("Opening the source…")
            source = self._make_source()
            if not source.is_simulation:
                self.status.emit("Loading the face model…")
                model = ensure_model(lambda p: self.status.emit(f"Downloading the face model… {p:.0%}"))
                from .detector import FaceDetector  # slow import, so only when needed

                detector = FaceDetector(model)
            self._loop(source, detector)
        except (SourceError, ModelError) as e:
            self.failed.emit(str(e))
        except Exception as e:
            log.exception("Monitoring stopped")
            self.failed.emit(f"Monitoring stopped because of an unexpected error: {e}")
        finally:
            if detector:
                detector.close()
            if source:
                source.close()

    def _loop(self, source, detector) -> None:
        calibrator: Calibrator | None = None
        level = Level.NORMAL
        fps, previous = 0.0, time.monotonic()
        while not self._stop.is_set() and (frame := source.read()) is not None:
            measurement, points = frame.simulated, None
            if detector and (found := detector.detect(frame.image, frame.t)):
                measurement, points = found.measurement, found.points

            if self._want_calibration.is_set():
                self._want_calibration.clear()
                calibrator = Calibrator()
            if calibrator:
                progress = calibrator.add(frame.t, measurement)
                self.calibrating.emit(progress)
                if progress >= 1:
                    self._finish(calibrator)
                    calibrator = None

            assessment = self._analyzer.update(frame.t, measurement)
            if assessment.level != level:
                level = assessment.level
                self.assessed.emit(assessment, frame.t)
            now = time.monotonic()
            rate = 1 / max(now - previous, 1e-3)
            fps, previous = (0.9 * fps + 0.1 * rate if fps else rate), now
            # If the window is busy, skip drawing this frame. It was still analysed.
            if self._shown.is_set():
                self._shown.clear()
                picture = to_qimage(draw_eyes(frame.image, points, assessment))
                self.updated.emit(picture, assessment, frame.t, fps)

    def _finish(self, calibrator: Calibrator) -> None:
        try:
            result = calibrator.result()
        except CalibrationError as e:
            self.calibration_failed.emit(str(e))
        else:
            self._analyzer.calibration = result
            self._analyzer.reset()
            self.calibrated.emit(result)


def draw_eyes(image: np.ndarray, points: np.ndarray | None, a: Assessment) -> np.ndarray:
    if points is not None:
        for eye in (LEFT_EYE, RIGHT_EYE):
            cv2.polylines(image, [points[list(eye)].astype(np.int32)], True, EYE_BGR[a.level], 2, cv2.LINE_AA)
    return image


def to_qimage(bgr: np.ndarray) -> QImage:
    bgr = np.ascontiguousarray(bgr)
    height, width = bgr.shape[:2]
    return QImage(bgr.data, width, height, bgr.strides[0], QImage.Format.Format_BGR888).copy()
