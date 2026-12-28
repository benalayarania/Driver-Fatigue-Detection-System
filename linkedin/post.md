🚗 I updated my driver drowsiness detection project, and it now has a full dashboard.

The first version was a single Python script. I rebuilt it as a desktop application that watches the driver's face through a webcam and shows, live:

👁️ Eye opening, blink rate and the share of the last minute with eyes closed
🥱 Mouth opening, to detect yawns
🙂 Head drop and sideways tilt, in degrees
📈 A chart of the last 30 seconds
📝 A session log with the time and reason of each alert

The dashboard has four levels: Awake, Early signs, Drowsy and Danger. When I close my eyes for 1.5 seconds, it switches to Danger.

What I learned from rebuilding it:
• Measuring in seconds instead of frames makes alerts independent of camera speed.
• My first version measured yawns incorrectly. I found the error and fixed it.
• Everyone's eyes are different, so I added a five-second personal calibration.

🔒 Images are analysed on your own device. They are never saved or sent.

🛠️ Python, MediaPipe, OpenCV, Qt (PySide6), plus JavaScript for the browser version

You can try it in your browser, with your webcam or the built-in simulation:
👉 https://benalayarania.github.io/Driver-Fatigue-Detection-System/

Code:
💻 https://github.com/benalayarania/Driver-Fatigue-Detection-System

This is a student project for demonstration, not a certified safety system. The next step is to measure its accuracy on a public dataset.

What would you add to it? 👇

#Python #ComputerVision #OpenCV #MediaPipe #MachineLearning #RoadSafety #StudentProject
