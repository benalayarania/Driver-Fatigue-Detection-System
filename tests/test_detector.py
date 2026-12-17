"""Runs the real MediaPipe model. Skipped when the model file has not been downloaded."""

import os
from pathlib import Path

import numpy as np
import pytest

from fatigue_monitor.model import FILE_NAME, _is_valid
from fatigue_monitor.settings import data_dir

MODEL = next((p for p in (Path("models") / FILE_NAME, data_dir() / "models" / FILE_NAME) if _is_valid(p)), None)
pytestmark = pytest.mark.skipif(MODEL is None, reason="face model not downloaded")


def test_no_face_in_an_empty_picture_and_repeated_times_are_accepted():
    from fatigue_monitor.detector import FaceDetector

    blank = np.zeros((240, 320, 3), np.uint8)
    with FaceDetector(MODEL) as detector:
        assert detector.detect(blank, 1.0) is None
        assert detector.detect(blank, 1.0) is None  # MediaPipe itself refuses equal timestamps


@pytest.mark.skipif("FATIGUE_TEST_FACE" not in os.environ, reason="set FATIGUE_TEST_FACE to a portrait photo")
def test_real_face_gives_plausible_values_and_tilt_follows_the_picture():
    import cv2

    from fatigue_monitor.detector import FaceDetector

    # imdecode, so that paths with accents also work on Windows
    image = cv2.imdecode(np.fromfile(os.environ["FATIGUE_TEST_FACE"], np.uint8), cv2.IMREAD_COLOR)
    height, width = image.shape[:2]
    turn = cv2.getRotationMatrix2D((width / 2, height / 2), 20, 1)  # 20° counter-clockwise
    with FaceDetector(MODEL) as detector:
        upright = detector.detect(image, 0).measurement
    with FaceDetector(MODEL) as detector:
        turned = detector.detect(cv2.warpAffine(image, turn, (width, height)), 0).measurement
    assert 0.1 < upright.ear < 0.5 and 0 <= upright.mar < 1
    assert turned.roll - upright.roll == pytest.approx(20, abs=5)
    assert turned.ear == pytest.approx(upright.ear, abs=0.06)
