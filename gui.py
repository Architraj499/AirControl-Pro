
import sys
import cv2

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QHBoxLayout,
    QFrame,
    QMessageBox
)

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap, QShortcut, QKeySequence

from air_mouse import AirMouseWorker
from config import config


class AirControlGUI(QMainWindow):

    def __init__(self):
        super().__init__()

        self.worker = None
        self.is_paused = False

        self.setWindowTitle("AirControl Pro")
        self.resize(1100, 760)
        self.setMinimumSize(850, 600)

        self.setStyleSheet("""
            QMainWindow {
                background-color: #10131b;
            }

            QWidget {
                color: #e8eaf0;
                font-family: Segoe UI;
                font-size: 13px;
            }

            QFrame#Panel {
                background-color: #191e2a;
                border: 1px solid #292f40;
                border-radius: 12px;
            }

            QLabel#Heading {
                font-size: 24px;
                font-weight: bold;
                color: #ffffff;
            }

            QLabel#Subheading {
                color: #929bad;
                font-size: 12px;
            }

            QLabel#SectionTitle {
                font-size: 15px;
                font-weight: bold;
                color: #ffffff;
            }

            QLabel#Value {
                color: #64d9ff;
                font-weight: bold;
            }

            QPushButton {
                background-color: #283247;
                color: white;
                border: none;
                border-radius: 7px;
                padding: 10px 16px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #35445e;
            }

            QPushButton:disabled {
                background-color: #202633;
                color: #667085;
            }

            QPushButton#StartButton {
                background-color: #167c58;
            }

            QPushButton#StartButton:hover {
                background-color: #20966c;
            }

            QPushButton#StopButton {
                background-color: #a83245;
            }

            QPushButton#StopButton:hover {
                background-color: #c44055;
            }

            QSlider::groove:horizontal {
                height: 5px;
                background: #343d50;
                border-radius: 2px;
            }

            QSlider::sub-page:horizontal {
                background: #35b9e8;
                border-radius: 2px;
            }

            QSlider::handle:horizontal {
                background: #ffffff;
                width: 14px;
                margin: -5px 0;
                border-radius: 7px;
            }
        """)

        self.build_ui()

        # Keyboard shortcuts
        self.capture_shortcut = QShortcut(
            QKeySequence("B"), self
        )
        self.capture_shortcut.activated.connect(
            self.capture_background
        )

        self.invisibility_shortcut = QShortcut(
            QKeySequence("I"), self
        )
        self.invisibility_shortcut.activated.connect(
            self.toggle_invisibility
        )

    # ======================================
    # UI CONSTRUCTION
    # ======================================

    def build_ui(self):

        central = QWidget()
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(18)

        # Header
        header = QHBoxLayout()
        title_layout = QVBoxLayout()

        title = QLabel("AIRCONTROL PRO")
        title.setObjectName("Heading")

        subtitle = QLabel("Gesture-powered desktop control")
        subtitle.setObjectName("Subheading")

        title_layout.addWidget(title)
        title_layout.addWidget(subtitle)

        self.status_label = QLabel("● STOPPED")
        self.status_label.setStyleSheet(
            "color: #ff647c; font-weight: bold;"
        )

        header.addLayout(title_layout)
        header.addStretch()
        header.addWidget(self.status_label)

        root.addLayout(header)

        # Main content
        content = QHBoxLayout()
        content.setSpacing(18)

        # CAMERA PANEL
        camera_panel = QFrame()
        camera_panel.setObjectName("Panel")

        camera_layout = QVBoxLayout(camera_panel)
        camera_layout.setContentsMargins(16, 16, 16, 16)

        camera_title = QLabel("LIVE CAMERA")
        camera_title.setObjectName("SectionTitle")

        self.camera_preview = QLabel("Camera is not running")
        self.camera_preview.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        self.camera_preview.setMinimumSize(440, 330)
        self.camera_preview.setStyleSheet("""
            background-color: #090c12;
            border-radius: 8px;
            color: #8490a5;
        """)

        # Telemetry labels
        self.hand_status = QLabel("Hand detected: --")
        self.fps_status = QLabel("FPS: --")
        self.processing_status = QLabel("Processing time: -- ms")
        self.camera_status = QLabel("Camera: Disconnected")
        self.uptime_status = QLabel("Uptime: 00:00:00")
        self.avg_fps_status = QLabel("Average FPS: --")
        self.avg_processing_status = QLabel("Average processing: -- ms")
        self.detection_rate_status = QLabel("Detection rate: --%")
        self.total_frames_status = QLabel("Total frames: 0")
        self.hand_loss_status = QLabel("Hand loss: 0.00 s")

        camera_layout.addWidget(camera_title)
        camera_layout.addWidget(self.camera_preview, 1)
        camera_layout.addWidget(self.hand_status)
        camera_layout.addWidget(self.fps_status)
        camera_layout.addWidget(self.processing_status)
        camera_layout.addWidget(self.camera_status)
        camera_layout.addWidget(self.uptime_status)
        camera_layout.addWidget(self.avg_fps_status)
        camera_layout.addWidget(self.avg_processing_status)
        camera_layout.addWidget(self.detection_rate_status)
        camera_layout.addWidget(self.total_frames_status)
        camera_layout.addWidget(self.hand_loss_status)

        # SETTINGS PANEL
        settings_panel = QFrame()
        settings_panel.setObjectName("Panel")
        settings_panel.setMinimumWidth(270)
        settings_panel.setMaximumWidth(330)

        settings_layout = QVBoxLayout(settings_panel)
        settings_layout.setContentsMargins(18, 18, 18, 18)
        settings_layout.setSpacing(14)

        settings_title = QLabel("CALIBRATION")
        settings_title.setObjectName("SectionTitle")
        settings_layout.addWidget(settings_title)

        # Sensitivity
        self.sensitivity_value = QLabel()
        self.sensitivity_value.setObjectName("Value")

        self.sensitivity_slider = QSlider(
            Qt.Orientation.Horizontal
        )
        self.sensitivity_slider.setRange(5, 20)
        self.sensitivity_slider.setValue(
            int(config.sensitivity * 10)
        )
        self.sensitivity_slider.valueChanged.connect(
            self.change_sensitivity
        )

        settings_layout.addWidget(QLabel("Cursor sensitivity"))
        settings_layout.addWidget(self.sensitivity_slider)
        settings_layout.addWidget(self.sensitivity_value)

        # Responsiveness
        self.response_value = QLabel()
        self.response_value.setObjectName("Value")

        self.response_slider = QSlider(
            Qt.Orientation.Horizontal
        )
        self.response_slider.setRange(5, 15)
        self.response_slider.setValue(
            int(config.responsiveness * 10)
        )
        self.response_slider.valueChanged.connect(
            self.change_responsiveness
        )

        settings_layout.addWidget(QLabel("Responsiveness"))
        settings_layout.addWidget(self.response_slider)
        settings_layout.addWidget(self.response_value)

        # Tracking zone
        self.zone_value = QLabel()
        self.zone_value.setObjectName("Value")

        self.zone_slider = QSlider(
            Qt.Orientation.Horizontal
        )
        self.zone_slider.setRange(40, 95)
        self.zone_slider.setValue(
            int(config.zone_width * 100)
        )
        self.zone_slider.valueChanged.connect(
            self.change_zone
        )

        settings_layout.addWidget(QLabel("Tracking zone"))
        settings_layout.addWidget(self.zone_slider)
        settings_layout.addWidget(self.zone_value)

        # Reset calibration
        self.reset_button = QPushButton("Reset Calibration")
        self.reset_button.clicked.connect(
            self.reset_calibration
        )
        settings_layout.addWidget(self.reset_button)

        settings_layout.addStretch()

        content.addWidget(camera_panel, 1)
        content.addWidget(settings_panel)

        root.addLayout(content, 1)

        # CONTROL PANEL
        controls = QHBoxLayout()
        controls.setSpacing(10)

        self.start_button = QPushButton("Start Tracking")
        self.start_button.setObjectName("StartButton")
        self.start_button.clicked.connect(self.start_tracking)

        self.pause_button = QPushButton("Pause")
        self.pause_button.setEnabled(False)
        self.pause_button.clicked.connect(self.toggle_pause)

        self.stop_button = QPushButton("Stop")
        self.stop_button.setObjectName("StopButton")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_tracking)

        self.capture_button = QPushButton("Capture Background (B)")
        self.capture_button.setEnabled(False)
        self.capture_button.clicked.connect(
            self.capture_background
        )

        self.invisibility_button = QPushButton(
            "Turn Invisibility ON (I)"
        )
        self.invisibility_button.setEnabled(False)
        self.invisibility_button.clicked.connect(
            self.toggle_invisibility
        )

        controls.addWidget(self.start_button)
        controls.addWidget(self.pause_button)
        controls.addWidget(self.stop_button)
        controls.addWidget(self.capture_button)
        controls.addWidget(self.invisibility_button)

        root.addLayout(controls)

        # Invisibility status
        self.invisibility_status = QLabel(
            "Invisibility: OFF | Background: Not captured"
        )
        self.invisibility_status.setObjectName("Subheading")
        self.invisibility_status.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        root.addWidget(self.invisibility_status)

        # Footer
        footer = QLabel(
            "AIRCONTROL PRO  |  MediaPipe + OpenCV + PySide6"
        )
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.setObjectName("Subheading")

        root.addWidget(footer)

        self.update_slider_labels()

    # ======================================
    # CALIBRATION
    # ======================================

    def update_slider_labels(self):

        self.sensitivity_value.setText(
            f"{config.sensitivity:.1f}x"
        )

        self.response_value.setText(
            f"{config.responsiveness:.1f}x"
        )

        self.zone_value.setText(
            f"{config.zone_width * 100:.0f}%"
        )

    def change_sensitivity(self, value):

        config.sensitivity = value / 10
        self.update_slider_labels()

    def change_responsiveness(self, value):

        config.responsiveness = value / 10
        self.update_slider_labels()

    def change_zone(self, value):

        config.zone_width = value / 100
        config.zone_height = value / 100
        self.update_slider_labels()

    def reset_calibration(self):

        config.sensitivity = 1.0
        config.responsiveness = 1.0
        config.zone_width = 0.80
        config.zone_height = 0.80

        self.sensitivity_slider.setValue(10)
        self.response_slider.setValue(10)
        self.zone_slider.setValue(80)

        self.update_slider_labels()

    # ======================================
    # TRACKING CONTROLS
    # ======================================

    def start_tracking(self):

        if self.worker and self.worker.isRunning():
            return

        self.worker = AirMouseWorker()

        self.worker.frame_ready.connect(self.update_camera)

        self.worker.telemetry_updated.connect(
            self.update_telemetry
        )

        self.worker.status_changed.connect(
            self.update_status
        )

        self.worker.error_occurred.connect(
            self.show_error
        )

        self.worker.background_status.connect(
            self.update_background_status
        )

        self.worker.invisibility_changed.connect(
            self.update_invisibility_button
        )

        self.worker.finished.connect(
            self.tracking_finished
        )

        self.worker.start()

        self.start_button.setEnabled(False)
        self.pause_button.setEnabled(True)
        self.stop_button.setEnabled(True)
        self.capture_button.setEnabled(True)
        self.invisibility_button.setEnabled(True)

        self.pause_button.setText("Pause")
        self.is_paused = False

        self.status_label.setText("● STARTING")
        self.status_label.setStyleSheet(
            "color: #e5c45b; font-weight: bold;"
        )

    def toggle_pause(self):

        if not self.worker or not self.worker.isRunning():
            return

        self.worker.toggle_tracking()

        self.is_paused = not self.is_paused

        self.pause_button.setText(
            "Resume" if self.is_paused else "Pause"
        )

    def stop_tracking(self):

        if self.worker and self.worker.isRunning():

            self.worker.stop()

            self.pause_button.setEnabled(False)
            self.stop_button.setEnabled(False)
            self.capture_button.setEnabled(False)
            self.invisibility_button.setEnabled(False)

            self.status_label.setText("● STOPPING")

    def tracking_finished(self):

        self.start_button.setEnabled(True)
        self.pause_button.setEnabled(False)
        self.stop_button.setEnabled(False)
        self.capture_button.setEnabled(False)
        self.invisibility_button.setEnabled(False)

        self.pause_button.setText("Pause")
        self.is_paused = False

        if self.status_label.text() != "● EMERGENCY STOP":

            self.status_label.setText("● STOPPED")
            self.status_label.setStyleSheet(
                "color: #ff647c; font-weight: bold;"
            )

    # ======================================
    # INVISIBILITY CONTROLS
    # ======================================

    def capture_background(self):

        if not self.worker or not self.worker.isRunning():
            self.update_background_status(
                "Start AirControl before capturing background."
            )
            return

        self.worker.request_background_capture()

    def toggle_invisibility(self):

        if not self.worker or not self.worker.isRunning():
            self.update_background_status(
                "Start AirControl first."
            )
            return

        self.worker.toggle_invisibility()

    def update_background_status(self, message):

        self.invisibility_status.setText(message)

    def update_invisibility_button(self, enabled):

        self.invisibility_button.setText(
            "Turn Invisibility OFF (I)"
            if enabled
            else "Turn Invisibility ON (I)"
        )

    # ======================================
    # TELEMETRY
    # ======================================

    def update_telemetry(self, data):

        self.fps_status.setText(
            f"FPS: {data['fps']:.1f}"
        )

        self.processing_status.setText(
            f"Processing time: {data['processing_ms']:.2f} ms"
        )

        hand = "YES" if data["hand_detected"] else "NO"

        self.hand_status.setText(
            f"Hand detected: {hand}"
        )

        camera = (
            "Connected"
            if data["camera_connected"]
            else "Disconnected"
        )

        self.camera_status.setText(
            f"Camera: {camera}"
        )

        seconds = data["uptime"]

        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        secs = seconds % 60

        self.uptime_status.setText(
            f"Uptime: {hours:02}:{minutes:02}:{secs:02}"
        )

        self.avg_fps_status.setText(
            f"Average FPS: {data['avg_fps']:.1f}"
        )

        self.avg_processing_status.setText(
            f"Average processing: {data['avg_processing_ms']:.2f} ms"
        )

        self.detection_rate_status.setText(
            f"Detection rate: {data['detection_rate']:.1f}%"
        )

        self.total_frames_status.setText(
            f"Total frames: {data['total_frames']}"
        )

        self.hand_loss_status.setText(
            f"Hand loss: {data['hand_loss_duration']:.2f} s"
        )

    # ======================================
    # CAMERA DISPLAY
    # ======================================

    def update_camera(self, frame):

        rgb = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        h, w, channels = rgb.shape

        image = QImage(
            rgb.data,
            w,
            h,
            channels * w,
            QImage.Format.Format_RGB888
        ).copy()

        pixmap = QPixmap.fromImage(image)

        self.camera_preview.setPixmap(
            pixmap.scaled(
                self.camera_preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
        )

    # ======================================
    # STATUS AND ERRORS
    # ======================================

    def update_status(self, status):

        if status == "EMERGENCY STOP":

            self.status_label.setText("● EMERGENCY STOP")
            self.status_label.setStyleSheet(
                "color: #ff465f; font-weight: bold;"
            )

            self.pause_button.setEnabled(False)
            self.stop_button.setEnabled(False)

        elif status == "ACTIVE":

            self.status_label.setText("● ACTIVE")
            self.status_label.setStyleSheet(
                "color: #42d99b; font-weight: bold;"
            )

        elif status == "PAUSED":

            self.status_label.setText("● PAUSED")
            self.status_label.setStyleSheet(
                "color: #e5c45b; font-weight: bold;"
            )

        elif status == "STOPPED":

            self.status_label.setText("● STOPPED")
            self.status_label.setStyleSheet(
                "color: #ff647c; font-weight: bold;"
            )

    def show_error(self, message):

        QMessageBox.warning(
            self,
            "AirControl Error",
            message
        )

    # ======================================
    # WINDOW CLOSE
    # ======================================

    def closeEvent(self, event):

        if self.worker and self.worker.isRunning():

            self.worker.stop()

            if not self.worker.wait(3000):

                event.ignore()

                QMessageBox.warning(
                    self,
                    "Please wait",
                    "Camera worker is still stopping."
                )

                return

        event.accept()


# ======================================
# APPLICATION ENTRY
# ======================================

def run_app():

    app = QApplication(sys.argv)

    window = AirControlGUI()
    window.show()

    sys.exit(app.exec())
