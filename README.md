
# AirControl Pro 🖐️

**Control your Windows desktop using hand gestures.**

AirControl Pro is a Python-based desktop application that uses computer vision and real-time hand tracking to let you interact with your computer without a traditional mouse.

It combines gesture-based mouse control, desktop volume and brightness controls, and an experimental Invisibility Mode in one desktop application.

---

## ✨ Features

### 🖐️ Hand Gesture Control
- Real-time hand tracking using MediaPipe.
- Gesture-based mouse interaction.
- Smooth cursor movement.
- Left-click using a pinch gesture.
- Right-click using a two-finger gesture.
- Fist gesture recognition.
- Joined-palms gesture for toggling Invisibility Mode.

### 🖥️ Desktop Controls
- Volume adjustment using supported hand gestures.
- Screen brightness adjustment using supported hand gestures.
- Adjustable tracking sensitivity and responsiveness.
- Live tracking and performance telemetry.

### 👻 Invisibility Mode
- Real-time person segmentation.
- Background capture.
- Foreground replacement using the captured background.
- Virtual camera output for supported applications.

### 🎛️ Desktop GUI
- Graphical user interface built with PySide6.
- Access to application controls and settings.
- Live hand-tracking feedback.

---

## 🖥️ Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core application |
| OpenCV | Computer vision |
| MediaPipe | Hand tracking and segmentation |
| PyAutoGUI | Mouse interaction |
| PySide6 | Desktop GUI |
| NumPy | Image and numerical processing |
| Pycaw | Windows audio control |
| Screen Brightness Control | Display brightness adjustment |
| pyvirtualcam | Virtual camera output |

---

## 📋 System Requirements

### For the Windows Executable
- Windows 10 or Windows 11.
- Webcam.
- Compatible display and audio hardware.
- Sufficient system resources for real-time computer vision.

### For Running from Source
- Windows 10 or Windows 11.
- Python 3.13 (development environment).
- Webcam.
- Internet connection for installing dependencies.

---

## 🚀 Download and Installation

### Option 1: Windows Executable (Recommended)

You do not need to install Python separately when using a self-contained Windows build.

1. Visit the [AirControl Pro Releases](https://github.com/Architraj499/AirControl-Pro/releases/latest) page.
2. Open the latest release.
3. Download the Windows `.exe` file from the Assets section.
4. Save the downloaded file on your computer.
5. Run the executable.
6. Allow webcam access when requested.
7. Follow the application's on-screen instructions.

**Note:** The Windows executable will be available in the v2.0.0 release once published.

### Option 2: Run from Source

#### 1. Clone the repository

```bash
git clone https://github.com/Architraj499/AirControl-Pro.git
cd AirControl-Pro
```

#### 2. Create a virtual environment

```bash
python -m venv .venv
```

#### 3. Activate the virtual environment

```bash
.venv\Scripts\activate
```

#### 4. Install dependencies

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

#### 5. Run the application

```bash
python main.py
```

---

## 🖱️ Gesture Controls

| Gesture | Action |
|---|---|
| Pinch | Left Click |
| Two Fingers | Right Click |
| Fist | No Action |
| Joined Palms | Toggle Invisibility Mode |

Volume and brightness adjustment are available through the application's supported gesture controls.

---

## 🔊 Volume and Brightness Control

AirControl Pro includes desktop-level volume and screen brightness adjustment.

- Volume Control: Adjust Windows audio volume.
- Brightness Control: Adjust compatible display brightness.

Actual availability depends on the connected audio and display hardware.

---

## 👻 Invisibility Mode

Invisibility Mode uses person segmentation to replace the detected foreground with a previously captured background.

### How to Use

1. Launch AirControl Pro.
2. Position your webcam in a fixed location.
3. Make sure the camera view is clear.
4. Capture the empty-room background.
5. Enable Invisibility Mode.
6. View the processed camera output.

**Important:** Results depend on lighting, camera stability, background consistency, and segmentation quality.

---

## 📷 Virtual Camera

AirControl Pro supports virtual camera output through `pyvirtualcam`.

OBS Studio can be used to route the output into compatible video conferencing and streaming applications.

Additional setup may be required depending on the virtual camera configuration.

---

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
├── AirControlPro.spec
│
├── models/
│   ├── hand_landmarker.task
│   └── selfie_multiclass_256x256.tflite
│
├── licenses/
├── LICENSE
├── THIRD_PARTY_NOTICES.md
└── README.md
```

---

## ⚠️ Troubleshooting

### Webcam Not Working
- Check whether your webcam is connected.
- Allow camera access in Windows privacy settings.
- Close other applications currently using the webcam.

### Hand Tracking Issues
- Ensure your hand is visible to the camera.
- Maintain sufficient lighting.
- Avoid placing multiple objects in front of your hand.

### Brightness Control Not Working
- Check whether your display supports software brightness adjustment.
- External monitors may require separate brightness-control support.

### Volume Control Not Working
- Check your Windows audio output device.
- Verify that the selected audio device is available.

### Invisibility Mode Issues
- Keep the webcam stationary.
- Capture a clean background.
- Avoid major lighting changes.

---

## 📜 License

The original AirControl Pro source code is licensed under the MIT License.

Third-party model files and their attribution details are documented in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

See the `licenses/` directory for applicable third-party license information.

---

## 🤝 Contributions

Suggestions, bug reports, and contributions are welcome.

If you encounter an issue, please report it through the repository's GitHub Issues section.

---

## 👨‍💻 Author

**Archit Raj**

GitHub: [@Architraj499](https://github.com/Architraj499)

**Repository:** [AirControl Pro](https://github.com/Architraj499/AirControl-Pro)

---

<p align="center">
  Made with ❤️ using Python and Computer Vision.
</p>
