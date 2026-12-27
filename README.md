# Driver Fatigue Monitor

A desktop application that watches a driver's face through a webcam and warns about signs of drowsiness: long eye closures, yawning and a dropping head. Built with Python, MediaPipe, OpenCV and Qt.

**[Try the live demo in your browser](https://benalayarania.github.io/Driver-Fatigue-Detection-System/)** with your webcam or the built-in simulation, nothing to install.

![The application showing a critical alert during the simulation](docs/critical.png)

> **Student project, for demonstration only.** It is not a medical device or a certified safety system, its thresholds have not been validated on drivers, and it cannot prevent accidents. Never rely on it to stay safe while driving.

## Features

- **Eye tracking**: Eye Aspect Ratio (EAR), blink rate, length of each closure, and PERCLOS (share of the last minute with eyes closed)
- **Yawn detection** with the Mouth Aspect Ratio (MAR); short mouth movements such as talking are ignored
- **Head position** in degrees: forward drop, sideways tilt, and turning away
- **Four levels**: Awake, Early signs, Drowsy, Danger, each with the reason and what to do
- **Sound alerts** that get more insistent with the level, and can be muted
- **Personal calibration** in five seconds, because eye shape and camera position differ
- **Adjustable thresholds**, checked for contradictions and saved
- **Three sources**: webcam, video file, or a built-in simulation that needs no camera
- **Clear messages** when the camera is missing, busy, blocked or unplugged
- **Private**: pictures are analysed in memory on your computer, never saved or sent

| Awake | Settings |
|---|---|
| ![Normal state](docs/normal.png) | ![Settings window](docs/settings.png) |

The pictures show the built-in simulation.

## Install

You need Python 3.10 or newer (tested with 3.12).

```bash
git clone https://github.com/benalayarania/Driver-Fatigue-Detection-System.git
cd Driver-Fatigue-Detection-System
python -m venv .venv
.venv\Scripts\activate          # Windows; on Linux or macOS: source .venv/bin/activate
pip install -e .
```

## Run

```bash
python -m fatigue_monitor                    # choose a source, then press Start (or F5)
python -m fatigue_monitor --demo             # simulation, no camera needed
python -m fatigue_monitor --video drive.mp4  # recorded video
```

The first time you use a webcam or a video, the app downloads Google's face model (about 4 MB) and checks its SHA-256 fingerprint. After that it works offline.

**For better results**, sit facing the camera in even light, press **Calibrate**, and look ahead normally for five seconds.

## Web demo

The page in `docs/` is a browser version of the detection rules, hosted with GitHub Pages. It uses MediaPipe for the web and the default thresholds, and pictures stay on your device. `tests/test_web.py` feeds the same data to the Python and JavaScript analysers and checks that the results match (it needs Node.js). Video files, adjustable thresholds and saved calibration are only in the desktop app.

## How it works

```mermaid
flowchart LR
  S[Webcam, video<br>or simulation] --> D[MediaPipe<br>478 face points]
  D --> M[EAR, MAR,<br>head angles]
  M --> A[Analyser:<br>durations and history]
  A --> L[Level and reasons]
  L --> U[Window]
  L --> O[Sound]
```

| Sign | Default rule | Level |
|---|---|---|
| Eyes closed | 0.8 s / 1.5 s | Drowsy / Danger |
| PERCLOS over one minute | 12% / 22% | Early signs / Drowsy |
| Yawns in five minutes | 1 / 3 | Early signs / Drowsy |
| Head dropped forward | more than 18° for 1.5 s | Drowsy |
| Head tilted sideways | more than 20° for 1.5 s | Early signs |
| Two different "Drowsy" signs together | | Danger |

Design choices worth knowing:

- **Everything is measured in seconds, not frames**, so a slow camera behaves like a fast one.
- **Levels rise at once but fall only after three calm seconds**, which avoids flickering alerts.
- **Eyes and mouth are ignored when the head is turned more than 35°**, because the ratios are then meaningless.
- **Detection runs in its own thread.** If the window is busy it skips drawing, never analysing.

### What changed from the first version

Version 2 was a single script. Besides the new structure and interface, this version fixes real errors:

- The mouth ratio mixed horizontal distances into the opening, so yawns were measured wrongly.
- Alerts depended on the number of frames, and so on the speed of the camera.
- Playing a sound paused the video.

The original is kept in the [`original-version`](https://github.com/benalayarania/Driver-Fatigue-Detection-System/tree/original-version) branch.

## Project structure

```
src/fatigue_monitor/
├── metrics.py        EAR, MAR and head angles (pure functions)
├── analyzer.py       signs, history and levels (no camera, no window)
├── calibration.py    personal baseline
├── settings.py       thresholds, validation, saving
├── detector.py       MediaPipe face landmarks
├── model.py          model download and check
├── sources.py        webcam, video file, simulation
├── sound.py          alert tones and when to play them
├── worker.py         background thread
└── ui/               window, gauges, timeline, settings form
docs/                 web demo
tests/                68 tests
tools/screenshots.py  regenerates the pictures above
```

## Tests

```bash
pip install -e ".[dev]"
python -m pytest
ruff check .
```

The tests cover the geometry, every alert rule at several frame rates, calibration, damaged settings files, download failures, and the real window running off screen. One test uses the real model on a portrait you supply, and is skipped otherwise:

```bash
FATIGUE_TEST_FACE=portrait.jpg python -m pytest
```

On the development laptop, detecting and analysing one 640×480 picture took about 11 ms (median of 200 runs, using the same photo).

## Limitations

- Accuracy has **not** been measured on a labelled dataset or with real drivers.
- Sunglasses, strong backlight, darkness or a covered mouth reduce or prevent detection.
- It follows one face, and cannot tell a driver from a passenger.
- PERCLOS needs 20 seconds of data before it counts.

## Future improvements

- Measure accuracy on a public drowsiness dataset and tune the defaults from the results
- Export a session summary
- Package a Windows installer

## Author

Rania Ben Alaya, [@benalayarania](https://github.com/benalayarania)

The face model is provided by [Google MediaPipe](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker) and downloaded separately. EAR follows Soukupová and Čech, *Real-Time Eye Blink Detection using Facial Landmarks* (2016).
