"""Alert tones. They play in the background, so the video never freezes."""

from __future__ import annotations

import io
import math
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from .analyzer import Level

RATE = 22_050
# (frequency in Hz, length in s); frequency 0 is silence.
PATTERNS = {
    Level.LOW: ((660, 0.18),),
    Level.MEDIUM: ((880, 0.18), (0, 0.08), (880, 0.18)),
    Level.CRITICAL: ((1175, 0.16), (0, 0.06), (1480, 0.16), (0, 0.06)) * 2,
}
REPEAT_S = {Level.LOW: 30.0, Level.MEDIUM: 8.0, Level.CRITICAL: 2.0}


def tone_wav(pattern: tuple[tuple[int, float], ...]) -> bytes:
    """A mono 16-bit WAV file. Short fades avoid clicks."""
    samples, fade = [], int(RATE * 0.008)
    for freq, length in pattern:
        n = int(RATE * length)
        for i in range(n):
            gain = min(1.0, i / fade, (n - i) / fade) * 0.6
            samples.append(int(32767 * gain * math.sin(2 * math.pi * freq * i / RATE)))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buffer.getvalue()


class AlertSchedule:
    """Decides when to sound: at once when the level rises, then at an interval that depends on the level."""

    def __init__(self) -> None:
        self._level, self._last = Level.NORMAL, -math.inf

    def due(self, t: float, level: Level) -> bool:
        rose, self._level = level > self._level, level
        if level == Level.NORMAL or not (rose or t - self._last >= REPEAT_S[level]):
            return False
        self._last = t
        return True


class SoundPlayer:
    """Uses what the operating system already has. `available` is False if there is no player."""

    def __init__(self) -> None:
        self._command = next(([path] for name in ("afplay", "paplay", "aplay") if (path := shutil.which(name))), None)
        self.available = sys.platform == "win32" or self._command is not None
        self._folder = tempfile.TemporaryDirectory(prefix="fatigue-monitor-", ignore_cleanup_errors=True)
        self._files: dict[Level, Path] = {}
        for level, pattern in PATTERNS.items():
            self._files[level] = Path(self._folder.name) / f"{level.name.lower()}.wav"
            self._files[level].write_bytes(tone_wav(pattern))

    def play(self, level: Level) -> None:
        if not self.available or level not in self._files:
            return
        try:
            if sys.platform == "win32":
                import winsound

                winsound.PlaySound(str(self._files[level]), winsound.SND_FILENAME | winsound.SND_ASYNC)
            else:
                subprocess.Popen([*self._command, str(self._files[level])], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        except (OSError, RuntimeError):
            self.available = False  # an alert tone must never stop the monitoring

    def close(self) -> None:
        if sys.platform == "win32":
            import winsound

            winsound.PlaySound(None, 0)
        self._folder.cleanup()
