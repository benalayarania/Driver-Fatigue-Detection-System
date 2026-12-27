"""The web demo (docs/core.js) must judge exactly like the Python analyser."""

import json
import random
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest

from fatigue_monitor.analyzer import FatigueAnalyzer
from fatigue_monitor.metrics import Measurement, measure
from fatigue_monitor.sources import SimulatedSource

CORE = Path(__file__).resolve().parents[1] / "docs" / "core.js"
JS = """
const F = require(process.argv[1]), d = JSON.parse(require('fs').readFileSync(0, 'utf8')), a = new F.Analyzer();
console.log(JSON.stringify({
  frames: d.frames.map(([t, m]) => {
    const r = a.update(t, m);
    return [r.level, r.blinks, r.yawns, r.perclos, r.ear, r.signs.map(s => s[0])];
  }),
  script: d.times.map(t => { const m = F.script(t); return [m.ear, m.mar, m.pitch, m.yaw, m.roll]; }),
  faces: d.faces.map(([p, m]) => { const r = F.measure(p, m); return [r.ear, r.mar, r.pitch, r.yaw, r.roll]; }),
}));
"""


def values(m):
    return [m.ear, m.mar, m.pitch, m.yaw, m.roll]


def drive(seed):
    """Five minutes of changing states at an uneven frame rate, with lost faces and pauses."""
    rng, t, frames = random.Random(seed), 0.0, []
    while t < 300:
        state = rng.choice(["awake", "awake", "blink", "sleep", "yawn", "nod", "tilt", "turn", "gone", "pause"])
        if state == "pause":
            t += rng.uniform(0.4, 2)
        end = t + (rng.uniform(0.05, 0.5) if state == "blink" else rng.uniform(0.5, 6))
        while t < end:
            t += rng.uniform(0.02, 0.09)
            m = Measurement(
                rng.uniform(0.02, 0.24) if state in ("blink", "sleep") else rng.uniform(0.25, 0.35),
                rng.uniform(0.5, 0.9) if state == "yawn" else 0.05,
                rng.uniform(17, 30) if state == "nod" else rng.uniform(-5, 5),
                rng.uniform(30, 50) if state == "turn" else rng.uniform(-10, 10),
                rng.uniform(19, 30) if state == "tilt" else rng.uniform(-5, 5))
            frames.append((t, None if state == "gone" else m))
    return frames


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
@pytest.mark.parametrize("seed", ["simulation", 1, 2, 3])
def test_same_results_as_python(seed):
    frames = [(n / 30, SimulatedSource.script(n / 30)) for n in range(3600)] if seed == "simulation" else drive(seed)
    rng = np.random.default_rng(0)
    faces = [(rng.uniform(0, 640, (478, 2)), rng.normal(size=(4, 4))) for _ in range(20)]
    times = [n * 0.37 for n in range(400)]
    data = {
        "frames": [(t, m and asdict(m)) for t, m in frames],
        "times": times,
        "faces": [(p.tolist(), m.flatten().tolist()) for p, m in faces],
    }
    run = subprocess.run(["node", "-e", JS, str(CORE)], input=json.dumps(data), capture_output=True, text=True,
                         check=True)
    js, analyzer, levels = json.loads(run.stdout), FatigueAnalyzer(), set()
    for (t, m), got in zip(frames, js["frames"], strict=True):
        a = analyzer.update(t, m)
        levels.add(a.level)
        assert got[:3] == [a.level, a.blinks_per_min, a.yawns], t
        assert got[3:5] == pytest.approx([a.perclos, a.ear], abs=1e-9), t
        assert got[5] == [s.kind for s in a.signs], t
    assert len(levels) >= 3  # the comparison really covered alerts
    assert np.allclose(js["script"], [values(SimulatedSource.script(t)) for t in times])
    assert np.allclose(js["faces"], [values(measure(p, m)) for p, m in faces])
