"""MediaPipe face landmark detection."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

from .metrics import Measurement, measure


@dataclass(frozen=True)
class Detection:
    measurement: Measurement
    points: np.ndarray  # (478, 2), in pixels


class FaceDetector:
    """Follows one face through a video. Use as a context manager, or call close()."""

    def __init__(self, model: Path) -> None:
        options = vision.FaceLandmarkerOptions(
            # Read here, because MediaPipe cannot open paths with accents on Windows.
            base_options=BaseOptions(model_asset_buffer=model.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,  # tracks between frames: faster and steadier than IMAGE
            num_faces=1,
            output_facial_transformation_matrixes=True,
        )
        self._landmarker = vision.FaceLandmarker.create_from_options(options)
        self._last_ms = -1

    def detect(self, frame_bgr: np.ndarray, t: float) -> Detection | None:
        height, width = frame_bgr.shape[:2]
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
        self._last_ms = max(self._last_ms + 1, int(t * 1000))  # must always increase
        result = self._landmarker.detect_for_video(image, self._last_ms)
        if not result.face_landmarks:
            return None
        points = np.array([(p.x * width, p.y * height) for p in result.face_landmarks[0]])
        return Detection(measure(points, result.facial_transformation_matrixes[0]), points)

    def close(self) -> None:
        self._landmarker.close()

    def __enter__(self) -> FaceDetector:
        return self

    def __exit__(self, *_) -> None:
        self.close()
