import sys
import cv2
from datetime import datetime

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton,
    QSlider, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame,
    QMessageBox, QSizePolicy, QTextEdit
)

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap, QShortcut, QKeySequence

from air_mouse import AirMouseWorker
from config import config


BG = "#090e17"
PANEL = "#111a27"
BORDER = "#253448"
CYAN = "#46d9e8"
GREEN = "#4cdaa5"
GOLD = "#f0c36a"
PURPLE = "#ae8bff"
RED = "#ff7185"
WHITE = "#edf4fc"
MUTED = "#8495aa"


class Panel(QFrame):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Panel")


class AirControlGUI(QMainWindow):

    def __init__(self):
        super().__init__()

        self.worker = None
        self.is_paused = False
        self.last_frame = None
        self.previous_action = "—"
        self.previous_gesture = "NO HAND"

        self.setWindowTitle("AirControl Pro")
        self.resize(1360, 850)
        self.setMinimumSize(1050, 700)

        self.setStyleSheet("""
            QWidget {
                color: #edf4fc;
                font-family: "Segoe UI";
                font-size: 12px;
            }

            QWidget#Root {
                background: #090e17;
            }

            QFrame#Panel {
                background: #111a27;
                border: 1px solid #253448;
                border-radius: 11px;
            }

            QFrame#CameraPanel {
                background: #070c14;
                border: 1px solid #2b4358;
                border-radius: 10px;
            }

            QLabel#Brand {
                font-size: 23px;
                font-weight: 900;
                letter-spacing: 2px;
                color: #f2f7ff;
            }

            QLabel#Subtitle {
                color: #8495aa;
                font-size: 10px;
                letter-spacing: 1px;
            }

            QLabel#Section {
                color: #9aafc7;
                font-size: 10px;
                font-weight: bold;
                letter-spacing: 1.5px;
            }

            QLabel#Muted {
                color: #8495aa;
                font-size: 10px;
            }

            QLabel#GestureName {
                color: #46d9e8;
                font-size: 29px;
                font-weight: 800;
            }

            QLabel#ActionValue {
                color: #4cdaa5;
                font-size: 22px;
                font-weight: bold;
            }

            QLabel#MetricValue {
                color: #46d9e8;
                font-size: 15px;
                font-weight: bold;
            }

            QLabel#Status {
                background: #192638;
                border: 1px solid #344a62;
                border-radius: 6px;
                padding: 8px 12px;
                color: #f0c36a;
                font-weight: bold;
            }

            QPushButton {
                background: #1a293b;
                border: 1px solid #334a63;
                border-radius: 6px;
                padding: 10px 7px;
                color: #e5f0ff;
                font-weight: bold;
            }

            QPushButton:hover {
                background: #253b53;
                border-color: #46d9e8;
            }

            QPushButton:disabled {
                background: #111a27;
                color: #536276;
                border-color: #202d3d;
            }

            QPushButton#StartButton {
                background: #075c50;
                border: 1px solid #23c7a5;
            }

            QPushButton#StopButton {
                background: #57283a;
                border: 1px solid #d45b78;
            }

            QPushButton#InvisibilityButton {
                background: #352956;
                border: 1px solid #9b7be6;
            }

            QSlider::groove:horizontal {
                height: 4px;
                background: #2a3a4e;
                border-radius: 2px;
            }

            QSlider::sub-page:horizontal {
                background: #46d9e8;
                border-radius: 2px;
            }

            QSlider::handle:horizontal {
                background: white;
                border: 2px solid #46d9e8;
                width: 12px;
                margin: -5px 0;
                border-radius: 7px;
            }

            QTextEdit {
                background: #0b131e;
                color: #a9bacd;
                border: 1px solid #253448;
                border-radius: 6px;
                padding: 6px;
                font-family: Consolas;
                font-size: 10px;
            }
        """)

        self.build_ui()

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

        self.fullscreen_shortcut = QShortcut(
            QKeySequence("F11"), self
        )
        self.fullscreen_shortcut.activated.connect(
            self.toggle_fullscreen
        )

        self.reset_shortcut = QShortcut(
            QKeySequence("R"), self
        )
        self.reset_shortcut.activated.connect(
            self.reset_calibration
        )

        self.help_shortcut = QShortcut(
            QKeySequence("F1"), self
        )
        self.help_shortcut.activated.connect(
            self.show_shortcuts
        )

    # ------------------------------------------------------
    # HELPERS
    # ------------------------------------------------------

    def section(self, text):

        label = QLabel(text)
        label.setObjectName("Section")

        return label

    def make_metric(self, name, value):

        box = QFrame()

        box.setStyleSheet("""
            QFrame {
                background: #0b1420;
                border: 1px solid #253448;
                border-radius: 7px;
            }
        """)

        layout = QVBoxLayout(box)
        layout.setContentsMargins(9, 7, 9, 7)
        layout.setSpacing(3)

        heading = QLabel(name.upper())
        heading.setObjectName("Muted")

        result = QLabel(value)
        result.setObjectName("MetricValue")

        layout.addWidget(heading)
        layout.addWidget(result)

        return box, result

    def add_log(self, message):

        timestamp = datetime.now().strftime("%H:%M:%S")

        self.activity_log.append(
            f"[{timestamp}]  {message}"
        )

        scrollbar = self.activity_log.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    # ------------------------------------------------------
    # BUILD UI
    # ------------------------------------------------------

    def build_ui(self):

        root_widget = QWidget()
        root_widget.setObjectName("Root")

        self.setCentralWidget(root_widget)

        root = QVBoxLayout(root_widget)
        root.setContentsMargins(18, 14, 18, 13)
        root.setSpacing(10)

        # HEADER
        header = QHBoxLayout()
        header.setSpacing(10)

        brand = QVBoxLayout()
        brand.setSpacing(2)

        title = QLabel("AIRCONTROL PRO")
        title.setObjectName("Brand")

        subtitle = QLabel(
            "GESTURE CONTROL SYSTEM  /  REAL-TIME INTERFACE"
        )
        subtitle.setObjectName("Subtitle")

        brand.addWidget(title)
        brand.addWidget(subtitle)

        header.addLayout(brand)
        header.addStretch()

        self.clock = QLabel("--:--:--")

        self.clock.setStyleSheet(
            "color: #46d9e8; font-size: 15px; font-weight: bold;"
        )

        header.addWidget(self.clock)

        self.status_label = QLabel("● STANDBY")
        self.status_label.setObjectName("Status")

        header.addSpacing(12)
        header.addWidget(self.status_label)

        root.addLayout(header)

        self.clock_timer = QTimer(self)

        self.clock_timer.timeout.connect(
            lambda: self.clock.setText(
                datetime.now().strftime("%H:%M:%S")
            )
        )

        self.clock_timer.start(1000)

        # MAIN CONTENT
        main = QHBoxLayout()
        main.setSpacing(12)

        # LEFT SIDE
        left = QVBoxLayout()
        left.setSpacing(10)

        # CURRENT GESTURE + LAST ACTION
        highlight_row = QHBoxLayout()
        highlight_row.setSpacing(10)

        # CURRENT GESTURE
        gesture_panel = Panel()

        gesture_layout = QVBoxLayout(gesture_panel)
        gesture_layout.setContentsMargins(17, 13, 17, 13)
        gesture_layout.setSpacing(7)

        gesture_layout.addWidget(
            self.section("CURRENT GESTURE")
        )

        gesture_content = QHBoxLayout()
        gesture_content.setSpacing(15)

        self.gesture_icon = QLabel("✋")
        self.gesture_icon.setStyleSheet("font-size: 52px;")
        self.gesture_icon.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        self.gesture_icon.setFixedWidth(85)

        gesture_text = QVBoxLayout()
        gesture_text.setSpacing(7)

        self.gesture_name = QLabel("NO HAND")
        self.gesture_name.setObjectName("GestureName")

        self.gesture_description = QLabel(
            "Place one hand in front of the camera"
        )
        self.gesture_description.setObjectName("Muted")
        self.gesture_description.setWordWrap(True)

        self.hand_state_label = QLabel("WAITING FOR HAND")

        self.hand_state_label.setStyleSheet(
            f"color: {MUTED}; font-size: 10px; font-weight: bold;"
        )

        gesture_text.addWidget(self.gesture_name)
        gesture_text.addWidget(self.gesture_description)
        gesture_text.addSpacing(5)
        gesture_text.addWidget(self.hand_state_label)
        gesture_text.addStretch()

        gesture_content.addWidget(self.gesture_icon)
        gesture_content.addLayout(gesture_text, 1)

        gesture_layout.addLayout(gesture_content, 1)

        highlight_row.addWidget(gesture_panel, 6)

        # LAST ACTION
        action_panel = Panel()

        action_layout = QVBoxLayout(action_panel)
        action_layout.setContentsMargins(16, 13, 16, 13)
        action_layout.setSpacing(10)

        action_layout.addWidget(
            self.section("LAST ACTION")
        )

        self.action_value = QLabel("—")
        self.action_value.setObjectName("ActionValue")
        self.action_value.setWordWrap(True)

        self.action_description = QLabel(
            "No action performed yet"
        )
        self.action_description.setObjectName("Muted")
        self.action_description.setWordWrap(True)

        action_layout.addStretch()
        action_layout.addWidget(self.action_value)
        action_layout.addWidget(self.action_description)
        action_layout.addStretch()

        highlight_row.addWidget(action_panel, 4)

        left.addLayout(highlight_row, 3)

        # COMPACT GESTURE GUIDE
        guide_panel = Panel()

        guide_layout = QVBoxLayout(guide_panel)
        guide_layout.setContentsMargins(13, 10, 13, 10)
        guide_layout.setSpacing(7)

        guide_layout.addWidget(
            self.section("GESTURE GUIDE")
        )

        gesture_items = [

            ("👌", "PINCH", "Left click", CYAN),

            ("✌️", "TWO FINGERS", "Right click", GOLD),

            ("👍", "THUMBS UP", "Toggle invisibility", PURPLE),

            ("👎", "THUMBS DOWN", "Cancel effect", RED),

            ("🤘", "ROCK SIGN", "Emoji burst", GOLD),

            ("👍👍", "DOUBLE THUMBS", "Heart burst", RED),

            ("🫶", "HAND HEART", "Floating hearts", RED),

            ("✌️✌️", "DOUBLE PEACE", "Celebration", GOLD),

            ("👐", "DOUBLE OPEN PALM", "Wave effect", GREEN),

            ("✊", "FIST + MOVE", "Volume up/down", CYAN),

            ("🖐️", "OPEN PALM + MOVE", "Brightness up/down", GOLD),
        ]

        self.guide_labels = {}

        guide_grid = QGridLayout()
        guide_grid.setHorizontalSpacing(9)
        guide_grid.setVerticalSpacing(7)

        for index, (symbol, name, action, color) in enumerate(
            gesture_items
        ):

            item = QFrame()

            item.setStyleSheet("""
                QFrame {
                    background: #0c1521;
                    border: 1px solid #202f42;
                    border-radius: 7px;
                }
            """)

            item_layout = QHBoxLayout(item)
            item_layout.setContentsMargins(7, 5, 7, 5)
            item_layout.setSpacing(7)

            icon = QLabel(symbol)
            icon.setFixedWidth(34)

            icon.setAlignment(
                Qt.AlignmentFlag.AlignCenter
            )

            icon.setStyleSheet(
                "font-size: 19px;"
            )

            text = QVBoxLayout()
            text.setSpacing(1)

            gesture_label = QLabel(name)

            gesture_label.setStyleSheet(
                f"color: {color}; font-size: 9px; font-weight: bold;"
            )

            action_label = QLabel(action)
            action_label.setObjectName("Muted")

            action_label.setStyleSheet(
                "color: #8495aa; font-size: 9px;"
            )

            text.addWidget(gesture_label)
            text.addWidget(action_label)

            item_layout.addWidget(icon)
            item_layout.addLayout(text, 1)

            guide_grid.addWidget(
                item,
                index // 2,
                index % 2
            )

            self.guide_labels[name] = gesture_label

        guide_layout.addLayout(guide_grid)

        left.addWidget(guide_panel, 4)

        # PERFORMANCE METRICS
        metrics_panel = Panel()

        metrics_layout = QVBoxLayout(metrics_panel)
        metrics_layout.setContentsMargins(12, 9, 12, 10)
        metrics_layout.setSpacing(7)

        metrics_layout.addWidget(
            self.section("SYSTEM PERFORMANCE")
        )

        metric_grid = QGridLayout()
        metric_grid.setSpacing(7)

        metric_definitions = [
            ("FPS", "--", "fps_value"),
            ("LATENCY", "-- ms", "latency_value"),
            ("DETECTION", "--%", "detection_value"),
            ("UPTIME", "00:00:00", "uptime_value"),
            ("AVG FPS", "--", "avg_fps_value"),
            ("FRAMES", "0", "frames_value"),
        ]

        for index, (name, initial, attribute) in enumerate(
            metric_definitions
        ):

            card, value = self.make_metric(name, initial)

            setattr(self, attribute, value)

            metric_grid.addWidget(card, 0, index)

        metrics_layout.addLayout(metric_grid)

        left.addWidget(metrics_panel, 1)

        main.addLayout(left, 7)

        # RIGHT SIDE
        right = QVBoxLayout()
        right.setSpacing(10)

        # COMPACT CAMERA PREVIEW
        camera_panel = Panel()
        camera_panel.setObjectName("CameraPanel")
        camera_panel.setMaximumHeight(235)

        camera_panel_layout = QVBoxLayout(camera_panel)
        camera_panel_layout.setContentsMargins(11, 9, 11, 9)
        camera_panel_layout.setSpacing(7)

        camera_header = QHBoxLayout()

        camera_header.addWidget(
            self.section("CAMERA PREVIEW")
        )

        camera_header.addStretch()

        self.camera_indicator = QLabel("● STANDBY")

        self.camera_indicator.setStyleSheet(
            f"color: {GOLD}; font-size: 9px; font-weight: bold;"
        )

        camera_header.addWidget(self.camera_indicator)

        camera_panel_layout.addLayout(camera_header)

        self.camera_preview = QLabel("CAMERA OFFLINE")

        self.camera_preview.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        self.camera_preview.setFixedSize(260, 155)

        self.camera_preview.setSizePolicy(
            QSizePolicy.Policy.Fixed,
            QSizePolicy.Policy.Fixed
        )

        self.camera_preview.setStyleSheet("""
            background: #050a11;
            color: #70859e;
            border: 1px solid #263b51;
            border-radius: 7px;
            font-size: 11px;
            font-weight: bold;
        """)

        camera_center = QHBoxLayout()
        camera_center.addStretch()
        camera_center.addWidget(self.camera_preview)
        camera_center.addStretch()

        camera_panel_layout.addLayout(camera_center)

        footer = QHBoxLayout()

        self.hand_indicator = QLabel(
            "HAND: NOT DETECTED"
        )

        self.hand_indicator.setStyleSheet(
            f"color: {MUTED}; font-size: 9px; font-weight: bold;"
        )

        self.camera_resolution = QLabel(
            f"{config.camera_width} × {config.camera_height}"
        )

        self.camera_resolution.setStyleSheet(
            f"color: {MUTED}; font-size: 9px;"
        )

        footer.addWidget(self.hand_indicator)
        footer.addStretch()
        footer.addWidget(self.camera_resolution)

        camera_panel_layout.addLayout(footer)

        right.addWidget(camera_panel, 0)

        # QUICK CALIBRATION
        calibration_panel = Panel()

        calibration_layout = QVBoxLayout(calibration_panel)
        calibration_layout.setContentsMargins(13, 11, 13, 11)
        calibration_layout.setSpacing(7)

        calibration_layout.addWidget(
            self.section("QUICK CALIBRATION")
        )

        self.sensitivity_value = QLabel()
        self.response_value = QLabel()
        self.zone_value = QLabel()

        self.sensitivity_slider = self.make_slider(
            5, 20, int(config.sensitivity * 10),
            self.change_sensitivity
        )

        self.response_slider = self.make_slider(
            5, 15, int(config.responsiveness * 10),
            self.change_responsiveness
        )

        self.zone_slider = self.make_slider(
            40, 95, int(config.zone_width * 100),
            self.change_zone
        )

        self.add_calibration_row(
            calibration_layout,
            "Sensitivity",
            self.sensitivity_slider,
            self.sensitivity_value
        )

        self.add_calibration_row(
            calibration_layout,
            "Responsiveness",
            self.response_slider,
            self.response_value
        )

        self.add_calibration_row(
            calibration_layout,
            "Tracking zone",
            self.zone_slider,
            self.zone_value
        )

        reset_button = QPushButton("RESET SETTINGS [R]")

        reset_button.clicked.connect(
            self.reset_calibration
        )

        calibration_layout.addWidget(reset_button)

        right.addWidget(calibration_panel, 1)
        right.addStretch()

        main.addLayout(right, 3)

        root.addLayout(main, 1)

        # BOTTOM: COMMAND CENTER + ACTIVITY LOG
        bottom = QHBoxLayout()
        bottom.setSpacing(10)

        command_panel = Panel()

        command_layout = QVBoxLayout(command_panel)
        command_layout.setContentsMargins(12, 10, 12, 10)
        command_layout.setSpacing(8)

        command_layout.addWidget(
            self.section("COMMAND CENTER")
        )

        buttons = QHBoxLayout()
        buttons.setSpacing(7)

        self.start_button = QPushButton("▶  START")
        self.start_button.setObjectName("StartButton")
        self.start_button.clicked.connect(
            self.start_tracking
        )

        self.pause_button = QPushButton("Ⅱ  PAUSE")
        self.pause_button.setEnabled(False)
        self.pause_button.clicked.connect(
            self.toggle_pause
        )

        self.stop_button = QPushButton("■  STOP")
        self.stop_button.setObjectName("StopButton")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(
            self.stop_tracking
        )

        self.capture_button = QPushButton("◎  CAPTURE [B]")
        self.capture_button.setEnabled(False)
        self.capture_button.clicked.connect(
            self.capture_background
        )

        self.invisibility_button = QPushButton(
            "◈  INVISIBILITY [I]"
        )

        self.invisibility_button.setObjectName(
            "InvisibilityButton"
        )

        self.invisibility_button.setEnabled(False)

        self.invisibility_button.clicked.connect(
            self.toggle_invisibility
        )

        for button in (
            self.start_button,
            self.pause_button,
            self.stop_button,
            self.capture_button,
            self.invisibility_button
        ):

            buttons.addWidget(button, 1)

        command_layout.addLayout(buttons)

        self.invisibility_status = QLabel(
            "INVISIBILITY OFF  /  BACKGROUND NOT CAPTURED"
        )

        self.invisibility_status.setObjectName("Muted")

        command_layout.addWidget(
            self.invisibility_status
        )

        bottom.addWidget(command_panel, 7)

        # ACTIVITY LOG
        log_panel = Panel()

        log_layout = QVBoxLayout(log_panel)
        log_layout.setContentsMargins(11, 10, 11, 10)
        log_layout.setSpacing(7)

        log_layout.addWidget(
            self.section("ACTIVITY LOG")
        )

        self.activity_log = QTextEdit()
        self.activity_log.setReadOnly(True)
        self.activity_log.setMinimumWidth(220)
        self.activity_log.setMinimumHeight(90)

        log_layout.addWidget(self.activity_log)

        bottom.addWidget(log_panel, 3)

        root.addLayout(bottom)

        self.update_slider_labels()

        self.add_log(
            "AirControl interface initialized."
        )

    # ------------------------------------------------------
    # CALIBRATION HELPERS
    # ------------------------------------------------------

    def make_slider(self, minimum, maximum, value, callback):

        slider = QSlider(
            Qt.Orientation.Horizontal
        )

        slider.setRange(minimum, maximum)
        slider.setValue(value)
        slider.valueChanged.connect(callback)

        return slider

    def add_calibration_row(
        self,
        parent,
        name,
        slider,
        value_label
    ):

        row = QHBoxLayout()

        label = QLabel(name)

        label.setStyleSheet(
            f"color: {MUTED}; font-size: 10px;"
        )

        value_label.setStyleSheet(
            f"color: {CYAN}; font-weight: bold;"
        )

        row.addWidget(label)
        row.addStretch()
        row.addWidget(value_label)

        parent.addLayout(row)
        parent.addWidget(slider)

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

        self.add_log(
            "Calibration settings reset."
        )

    # ------------------------------------------------------
    # TRACKING
    # ------------------------------------------------------

    def start_tracking(self):

        if self.worker and self.worker.isRunning():
            return

        self.worker = AirMouseWorker()

        self.worker.frame_ready.connect(
            self.update_camera
        )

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

        self.worker.reaction_triggered.connect(
            self.handle_reaction_triggered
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

        self.is_paused = False

        self.pause_button.setText("Ⅱ  PAUSE")

        self.status_label.setText(
            "● INITIALIZING"
        )

        self.add_log(
            "Tracking initialization requested."
        )

    def toggle_pause(self):

        if not self.worker or not self.worker.isRunning():
            return

        self.worker.toggle_tracking()

        self.is_paused = not self.is_paused

        self.pause_button.setText(
            "▶  RESUME" if self.is_paused
            else "Ⅱ  PAUSE"
        )

        self.add_log(
            "Tracking paused." if self.is_paused
            else "Tracking resumed."
        )

    def stop_tracking(self):

        if self.worker and self.worker.isRunning():

            self.worker.stop()

            self.pause_button.setEnabled(False)
            self.stop_button.setEnabled(False)
            self.capture_button.setEnabled(False)
            self.invisibility_button.setEnabled(False)

            self.status_label.setText(
                "● STOPPING"
            )

            self.add_log(
                "Tracking shutdown requested."
            )

    def tracking_finished(self):

        self.start_button.setEnabled(True)
        self.pause_button.setEnabled(False)
        self.stop_button.setEnabled(False)
        self.capture_button.setEnabled(False)
        self.invisibility_button.setEnabled(False)

        self.pause_button.setText("Ⅱ  PAUSE")

        self.is_paused = False

        self.update_status("STOPPED")

    # ------------------------------------------------------
    # INVISIBILITY
    # ------------------------------------------------------

    def capture_background(self):

        if not self.worker or not self.worker.isRunning():

            self.update_background_status(
                "Start AirControl before capturing background."
            )

            return

        self.worker.request_background_capture()

        self.add_log(
            "Background capture requested."
        )

    def toggle_invisibility(self):

        if not self.worker or not self.worker.isRunning():

            self.update_background_status(
                "Start AirControl first."
            )

            return

        self.worker.toggle_invisibility()

    def update_background_status(self, message):

        self.invisibility_status.setText(message)

        self.add_log(message)

    def update_invisibility_button(self, enabled):

        self.invisibility_button.setText(
            "◈  INVISIBILITY ON [I]"
            if enabled
            else "◈  INVISIBILITY [I]"
        )

        self.add_log(
            "Invisibility mode enabled."
            if enabled
            else "Invisibility mode disabled."
        )

    # ------------------------------------------------------
    # REACTIONS
    # ------------------------------------------------------

    def handle_reaction_triggered(self, reaction):

        reaction_details = {

            "LIKE": (
                "DOUBLE THUMBS",
                "❤️ Heart burst displayed"
            ),

            "LOVE": (
                "HAND HEART",
                "💖 Floating hearts displayed"
            ),

            "CELEBRATE": (
                "DOUBLE PEACE",
                "🎉 Celebration displayed"
            ),

            "WAVE": (
                "DOUBLE OPEN PALM",
                "👋 Wave effect displayed"
            ),

            "CANCEL": (
                "THUMBS DOWN",
                "🚫 Cancel effect displayed"
            )
        }

        gesture, description = reaction_details.get(
            reaction,
            ("REACTION", "Reaction displayed")
        )

        self.action_value.setText(
            f"{reaction} REACTION"
        )

        self.action_description.setText(
            description
        )

        self.previous_action = (
            f"{reaction} REACTION"
        )

        self.add_log(
            f"Reaction triggered: {gesture}"
        )

    # ------------------------------------------------------
    # LIVE GESTURE AND TELEMETRY
    # ------------------------------------------------------

    def update_telemetry(self, data):

        detected = data["hand_detected"]

        self.fps_value.setText(
            f"{data['fps']:.1f}"
        )

        self.latency_value.setText(
            f"{data['processing_ms']:.1f} ms"
        )

        self.detection_value.setText(
            f"{data['detection_rate']:.1f}%"
        )

        seconds = int(data["uptime"])

        self.uptime_value.setText(
            f"{seconds // 3600:02}:"
            f"{(seconds % 3600) // 60:02}:"
            f"{seconds % 60:02}"
        )

        self.avg_fps_value.setText(
            f"{data['avg_fps']:.1f}"
        )

        self.frames_value.setText(
            str(data["total_frames"])
        )

        self.hand_indicator.setText(
            "HAND: DETECTED"
            if detected
            else "HAND: NOT DETECTED"
        )

        self.hand_indicator.setStyleSheet(
            f"color: {GREEN if detected else MUTED};"
            "font-size: 9px; font-weight: bold;"
        )

        self.camera_indicator.setText(
            "● ONLINE"
            if data["camera_connected"]
            else "● OFFLINE"
        )

        gesture = data.get(
            "current_gesture",
            "UNKNOWN"
        )

        action = data.get(
            "last_action",
            "—"
        )

        self.show_gesture(gesture)

        if (
            action != self.previous_action
            and action != "—"
        ):

            self.action_value.setText(action)

            self.action_description.setText(
                "Latest action performed by AirControl"
            )

            self.add_log(
                f"Action: {action}"
            )

            self.previous_action = action

    def show_gesture(self, gesture):

        descriptions = {

            "PINCH": (
                "👌",
                "Bring thumb and index finger together",
                "LEFT CLICK"
            ),

            "TWO FINGERS": (
                "✌️",
                "Extend index and middle fingers",
                "RIGHT CLICK"
            ),

            "THUMBS UP": (
                "👍",
                "Hold thumbs up to toggle invisibility",
                "INVISIBILITY TOGGLE"
            ),

            "THUMBS DOWN": (
                "👎",
                "Hold thumbs down to cancel the reaction",
                "CANCEL EFFECT"
            ),

            "ROCK SIGN": (
                "🤘",
                "Rock sign reaction triggered with a 🤘 emoji burst",
                "NO ACTION"
            ),

            "LIKE REACTION": (
                "❤️",
                "Double thumbs up detected",
                "HEART BURST"
            ),

            "LOVE REACTION": (
                "🫶",
                "Bring both hands together in a heart shape",
                "FLOATING HEARTS"
            ),

            "CELEBRATE REACTION": (
                "🎉",
                "Show two peace signs together",
                "CELEBRATION"
            ),

            "WAVE REACTION": (
                "👋",
                "Show both open palms",
                "WAVE EFFECT"
            ),

            "CANCEL REACTION": (
                "👎",
                "Thumbs down detected",
                "CANCEL EFFECT"
            ),

            "OPEN PALM": (
                "🖐️",
                "Move your open palm up/down to control screen brightness",
                "BRIGHTNESS CONTROL"
            ),

            "FIST": (
                "✊",
                "Move your closed fist up/down to control system volume",
                "VOLUME CONTROL"
            ),

            "UNKNOWN": (
                "❔",
                "Gesture not recognised",
                "NO ACTION"
            ),

            "NO HAND": (
                "✋",
                "Place one hand in front of the camera",
                "WAITING"
            ),

            "TWO HANDS": (
                "🙌",
                "Two hands detected. Show a reaction gesture",
                "WAITING FOR REACTION"
            )
        }

        icon, description, action = descriptions.get(
            gesture,
            (
                "❔",
                "Gesture not recognised",
                "NO ACTION"
            )
        )

        self.gesture_icon.setText(icon)
        self.gesture_name.setText(gesture)
        self.gesture_description.setText(description)

        if gesture == "NO HAND":

            color = MUTED
            state = "WAITING FOR HAND"

        elif gesture == "UNKNOWN":

            color = GOLD
            state = "GESTURE NOT RECOGNISED"

        elif gesture == "THUMBS DOWN":

            color = RED
            state = "CANCEL GESTURE DETECTED"

        elif "REACTION" in gesture:

            color = RED
            state = "REACTION DETECTED"

        elif gesture == "TWO HANDS":

            color = GOLD
            state = "TWO HANDS DETECTED"

        elif gesture == "FIST":

            color = CYAN
            state = "VOLUME CONTROL - MOVE UP/DOWN"

        elif gesture == "OPEN PALM":

            color = GOLD
            state = "BRIGHTNESS CONTROL - MOVE UP/DOWN"

        else:

            color = GREEN
            state = "GESTURE DETECTED"

        self.gesture_name.setStyleSheet(
            f"color: {color}; font-size: 29px; font-weight: 800;"
        )

        self.hand_state_label.setText(state)

        self.hand_state_label.setStyleSheet(
            f"color: {color}; font-size: 10px; font-weight: bold;"
        )

        if gesture != self.previous_gesture:

            if gesture not in ("NO HAND", "UNKNOWN"):

                self.add_log(
                    f"Gesture detected: {gesture}"
                )

            self.previous_gesture = gesture

    # ------------------------------------------------------
    # CAMERA
    # ------------------------------------------------------

    def update_camera(self, frame):

        self.last_frame = frame.copy()

        self.refresh_camera_preview()

    def refresh_camera_preview(self):

        if self.last_frame is None:
            return

        rgb = cv2.cvtColor(
            self.last_frame,
            cv2.COLOR_BGR2RGB
        )

        height, width, channels = rgb.shape

        image = QImage(
            rgb.data,
            width,
            height,
            channels * width,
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

    def resizeEvent(self, event):

        super().resizeEvent(event)

        if self.last_frame is not None:
            self.refresh_camera_preview()

    # ------------------------------------------------------
    # STATUS
    # ------------------------------------------------------

    def update_status(self, status):

        colors = {
            "ACTIVE": GREEN,
            "PAUSED": GOLD,
            "STOPPED": RED,
            "EMERGENCY STOP": RED
        }

        color = colors.get(status, GOLD)

        self.status_label.setText(
            f"● {status}"
        )

        self.status_label.setStyleSheet(f"""
            background: #192638;
            border: 1px solid {color};
            border-radius: 6px;
            padding: 8px 12px;
            color: {color};
            font-weight: bold;
        """)

        if status == "ACTIVE":

            self.add_log(
                "AirControl is active."
            )

        elif status == "PAUSED":

            self.add_log(
                "AirControl paused."
            )

        elif status == "STOPPED":

            self.add_log(
                "AirControl stopped."
            )

        elif status == "EMERGENCY STOP":

            self.pause_button.setEnabled(False)
            self.stop_button.setEnabled(False)

            self.add_log(
                "Emergency stop activated."
            )

    def show_error(self, message):

        QMessageBox.warning(
            self,
            "AirControl Error",
            message
        )

        self.add_log(
            f"ERROR: {message}"
        )

    # ------------------------------------------------------
    # SHORTCUTS
    # ------------------------------------------------------

    def toggle_fullscreen(self):

        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def show_shortcuts(self):

        QMessageBox.information(
            self,
            "Keyboard Shortcuts",
            "F11  - Toggle fullscreen\n"
            "R    - Reset calibration\n"
            "B    - Capture background\n"
            "I    - Toggle invisibility\n"
            "F1   - Show shortcuts"
        )

    # ------------------------------------------------------
    # CLOSE
    # ------------------------------------------------------

    def closeEvent(self, event):

        if self.worker and self.worker.isRunning():

            self.worker.stop()

            if not self.worker.wait(3000):

                event.ignore()

                QMessageBox.warning(
                    self,
                    "System Shutdown",
                    "Camera worker is still stopping. Please wait."
                )

                return

        event.accept()


def run_app():

    app = QApplication(sys.argv)

    app.setApplicationName("AirControl Pro")

    window = AirControlGUI()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    run_app()