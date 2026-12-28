
import cv2
import mediapipe as mp
import pyautogui
import time
import threading

import numpy as np
import pyvirtualcam

from pathlib import Path
from collections import deque

from PySide6.QtCore import QThread, Signal

from config import config


MODEL_PATH = Path("models/hand_landmarker.task")
SEGMENTATION_MODEL_PATH = Path(
    "models/selfie_multiclass_256x256.tflite"
)

CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17)
]


class AirMouseWorker(QThread):

    frame_ready = Signal(object)
    status_changed = Signal(str)
    error_occurred = Signal(str)
    telemetry_updated = Signal(dict)
    invisibility_changed = Signal(bool)
    background_status = Signal(str)

    def __init__(self):
        super().__init__()

        self.running = True
        self.tracking_enabled = True

        self.screen_w, self.screen_h = pyautogui.size()
        self.smooth_x, self.smooth_y = pyautogui.position()

        self.reacquire_hand = True
        self.last_timestamp = 0

        # Performance monitoring
        self.total_frames = 0
        self.frame_times = deque()
        self.processing_samples = deque()
        self.detection_samples = deque()

        self.hand_lost_since = None
        self.metrics_window = 5.0

        # Gesture stability
        self.gesture_candidate = "UNKNOWN"
        self.gesture_candidate_count = 0
        self.gesture_stable_frames = 4

        self.last_action_gesture = None
        self.last_gesture_action_time = 0.0
        self.gesture_cooldown = 0.7

        # Invisibility mode
        self.invisibility_enabled = False
        self.segmentation_available = SEGMENTATION_MODEL_PATH.exists()
        self.background_frame = None
        self.background_capture_requested = False
        self.invisibility_lock = threading.Lock()

        # Joined palms gesture
        self.joined_palms_since = None
        self.joined_palms_triggered = False
        self.joined_palms_hold_seconds = 1.0

    # ======================================
    # TRACKING CONTROLS
    # ======================================

    def stop(self):
        self.running = False

    def toggle_tracking(self):

        self.tracking_enabled = not self.tracking_enabled
        self.reacquire_hand = True

        status = "ACTIVE" if self.tracking_enabled else "PAUSED"
        self.status_changed.emit(status)

    # ======================================
    # BACKGROUND CAPTURE
    # ======================================

    def request_background_capture(self):

        with self.invisibility_lock:

            if self.invisibility_enabled:
                self.background_status.emit(
                    "Turn Invisibility OFF before capturing the background."
                )
                return

            self.background_capture_requested = True

        self.background_status.emit(
            "Move out of frame; capturing the empty-room background..."
        )

    # ======================================
    # INVISIBILITY CONTROLS
    # ======================================

    def set_invisibility_enabled(self, enabled):

        with self.invisibility_lock:

            if enabled and not self.segmentation_available:
                self.background_status.emit(
                    f"Segmentation model not found: {SEGMENTATION_MODEL_PATH}"
                )
                return False

            if enabled and self.background_frame is None:
                self.background_status.emit(
                    "Capture an empty-room background first."
                )
                return False

            self.invisibility_enabled = bool(enabled)
            current = self.invisibility_enabled

        self.invisibility_changed.emit(current)

        self.background_status.emit(
            "Invisibility Mode ON" if current else "Invisibility Mode OFF"
        )

        return True

    def toggle_invisibility(self):

        with self.invisibility_lock:

            new_state = not self.invisibility_enabled

            if new_state and not self.segmentation_available:
                self.background_status.emit(
                    "Segmentation model unavailable."
                )
                return False

            if new_state and self.background_frame is None:
                self.background_status.emit(
                    "Capture an empty-room background first."
                )
                return False

            self.invisibility_enabled = new_state

        self.invisibility_changed.emit(new_state)

        self.background_status.emit(
            "Invisibility Mode ON"
            if new_state
            else "Invisibility Mode OFF"
        )

        return True

    # ======================================
    # JOINED PALMS GESTURE
    # ======================================

    def handle_joined_palms(self, joined):

        now = time.perf_counter()

        # Hands separated: re-arm the gesture.
        if not joined:

            if self.joined_palms_triggered:
                self.background_status.emit(
                    "GESTURE READY - Join palms again"
                )

            self.joined_palms_since = None
            self.joined_palms_triggered = False
            return

        # Prevent repeated toggles while hands remain together.
        if self.joined_palms_triggered:
            return

        # Start hold timer.
        if self.joined_palms_since is None:

            self.joined_palms_since = now

            self.background_status.emit(
                "JOINED PALMS - Hold for 1 second"
            )
            return

        elapsed = now - self.joined_palms_since

        if elapsed >= self.joined_palms_hold_seconds:

            self.joined_palms_triggered = True

            success = self.toggle_invisibility()

            if success:
                self.background_status.emit(
                    "GESTURE SUCCESS - Invisibility toggled"
                )
            else:
                self.background_status.emit(
                    "GESTURE FAILED - Check background capture"
                )

    def are_palms_joined(self, hands):
        """Detect two hands held together in a prayer-like position."""

        if len(hands) != 2:
            return False

        centers = []
        scales = []

        for hand in hands:

            palm_points = [hand[i] for i in (0, 5, 9, 13, 17)]

            center_x = sum(p.x for p in palm_points) / len(palm_points)
            center_y = sum(p.y for p in palm_points) / len(palm_points)

            wrist = hand[0]
            middle_mcp = hand[9]

            scale = (
                (wrist.x - middle_mcp.x) ** 2
                + (wrist.y - middle_mcp.y) ** 2
            ) ** 0.5

            centers.append((center_x, center_y))
            scales.append(scale)

        center_distance = (
            (centers[0][0] - centers[1][0]) ** 2
            + (centers[0][1] - centers[1][1]) ** 2
        ) ** 0.5

        average_scale = max(sum(scales) / 2, 0.001)

        return center_distance / average_scale < 0.80

    # ======================================
    # INVISIBILITY PROCESSING
    # ======================================

    def apply_invisibility(self, frame, segmenter):

        with self.invisibility_lock:

            enabled = self.invisibility_enabled

            background = (
                self.background_frame.copy()
                if self.background_frame is not None
                else None
            )

        if not enabled or background is None or segmenter is None:
            return frame.copy()

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        mp_image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=rgb
        )

        result = segmenter.segment(mp_image)

        masks = [
            mask.numpy_view()
            for mask in result.confidence_masks
        ]

        if len(masks) < 2:
            return frame.copy()

        foreground = np.sum(masks[1:], axis=0)
        foreground = np.clip(foreground, 0.0, 1.0)

        foreground = cv2.resize(
            foreground,
            (frame.shape[1], frame.shape[0]),
            interpolation=cv2.INTER_LINEAR
        )

        binary_mask = (foreground > 0.18).astype(np.uint8)

        close_kernel = np.ones((7, 7), np.uint8)

        binary_mask = cv2.morphologyEx(
            binary_mask,
            cv2.MORPH_CLOSE,
            close_kernel
        )

        dilate_kernel = np.ones((7, 7), np.uint8)

        binary_mask = cv2.dilate(
            binary_mask,
            dilate_kernel,
            iterations=2
        )

        alpha = cv2.GaussianBlur(
            binary_mask.astype(np.float32),
            (5, 5),
            0
        )

        alpha = np.clip(alpha, 0.0, 1.0)[:, :, np.newaxis]

        return (
            frame.astype(np.float32) * (1.0 - alpha)
            + background.astype(np.float32) * alpha
        ).astype(np.uint8)

    # ======================================
    # CURSOR SMOOTHING
    # ======================================

    def smooth_cursor(self, target_x, target_y):

        dx = target_x - self.smooth_x
        dy = target_y - self.smooth_y

        distance = (dx ** 2 + dy ** 2) ** 0.5

        if distance < config.dead_zone:
            return

        alpha = config.min_smoothing + min(distance / 120, 1) * (
            config.max_smoothing - config.min_smoothing
        )

        alpha = max(
            0.01,
            min(alpha * config.responsiveness, 0.85)
        )

        self.smooth_x += alpha * dx
        self.smooth_y += alpha * dy

        pyautogui.moveTo(
            int(self.smooth_x),
            int(self.smooth_y),
            _pause=False
        )

    # ======================================
    # HAND DRAWING
    # ======================================

    def draw_hand(self, frame, landmarks):

        h, w, _ = frame.shape

        points = [
            (int(lm.x * w), int(lm.y * h))
            for lm in landmarks
        ]

        for start, end in CONNECTIONS:

            cv2.line(
                frame,
                points[start],
                points[end],
                (0, 255, 0),
                2
            )

        for point in points:

            cv2.circle(
                frame,
                point,
                5,
                (0, 0, 255),
                -1
            )

        cv2.circle(
            frame,
            points[8],
            10,
            (255, 0, 0),
            -1
        )

    # ======================================
    # GESTURE RECOGNITION
    # ======================================

    def detect_gesture(self, landmarks):

        thumb_tip = landmarks[4]
        index_tip = landmarks[8]

        index_extended = landmarks[8].y < landmarks[6].y
        middle_extended = landmarks[12].y < landmarks[10].y
        ring_extended = landmarks[16].y < landmarks[14].y
        pinky_extended = landmarks[20].y < landmarks[18].y

        extended_count = sum([
            index_extended,
            middle_extended,
            ring_extended,
            pinky_extended
        ])

        pinch_distance = (
            (thumb_tip.x - index_tip.x) ** 2
            + (thumb_tip.y - index_tip.y) ** 2
        ) ** 0.5

        wrist = landmarks[0]
        middle_mcp = landmarks[9]

        palm_scale = (
            (wrist.x - middle_mcp.x) ** 2
            + (wrist.y - middle_mcp.y) ** 2
        ) ** 0.5

        pinch_ratio = (
            pinch_distance / palm_scale
            if palm_scale > 0.001
            else 1.0
        )

        if pinch_ratio < 0.30:
            return "PINCH"

        elif extended_count == 4:
            return "OPEN PALM"

        elif (
            index_extended
            and middle_extended
            and not ring_extended
            and not pinky_extended
        ):
            return "TWO FINGERS"

        elif extended_count == 0:
            return "FIST"

        return "UNKNOWN"

    # ======================================
    # GESTURE ACTION HANDLER
    # ======================================

    def handle_gesture(self, gesture):

        if gesture == self.gesture_candidate:
            self.gesture_candidate_count += 1
        else:
            self.gesture_candidate = gesture
            self.gesture_candidate_count = 1

        if self.gesture_candidate_count < self.gesture_stable_frames:
            return

        # These gestures do not trigger actions.
        if gesture in ("FIST", "NO HAND", "UNKNOWN", "OPEN PALM"):
            self.last_action_gesture = None
            return

        current_time = time.perf_counter()

        # Prevent repeated clicks while holding a gesture.
        if gesture == self.last_action_gesture:
            return

        if (
            current_time - self.last_gesture_action_time
            < self.gesture_cooldown
        ):
            return

        self.last_action_gesture = gesture
        self.last_gesture_action_time = current_time

        if gesture == "PINCH" and self.tracking_enabled:
            pyautogui.click(button="left")

        elif gesture == "TWO FINGERS" and self.tracking_enabled:
            pyautogui.click(button="right")

    # ======================================
    # COORDINATE MAPPING
    # ======================================

    def map_coordinate(self, value, minimum, maximum, screen_size):

        value = max(minimum, min(maximum, value))

        normalized = (value - minimum) / (maximum - minimum)

        normalized = 0.5 + (
            normalized - 0.5
        ) * config.sensitivity

        normalized = max(0.0, min(1.0, normalized))

        return normalized * (screen_size - 1)

    # ======================================
    # PERFORMANCE METRICS
    # ======================================

    def update_performance_metrics(
        self,
        frame_end,
        processing_ms,
        hand_detected
    ):

        self.total_frames += 1

        self.frame_times.append(frame_end)

        self.processing_samples.append(
            (frame_end, processing_ms)
        )

        self.detection_samples.append(
            (frame_end, hand_detected)
        )

        cutoff = frame_end - self.metrics_window

        while self.frame_times and self.frame_times[0] < cutoff:
            self.frame_times.popleft()

        while (
            self.processing_samples
            and self.processing_samples[0][0] < cutoff
        ):
            self.processing_samples.popleft()

        while (
            self.detection_samples
            and self.detection_samples[0][0] < cutoff
        ):
            self.detection_samples.popleft()

        avg_fps = 0.0

        if len(self.frame_times) >= 2:

            elapsed = self.frame_times[-1] - self.frame_times[0]

            if elapsed > 0:
                avg_fps = (len(self.frame_times) - 1) / elapsed

        avg_processing_ms = 0.0

        if self.processing_samples:

            avg_processing_ms = (
                sum(sample[1] for sample in self.processing_samples)
                / len(self.processing_samples)
            )

        detection_rate = 0.0

        if self.detection_samples:

            detected_count = sum(
                1
                for _, detected in self.detection_samples
                if detected
            )

            detection_rate = (
                detected_count / len(self.detection_samples)
            ) * 100

        if hand_detected:

            self.hand_lost_since = None
            hand_loss_duration = 0.0

        else:

            if self.hand_lost_since is None:
                self.hand_lost_since = frame_end

            hand_loss_duration = frame_end - self.hand_lost_since

        return {
            "avg_fps": round(avg_fps, 1),
            "avg_processing_ms": round(avg_processing_ms, 2),
            "detection_rate": round(detection_rate, 1),
            "total_frames": self.total_frames,
            "hand_loss_duration": round(hand_loss_duration, 2)
        }

    # ======================================
    # MAIN WORKER
    # ======================================

    def run(self):

        cap = None
        segmenter = None

        try:

            if not MODEL_PATH.exists():
                raise FileNotFoundError(
                    f"Hand tracking model missing: {MODEL_PATH}"
                )

            if not self.running:
                return

            cap = cv2.VideoCapture(config.camera_index)

            if not cap.isOpened():
                raise RuntimeError("Webcam unavailable!")

            cap.set(
                cv2.CAP_PROP_FRAME_WIDTH,
                config.camera_width
            )

            cap.set(
                cv2.CAP_PROP_FRAME_HEIGHT,
                config.camera_height
            )

            if not self.running:
                return

            self.total_frames = 0

            self.frame_times.clear()
            self.processing_samples.clear()
            self.detection_samples.clear()

            self.hand_lost_since = None

            self.gesture_candidate = "UNKNOWN"
            self.gesture_candidate_count = 0
            self.last_action_gesture = None
            self.last_gesture_action_time = 0.0

            self.joined_palms_since = None
            self.joined_palms_triggered = False

            start_time = time.perf_counter()
            previous_frame_time = start_time
            fps = 0.0

            BaseOptions = mp.tasks.BaseOptions
            HandLandmarker = mp.tasks.vision.HandLandmarker
            HandLandmarkerOptions = mp.tasks.vision.HandLandmarkerOptions
            RunningMode = mp.tasks.vision.RunningMode

            options = HandLandmarkerOptions(
                base_options=BaseOptions(
                    model_asset_path=str(MODEL_PATH)
                ),
                running_mode=RunningMode.VIDEO,
                num_hands=2,
                min_hand_detection_confidence=config.detection_confidence,
                min_hand_presence_confidence=config.detection_confidence,
                min_tracking_confidence=config.tracking_confidence
            )

            # Load segmentation model once.
            if SEGMENTATION_MODEL_PATH.exists():

                segmenter_options = (
                    mp.tasks.vision.ImageSegmenterOptions(
                        base_options=BaseOptions(
                            model_asset_path=str(SEGMENTATION_MODEL_PATH)
                        ),
                        output_confidence_masks=True,
                        output_category_mask=False
                    )
                )

                segmenter = (
                    mp.tasks.vision.ImageSegmenter.create_from_options(
                        segmenter_options
                    )
                )

            else:

                self.background_status.emit(
                    f"Segmentation model missing: {SEGMENTATION_MODEL_PATH}"
                )

            with pyvirtualcam.Camera(
                width=config.camera_width,
                height=config.camera_height,
                fps=20,
                fmt=pyvirtualcam.PixelFormat.BGR
            ) as virtual_camera:

                self.background_status.emit(
                    f"Virtual camera connected: {virtual_camera.device}"
                )

                with HandLandmarker.create_from_options(options) as landmarker:

                    while self.running:

                        frame_start = time.perf_counter()

                        success, frame = cap.read()

                        if not self.running:
                            break

                        if not success:
                            raise RuntimeError(
                                "Camera frame unavailable!"
                            )

                        frame = cv2.flip(frame, 1)

                        frame = cv2.resize(
                            frame,
                            (config.camera_width, config.camera_height)
                        )

                        clean_frame = frame.copy()

                        # Background capture request.
                        with self.invisibility_lock:

                            capture_requested = (
                                self.background_capture_requested
                            )

                            if capture_requested:
                                self.background_capture_requested = False

                        if capture_requested:

                            with self.invisibility_lock:
                                self.background_frame = clean_frame.copy()

                            self.background_status.emit(
                                "Background captured. You can now use Invisibility Mode."
                            )

                        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

                        mp_image = mp.Image(
                            image_format=mp.ImageFormat.SRGB,
                            data=rgb
                        )

                        timestamp = max(
                            time.monotonic_ns() // 1_000_000,
                            self.last_timestamp + 1
                        )

                        self.last_timestamp = timestamp

                        results = landmarker.detect_for_video(
                            mp_image,
                            timestamp
                        )

                        h, w, _ = frame.shape

                        x_min = (1 - config.zone_width) / 2
                        x_max = 1 - x_min

                        y_min = (1 - config.zone_height) / 2
                        y_max = 1 - y_min

                        cv2.rectangle(
                            frame,
                            (int(x_min * w), int(y_min * h)),
                            (int(x_max * w), int(y_max * h)),
                            (255, 255, 0),
                            2
                        )

                        hands = results.hand_landmarks or []
                        hand_detected = bool(hands)

                        joined_palms = self.are_palms_joined(hands)

                        if len(hands) == 2:

                            self.handle_joined_palms(joined_palms)

                            self.handle_gesture("NO HAND")

                            for detected_hand in hands:
                                self.draw_hand(frame, detected_hand)

                            gesture_text = (
                                "JOINED PALMS - HOLD"
                                if joined_palms
                                else "TWO HANDS DETECTED"
                            )

                            hand = hands[0]

                        elif len(hands) == 1:

                            self.handle_joined_palms(False)

                            hand = hands[0]

                            self.draw_hand(frame, hand)

                            gesture = self.detect_gesture(hand)

                            self.handle_gesture(gesture)

                            gesture_text = f"Gesture: {gesture}"

                        else:

                            self.handle_joined_palms(False)

                            self.reacquire_hand = True

                            self.handle_gesture("NO HAND")

                            hand = None
                            gesture_text = "Gesture: NO HAND"

                        cv2.putText(
                            frame,
                            gesture_text,
                            (10, 100),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.65,
                            (0, 255, 255),
                            2
                        )

                        # Mouse movement from first detected hand.
                        if hand is not None and self.tracking_enabled:

                            if self.reacquire_hand:

                                self.smooth_x, self.smooth_y = (
                                    pyautogui.position()
                                )

                                self.reacquire_hand = False

                            index_tip = hand[8]

                            target_x = self.map_coordinate(
                                index_tip.x,
                                x_min,
                                x_max,
                                self.screen_w
                            )

                            target_y = self.map_coordinate(
                                index_tip.y,
                                y_min,
                                y_max,
                                self.screen_h
                            )

                            self.smooth_cursor(target_x, target_y)

                        elif hand is None:

                            self.reacquire_hand = True

                        # Process invisibility output.
                        virtual_output = self.apply_invisibility(
                            clean_frame,
                            segmenter
                        )

                        virtual_camera.send(virtual_output)
                        virtual_camera.sleep_until_next_frame()

                        status = (
                            "AIR MOUSE ACTIVE"
                            if self.tracking_enabled
                            else "AIR MOUSE PAUSED"
                        )

                        color = (
                            (0, 255, 0)
                            if self.tracking_enabled
                            else (0, 0, 255)
                        )

                        cv2.putText(
                            frame,
                            status,
                            (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.65,
                            color,
                            2
                        )

                        cv2.putText(
                            frame,
                            f"Hand: {'YES' if hand_detected else 'NO'}",
                            (10, 65),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.55,
                            (255, 255, 255),
                            2
                        )

                        frame_end = time.perf_counter()

                        processing_ms = (
                            frame_end - frame_start
                        ) * 1000

                        frame_interval = frame_end - previous_frame_time

                        if frame_interval > 0:

                            instant_fps = 1.0 / frame_interval

                            fps = (
                                0.85 * fps
                                + 0.15 * instant_fps
                            )

                        previous_frame_time = frame_end

                        uptime = frame_end - start_time

                        metrics = self.update_performance_metrics(
                            frame_end,
                            processing_ms,
                            hand_detected
                        )

                        self.telemetry_updated.emit({

                            "fps": round(fps, 1),
                            "processing_ms": round(processing_ms, 2),
                            "hand_detected": hand_detected,
                            "tracking_enabled": self.tracking_enabled,
                            "camera_connected": True,
                            "uptime": int(uptime),
                            "avg_fps": metrics["avg_fps"],
                            "avg_processing_ms": metrics["avg_processing_ms"],
                            "detection_rate": metrics["detection_rate"],
                            "total_frames": metrics["total_frames"],
                            "hand_loss_duration": metrics["hand_loss_duration"]
                        })

                        # Keep processed output in AirControl preview.
                        preview_frame = virtual_output.copy()
                        self.frame_ready.emit(preview_frame)

                        self.msleep(1)

        except pyautogui.FailSafeException:

            self.status_changed.emit("EMERGENCY STOP")

        except Exception as error:

            self.error_occurred.emit(
                f"{type(error).__name__}: {error}"
            )

        finally:

            self.running = False

            if cap is not None:
                cap.release()

            if segmenter is not None:
                segmenter.close()

            self.status_changed.emit("STOPPED")
