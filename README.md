
# AirControl Pro 🖐️

**Control your Windows mouse using hand gestures.**

AirControl Pro is a Python-based desktop application that uses computer vision and real-time hand tracking to control mouse interactions. It also features an experimental Invisibility Mode that replaces the detected foreground with a captured background.

## ✨ Features

- Real-time hand tracking using MediaPipe.
- Hand gesture-based mouse control.
- Smooth cursor movement.
- Left-click using a pinch gesture.
- Right-click using a two-finger gesture.
- Desktop GUI built with PySide6.
- Adjustable tracking sensitivity and responsiveness.
- Live tracking and performance telemetry.
- Invisibility Mode using real-time person segmentation.
- Background capture for Invisibility Mode.
- Virtual camera output for supported applications.

## 🖥️ Technology Stack

- Python
- OpenCV
- MediaPipe
- PyAutoGUI
- PySide6
- NumPy
- pyvirtualcam

## 📋 Requirements

- Windows 10 or Windows 11
- Python 3.13 (tested development environment)
- Webcam
- Working internet connection for initial dependency installation

## 🚀 Installation

### 1. Clone the repository

```bash
git clone https://github.com/Architraj499/AirControl-Pro.git
cd AirControl-Pro
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

### 3. Activate it

```bash
.venv\Scripts\activate
```

### 4. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 5. Run AirControl Pro

```bash
python main.py
```

## 🖱️ Gesture Controls

| Gesture | Action |
|---|---|
| Pinch | Left Click |
| Two Fingers | Right Click |
| Fist | No Action |
| Joined Palms | Toggle Invisibility Mode |

## 👻 Invisibility Mode

1. Start AirControl Pro.
2. Position your camera in a fixed location.
3. Capture the empty-room background.
4. Enable Invisibility Mode.
5. Use the processed camera output.

The feature uses person segmentation to replace the detected foreground with the captured background.

**Note:** Results depend on lighting, camera stability, and segmentation quality.

## 📷 Virtual Camera

AirControl Pro supports virtual camera output through pyvirtualcam.

You can use OBS Studio to route this output into compatible video conferencing applications.

## 📁 Project Structure

```text
AirControl-Pro/
│
├── air_mouse.py
├── config.py
├── gui.py
├── main.py
├── invisibility_test.py
├── requirements.txt
├── models/
│   ├── hand_landmarker.task
│   └── selfie_multiclass_256x256.tflite
└── README.md
```

## ⚠️ Current Status

AirControl Pro is under active development.

Some features may behave differently depending on hardware, lighting conditions, and webcam quality.

## 📜 License

The original AirControl Pro source code is licensed under the MIT License.

Third-party model files and their attribution details are documented in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
See the `licenses/` directory for the applicable third-party license text.

## 🤝 Contributions

Suggestions, bug reports, and contributions are welcome.

## 👨‍💻 Author

**Archit Raj**

GitHub: [@Architraj499](https://github.com/Architraj499)
