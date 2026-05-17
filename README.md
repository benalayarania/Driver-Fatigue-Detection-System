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

```bash
pip install opencv-python mediapipe numpy scipy pygame
```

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

⭐ Don't forget to star the repository if you like the project!
