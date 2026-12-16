# 🚗 Driver Drowsiness Detection System

A real-time AI-powered driver drowsiness detection system developed using Python, OpenCV, and MediaPipe.
The system monitors eye closure, yawning, and head tilt to detect fatigue levels and alert the driver before dangerous situations occur.

---

## ✨ Features

* 👁 Real-time eye tracking using EAR (Eye Aspect Ratio)
* 😮 Yawning detection using MAR (Mouth Aspect Ratio)
* 🧠 Fatigue level classification (Normal / Low / Medium / Critical)
* 🔔 Smart sound alerts based on drowsiness level
* 📊 Live dashboard with FPS and fatigue indicators
* 🎥 Webcam-based detection
* 🤖 AI facial landmark detection using MediaPipe Tasks API

---

## 🛠 Technologies Used

* Python
* OpenCV
* MediaPipe
* NumPy
* SciPy
* Pygame

---

## 🚀 Installation

A recent Python 3 and a webcam are required.

```bash
git clone https://github.com/benalayarania/Driver-Fatigue-Detection-System.git
cd Driver-Fatigue-Detection-System
python -m venv .venv
.venv\Scripts\activate        # Windows (use: source .venv/bin/activate on Linux/macOS)
pip install -r requirements.txt
```

On first run the script downloads the MediaPipe `face_landmarker.task` model (~30 MB) from Google's public MediaPipe model storage and saves it next to the script. If the download fails, it prints the URL so you can fetch the file manually. `pygame` is optional: without it, sound alerts are disabled.

---

## ▶️ Run The Project

```bash
python detection_somnolence_v2.py
```

---

## 📌 How It Works

The system analyzes:

* Eye closure duration
* Eye Aspect Ratio (EAR)
* Mouth opening ratio (MAR)
* Head inclination

Then it classifies the driver's condition into fatigue levels and triggers visual/audio alerts when necessary.


---

## 🎯 Project Goal

The main objective of this project is to improve road safety by detecting early signs of driver fatigue and reducing accident risks caused by drowsiness.

---

## 👩‍💻 Author

**Rania Ben Alaya**
Freelance Web Developer & Computer Engineering Student

---

## ⚠️ Limitations

- Educational/portfolio project: it is **not** a certified safety system and must not be relied on to prevent accidents.
- Detection thresholds (EAR, MAR, head tilt) are fixed constants at the top of `detection_somnolence_v2.py` and have not been formally evaluated on a labelled dataset.
- No automated tests yet; the code lives in a single script.

## 🔭 Future improvements

- Split the script into modules (detection, alerting, UI) and add unit tests for the EAR/MAR calculations
- Make thresholds configurable and calibrate them per user
- Evaluate accuracy on a public dataset and document the results

⭐ Don't forget to star the repository if you like the project!
