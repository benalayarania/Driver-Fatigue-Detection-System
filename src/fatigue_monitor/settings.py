"""User-adjustable settings, validated and stored as JSON."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


def data_dir() -> Path:
    """Per-user folder for settings, calibration and the downloaded model."""
    if override := os.environ.get("FATIGUE_MONITOR_HOME"):
        return Path(override)
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "fatigue-monitor"


def _opt(default, low, high, label, help_text, unit=""):
    return field(default=default, metadata=dict(low=low, high=high, label=label, help=help_text, unit=unit))


@dataclass
class Settings:
    """Durations are in seconds, so behaviour does not depend on the camera's frame rate."""

    eye_closed_ratio: float = _opt(
        0.72, 0.5, 0.9, "Eye-closed ratio", "Eyes count as closed below this share of your calibrated EAR.")
    microsleep_warn_s: float = _opt(
        0.8, 0.4, 3.0, "Long blink", "Closure length that raises a medium alert.", "s")
    microsleep_critical_s: float = _opt(
        1.5, 0.8, 5.0, "Eyes closed", "Closure length that raises a critical alert.", "s")
    perclos_low: float = _opt(
        0.12, 0.05, 0.5, "PERCLOS, low", "Share of the last minute with eyes closed: low alert.")
    perclos_medium: float = _opt(
        0.22, 0.08, 0.7, "PERCLOS, medium", "Share of the last minute with eyes closed: medium alert.")
    yawn_mar: float = _opt(
        0.55, 0.3, 1.0, "Yawn mouth ratio", "Mouth opening (MAR) that counts as a possible yawn.")
    yawn_min_s: float = _opt(
        1.2, 0.5, 4.0, "Yawn length", "How long the mouth must stay open to count as a yawn.", "s")
    yawns_medium: int = _opt(
        3, 2, 10, "Yawns, medium", "Yawns within five minutes that raise a medium alert.")
    head_tilt_deg: float = _opt(
        20.0, 10.0, 45.0, "Sideways tilt", "Head roll from your neutral position.", "°")
    head_nod_deg: float = _opt(
        18.0, 8.0, 45.0, "Head drop", "Downward pitch from your neutral position.", "°")
    head_hold_s: float = _opt(
        1.5, 0.5, 5.0, "Head hold time", "How long the head must stay tilted or dropped.", "s")
    alert_hold_s: float = _opt(
        3.0, 0.5, 10.0, "Alert hold", "How long signs must be gone before the level goes down.", "s")
    sound_enabled: bool = field(default=True, metadata=dict(label="Sound alerts", help="Play a tone on alerts."))
    camera_index: int = field(default=0, metadata=dict(low=0, high=9, label="Camera", help="Camera number."))

    def validate(self) -> list[str]:
        """Return human-readable problems; an empty list means the settings are usable."""
        problems = []
        for f in fields(self):
            value, low, high = getattr(self, f.name), f.metadata.get("low"), f.metadata.get("high")
            if low is not None and not low <= value <= high:
                problems.append(f"{f.metadata['label']} must be between {low} and {high}.")
        if self.microsleep_critical_s <= self.microsleep_warn_s:
            problems.append("“Eyes closed” must be longer than “Long blink”.")
        if self.perclos_medium <= self.perclos_low:
            problems.append("“PERCLOS, medium” must be higher than “PERCLOS, low”.")
        return problems

    @classmethod
    def from_dict(cls, raw: dict) -> Settings:
        """Build settings from untrusted data: unknown keys are ignored, bad values fall back to defaults."""
        clean, defaults = {}, cls()
        for f in fields(cls):
            kind, value = type(getattr(defaults, f.name)), raw.get(f.name)
            is_bool = isinstance(value, bool)
            if kind is bool and is_bool:
                clean[f.name] = value
            elif kind is not bool and not is_bool and isinstance(value, (int, float)):
                low, high = f.metadata["low"], f.metadata["high"]
                if low <= value <= high:
                    clean[f.name] = kind(value)
        settings = cls(**clean)
        return settings if not settings.validate() else defaults

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        try:
            raw = json.loads((path or data_dir() / "settings.json").read_text("utf-8"))
        except (OSError, ValueError):
            return cls()
        return cls.from_dict(raw) if isinstance(raw, dict) else cls()

    def save(self, path: Path | None = None) -> None:
        path = path or data_dir() / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), "utf-8")
