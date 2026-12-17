"""Finds or downloads the MediaPipe face model, and checks that the file is the expected one."""

from __future__ import annotations

import hashlib
import urllib.request
from collections.abc import Callable
from pathlib import Path

from .settings import data_dir

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
)
MODEL_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"
FILE_NAME = "face_landmarker.task"


class ModelError(Exception):
    """The model is missing or damaged. The message tells the user what to do."""


def _is_valid(path: Path) -> bool:
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == MODEL_SHA256


def ensure_model(progress: Callable[[float], None] = lambda _: None, folder: Path | None = None) -> Path:
    """Return the model's path, downloading it (about 4 MB) the first time."""
    target = (folder or data_dir() / "models") / FILE_NAME
    for candidate in (target, Path("models") / FILE_NAME):
        if _is_valid(candidate):
            return candidate
    part = target.with_suffix(".part")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(MODEL_URL, timeout=20) as response, part.open("wb") as out:
            total, done = int(response.headers.get("Content-Length") or 0), 0
            while chunk := response.read(64 * 1024):
                out.write(chunk)
                done += len(chunk)
                if total:
                    progress(done / total)
        if not _is_valid(part):
            raise ModelError("The downloaded face model is damaged. Check your connection and try again.")
        part.replace(target)
    except OSError as e:
        raise ModelError(
            f"Could not download the face model ({e}). Connect to the internet and try again, or download it "
            f"yourself from {MODEL_URL} into {target.parent}."
        ) from e
    finally:
        part.unlink(missing_ok=True)
    return target
