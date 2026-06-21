# Virtual Hand Gesture Control System

## 📌 Overview

The Virtual Hand Gesture Control System is a computer vision-based application that allows users to control mouse operations using hand gestures. It enables touchless interaction with the computer using real-time hand tracking and gesture recognition.

---

## 🚀 Features

* Real-time hand tracking using webcam
* Cursor movement using index finger
* Left click using thumb and index finger pinch
* Right click using thumb and middle finger pinch
* Scroll functionality using gesture recognition
* Touchless system control using hand gestures

---

## 🛠️ Tech Stack

**Programming Language:**

* Python

**Libraries & Tools:**

* OpenCV
* MediaPipe
* PyAutoGUI
* NumPy

---

## ⚙️ How It Works

1. The system captures live video using a webcam.
2. MediaPipe detects hand landmarks in real-time.
3. Specific gestures are identified based on finger positions.
4. Detected gestures are mapped to mouse actions such as movement, clicks, and scrolling.
5. PyAutoGUI executes the corresponding system actions.

---

## 💻 Installation & Setup

1. Clone the repository:

```id="a1b2c3"
git clone https://github.com/your-username/hand-gesture-control.git
```

2. Navigate to the project folder:

```id="d4e5f6"
cd hand-gesture-control
```

3. Install required libraries:

```id="g7h8i9"
pip install opencv-python mediapipe pyautogui numpy
```

4. Run the project:

```id="j1k2l3"
python main.py
```

---

## 📊 Project Type

Computer vision-based application tested in a local environment.

---

## ⚠️ Limitations

* Requires good lighting conditions for accurate detection
* Performance may vary based on camera quality
* Occasional false gesture detection

---

## 📈 Future Improvements

* Improve gesture recognition accuracy
* Add more gesture controls
* Optimize performance for low-end systems
* Deploy as a desktop application

---

## 👨‍💻 Author

**Pranav Ganpat Nalang**

* GitHub: https://github.com/pranavnalang12
* LinkedIn: https://linkedin.com/in/pranav-nalang

---

## 📄 License

This project is for educational purposes.
