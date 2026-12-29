import cv2
import mediapipe as mp
import pyautogui
import time
import threading
import sys

import numpy as np
import pyvirtualcam

# Optional Windows system controls. Install pycaw and screen-brightness-control
# to enable the fist/open-palm vertical gesture controls.
try:
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    from comtypes import CLSCTX_ALL
    from ctypes import cast, POINTER
    VOLUME_CONTROL_AVAILABLE = True
except ImportError:
    VOLUME_CONTROL_AVAILABLE = False

try:
    import screen_brightness_control as sbc
    BRIGHTNESS_CONTROL_AVAILABLE = True
except ImportError:
    BRIGHTNESS_CONTROL_AVAILABLE = False

# Pillow is used to render actual emoji graphics.
try:
    from PIL import Image, ImageDraw, ImageFont
    PILLOW_AVAILABLE = True
except ImportError:
    PILLOW_AVAILABLE = False

from pathlib import Path
from collections import deque

from PySide6.QtCore import QThread, Signal

from config import config


def resource_path(relative_path):
    """Get the correct path in development and packaged builds."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_path = Path(sys._MEIPASS)
    else:
        base_path = Path(__file__).resolve().parent

    return base_path / relative_path


MODEL_PATH = resource_path("models/hand_landmarker.task")

SEGMENTATION_MODEL_PATH = resource_path(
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
    reaction_triggered = Signal(str)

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

        # Live GUI information
        self.current_gesture = "NO HAND"
        self.last_action = "—"

        # Invisibility mode
        self.invisibility_enabled = False
        self.segmentation_available = SEGMENTATION_MODEL_PATH.exists()
        self.background_frame = None
        self.background_capture_requested = False
        self.invisibility_lock = threading.Lock()

        # Single-hand thumbs-up
        self.thumbs_up_since = None
        self.thumbs_up_triggered = False
        self.thumbs_up_hold_seconds = 0.7
        self.thumbs_up_cooldown = 1.5
        self.thumbs_up_last_trigger = 0.0

        # Multi-hand reactions
        self.reaction_hold_seconds = 0.65
        self.reaction_cooldown = 1.5

        self.reaction_candidate = None
        self.reaction_since = None
        self.reaction_triggered_once = False
        self.last_reaction_time = 0.0

        # Small grace period prevents accidental retriggering
        # when MediaPipe briefly loses a hand.
        self.reaction_lost_since = None
        self.reaction_grace_seconds = 0.20

        self.active_reaction = None
        self.reaction_started_at = 0.0
        self.reaction_display_until = 0.0
        self.reaction_animation_duration = 2.4

        # Emoji font cache
        self.emoji_font_cache = {}

        # Vertical gesture controls (✊ volume / 🖐️ brightness).
        self.vertical_control_gesture = None
        self.vertical_control_started_at = 0.0
        self.vertical_control_anchor_y = None
        self.vertical_control_hold_seconds = 0.35
        self.vertical_control_deadband = 0.035
        self.vertical_control_step = 4
        self.last_system_control_time = 0.0
        self.system_control_interval = 0.045
        self.system_control_value = None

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
    # THUMBS UP DETECTION
    # ======================================

    def _detect_thumb_direction(self, landmarks):

        wrist = landmarks[0]
        thumb_mcp = landmarks[2]
        thumb_ip = landmarks[3]
        thumb_tip = landmarks[4]
        middle_mcp = landmarks[9]

        # Normalise thumb extension against palm size
        palm_scale = self.distance_between(wrist, middle_mcp)

        if palm_scale < 0.001:
            return None

        thumb_length = self.distance_between(thumb_mcp, thumb_tip)
        thumb_extension = self.distance_between(thumb_mcp, thumb_tip) / palm_scale

        # Check that the thumb is actually extended
        if thumb_extension < 0.55:
            return None

        # Check thumb direction
        vertical_change = thumb_tip.y - thumb_mcp.y

        if vertical_change < -0.12 * palm_scale:
            return "UP"

        elif vertical_change > 0.12 * palm_scale:
            return "DOWN"

        return None

    def detect_thumbs_up(self, landmarks):

        direction = self._detect_thumb_direction(landmarks)

        if direction != "UP":
            return False

        finger_pairs = [
            (landmarks[8], landmarks[6]),
            (landmarks[12], landmarks[10]),
            (landmarks[16], landmarks[14]),
            (landmarks[20], landmarks[18])
        ]

        folded_count = sum(
            self.distance_between(tip, landmarks[0])
            < self.distance_between(pip, landmarks[0])
            for tip, pip in finger_pairs
        )

        return folded_count == 4

    def detect_thumbs_down(self, landmarks):

        direction = self._detect_thumb_direction(landmarks)

        if direction != "DOWN":
            return False

        finger_pairs = [
            (landmarks[8], landmarks[6]),
            (landmarks[12], landmarks[10]),
            (landmarks[16], landmarks[14]),
            (landmarks[20], landmarks[18])
        ]

        folded_count = sum(
            self.distance_between(tip, landmarks[0])
            < self.distance_between(pip, landmarks[0])
            for tip, pip in finger_pairs
        )

        return folded_count == 4

    def handle_thumbs_up(self, detected):

        now = time.perf_counter()

        if not detected:

            self.thumbs_up_since = None
            self.thumbs_up_triggered = False
            return False

        if self.thumbs_up_since is None:
            self.thumbs_up_since = now

        self.handle_gesture("UNKNOWN")

        if self.thumbs_up_triggered:
            return True

        if now - self.thumbs_up_since < self.thumbs_up_hold_seconds:
            return True

        if now - self.thumbs_up_last_trigger < self.thumbs_up_cooldown:
            return True

        self.thumbs_up_triggered = True
        self.thumbs_up_last_trigger = now

        success = self.toggle_invisibility()

        if success:

            self.last_action = (
                "INVISIBILITY ON"
                if self.invisibility_enabled
                else "INVISIBILITY OFF"
            )

            self.background_status.emit(
                "THUMBS UP DETECTED - Invisibility toggled"
            )

        else:

            self.last_action = "BACKGROUND REQUIRED"

            self.background_status.emit(
                "THUMBS UP DETECTED - Capture background first"
            )

        return True

    # ======================================
    # MULTI-HAND REACTION DETECTION
    # ======================================

    def distance_between(self, point_a, point_b):

        return (
            (point_a.x - point_b.x) ** 2
            + (point_a.y - point_b.y) ** 2
        ) ** 0.5

    def detect_multi_hand_reaction(self, hands):

        if len(hands) != 2:
            return None

        hand_a, hand_b = hands

        gesture_a = (
            "THUMBS UP"
            if self.detect_thumbs_up(hand_a)
            else self.detect_gesture(hand_a)
        )

        gesture_b = (
            "THUMBS UP"
            if self.detect_thumbs_up(hand_b)
            else self.detect_gesture(hand_b)
        )

        # Double thumbs-up
        if gesture_a == "THUMBS UP" and gesture_b == "THUMBS UP":
            return "LIKE"

        # Double peace
        if gesture_a == "TWO FINGERS" and gesture_b == "TWO FINGERS":
            return "CELEBRATE"

        # Double open palm
        if gesture_a == "OPEN PALM" and gesture_b == "OPEN PALM":
            return "WAVE"

        # Hand-heart approximation
        thumb_distance = self.distance_between(
            hand_a[4], hand_b[4]
        )

        index_distance = self.distance_between(
            hand_a[8], hand_b[8]
        )

        heart_pose = (
            thumb_distance < 0.18
            and index_distance < 0.18
            and self.distance_between(hand_a[4], hand_a[8]) > 0.025
            and self.distance_between(hand_b[4], hand_b[8]) > 0.025
        )

        if heart_pose:
            return "LOVE"

        return None

    def handle_multi_hand_reaction(self, reaction):

        now = time.perf_counter()

        if reaction is None:

            if self.reaction_candidate is not None:

                if self.reaction_lost_since is None:
                    self.reaction_lost_since = now

                if (
                    now - self.reaction_lost_since
                    < self.reaction_grace_seconds
                ):
                    return True

            self.reaction_candidate = None
            self.reaction_since = None
            self.reaction_triggered_once = False
            self.reaction_lost_since = None

            return False

        self.reaction_lost_since = None

        if reaction != self.reaction_candidate:

            self.reaction_candidate = reaction
            self.reaction_since = now
            self.reaction_triggered_once = False

            return True

        if self.reaction_triggered_once:
            return True

        if self.reaction_since is None:
            self.reaction_since = now
            return True

        if now - self.reaction_since < self.reaction_hold_seconds:
            return True

        if now - self.last_reaction_time < self.reaction_cooldown:
            return True

        self.reaction_triggered_once = True
        self.last_reaction_time = now

        self.active_reaction = reaction
        self.reaction_started_at = now
        self.reaction_display_until = (
            now + self.reaction_animation_duration
        )

        self.last_action = f"{reaction} REACTION"

        self.reaction_triggered.emit(reaction)

        return True

    # ======================================
    # EMOJI RENDERING
    # ======================================

    def get_emoji_font(self, size):

        if not PILLOW_AVAILABLE:
            return None

        size = max(16, int(size))

        if size in self.emoji_font_cache:
            return self.emoji_font_cache[size]

        font_paths = [
            Path("C:/Windows/Fonts/seguiemj.ttf"),
            Path("C:/Windows/Fonts/seguisym.ttf"),
        ]

        font = None

        for font_path in font_paths:

            if font_path.exists():

                try:
                    font = ImageFont.truetype(
                        str(font_path),
                        size
                    )
                    break

                except Exception:
                    pass

        if font is None:
            font = ImageFont.load_default()

        self.emoji_font_cache[size] = font

        return font

    def get_reaction_emojis(self, reaction):

        emoji_sets = {
            "LIKE": ["❤️", "💖", "💗", "💕", "💘", "💞", "💓", "🩷"],
            "LOVE": ["💖", "💞", "🩷", "💗", "💕", "❤️", "💘", "💝"],
            "CELEBRATE": ["🎉", "✨", "🎊", "🥳", "⭐", "💫", "🌟", "🎈"],
            "WAVE": ["👋", "✨", "💫", "🌟", "🫧", "⭐", "👋", "✨"],
            "CANCEL": ["🚫", "❌", "⛔", "✖️", "🙅", "🚫", "❌", "⛔"],
            "ROCK": ["🤘", "🤘", "🎸", "🤘", "⚡", "🤘", "✨", "🤘"]
        }

        return emoji_sets.get(reaction, ["✨", "⭐", "💫"])

    def draw_reaction_overlay(self, frame):

        if self.active_reaction is None:
            return frame

        now = time.perf_counter()

        if now > self.reaction_display_until:

            self.active_reaction = None
            return frame

        # Fallback if Pillow is unavailable.
        if not PILLOW_AVAILABLE:
            return frame

        h, w = frame.shape[:2]

        elapsed = now - self.reaction_started_at

        emojis = (
            self.get_reaction_emojis(self.active_reaction) * 4
        )[:32]

        overlay = Image.new(
            "RGBA",
            (w, h),
            (0, 0, 0, 0)
        )

        # Each particle has its own position, speed and timing.
        for index, emoji in enumerate(emojis):

            phase = (index % 5) * 0.055
            particle_time = elapsed - phase

            if particle_time < 0:
                continue

            particle_lifetime = 1.95

            if particle_time > particle_lifetime:
                continue

            horizontal_position = (
                0.08 + ((index * 37) % 84) / 100
            )

            start_height = (
                0.88 - ((index % 4) * 0.065)
            )

            speed = 0.24 + ((index % 5) * 0.035)

            x = int(horizontal_position * w)

            y = int(
                (
                    start_height
                    - particle_time * speed
                ) * h
            )

            # Gentle side-to-side movement.
            x += int(
                np.sin(particle_time * 3.2 + index) * 15
            )

            if y < -50 or y > h + 50:
                continue

            # Fade in and fade out.
            fade_in = min(1.0, particle_time / 0.15)

            fade_out = min(
                1.0,
                (particle_lifetime - particle_time) / 0.45
            )

            opacity = max(
                0.0,
                min(fade_in, fade_out)
            )

            if opacity <= 0:
                continue

            font_size = int(
                h * (0.065 + (index % 3) * 0.012)
            )

            font = self.get_emoji_font(font_size)

            glyph_size = font_size * 2

            glyph = Image.new(
                "RGBA",
                (glyph_size, glyph_size),
                (0, 0, 0, 0)
            )

            glyph_draw = ImageDraw.Draw(glyph)

            try:

                glyph_draw.text(
                    (font_size // 2, font_size // 3),
                    emoji,
                    font=font,
                    embedded_color=True
                )

            except TypeError:

                glyph_draw.text(
                    (font_size // 2, font_size // 3),
                    emoji,
                    font=font,
                    fill=(255, 255, 255, 255)
                )

            alpha = glyph.getchannel("A")

            alpha = alpha.point(
                lambda value: int(value * opacity)
            )

            glyph.putalpha(alpha)

            overlay.alpha_composite(
                glyph,
                (
                    x - glyph_size // 2,
                    y - glyph_size // 2
                )
            )

        base = Image.fromarray(
            cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        ).convert("RGBA")

        combined = Image.alpha_composite(
            base,
            overlay
        )

        result = cv2.cvtColor(
            np.array(combined.convert("RGB")),
            cv2.COLOR_RGB2BGR
        )

        return result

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

        alpha = np.clip(
            alpha, 0.0, 1.0
        )[:, :, np.newaxis]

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
        wrist = landmarks[0]
        middle_mcp = landmarks[9]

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

        # Check curled fingers using wrist distances
        finger_pairs = [
            (landmarks[8], landmarks[6]),
            (landmarks[12], landmarks[10]),
            (landmarks[16], landmarks[14]),
            (landmarks[20], landmarks[18])
        ]

        folded_count = 0

        for fingertip, pip in finger_pairs:
            tip_distance = self.distance_between(fingertip, wrist)
            pip_distance = self.distance_between(pip, wrist)

            if tip_distance < pip_distance:
                folded_count += 1

        # Palm scale
        palm_scale = self.distance_between(wrist, middle_mcp)

        pinch_distance = self.distance_between(thumb_tip, index_tip)

        pinch_ratio = (
            pinch_distance / palm_scale
            if palm_scale > 0.001
            else 1.0
        )

        # FIST
        if folded_count >= 4:
            return "FIST"

        # PINCH
        elif pinch_ratio < 0.30:
            return "PINCH"

        # ROCK SIGN
        elif (
            index_extended
            and pinky_extended
            and not middle_extended
            and not ring_extended
        ):
            return "ROCK SIGN"

        # OPEN PALM
        elif extended_count == 4:
            return "OPEN PALM"

        # TWO FINGERS
        elif (
            index_extended
            and middle_extended
            and not ring_extended
            and not pinky_extended
        ):
            return "TWO FINGERS"

        return "UNKNOWN"
    # ======================================
    # VOLUME / BRIGHTNESS GESTURE CONTROL
    # ======================================

    def reset_vertical_control(self):
        self.vertical_control_gesture = None
        self.vertical_control_started_at = 0.0
        self.vertical_control_anchor_y = None
        self.system_control_value = None

    def get_system_control_value(self, gesture):
        try:
            if gesture == "FIST" and VOLUME_CONTROL_AVAILABLE:
                devices = AudioUtilities.GetSpeakers()
                endpoint = devices.EndpointVolume
                return int(round(
                    endpoint.GetMasterVolumeLevelScalar() * 100
                ))

            if gesture == "OPEN PALM" and BRIGHTNESS_CONTROL_AVAILABLE:
                values = sbc.get_brightness()
                if isinstance(values, list):
                    values = values[0]
                return int(values)

        except Exception as error:
            self.background_status.emit(
                f"System control unavailable: {type(error).__name__}: {error}"
            )

        return None

    def set_system_control_value(self, gesture, value):
        value = max(0, min(100, int(value)))

        try:
            if gesture == "FIST" and VOLUME_CONTROL_AVAILABLE:
                devices = AudioUtilities.GetSpeakers()
                endpoint = devices.EndpointVolume
                endpoint.SetMasterVolumeLevelScalar(value / 100.0, None)
                return True

            if gesture == "OPEN PALM" and BRIGHTNESS_CONTROL_AVAILABLE:
                sbc.set_brightness(value)
                return True

        except Exception as error:
            self.background_status.emit(
                f"System control unavailable: {type(error).__name__}: {error}"
            )

        return False

    
    def handle_vertical_control(self, gesture, landmarks):
        """Adjust volume/brightness from relative vertical hand movement."""
        now = time.perf_counter()
        wrist_y = float(landmarks[0].y)

        if gesture != self.vertical_control_gesture:
            self.vertical_control_gesture = gesture
            self.vertical_control_started_at = now
            self.vertical_control_anchor_y = wrist_y
            self.system_control_value = self.get_system_control_value(gesture)
            if self.system_control_value is None:
                dependency = (
                    "pycaw" if gesture == "FIST" else "screen-brightness-control"
                )
                self.last_action = f"{gesture} CONTROL UNAVAILABLE"
                self.background_status.emit(
                    f"Install {dependency} to enable {gesture.lower()} control."
                )
            else:
                self.last_action = (
                    f"VOLUME READY: {self.system_control_value}%"
                    if gesture == "FIST"
                    else f"BRIGHTNESS READY: {self.system_control_value}%"
                )
            return True

        if now - self.vertical_control_started_at < self.vertical_control_hold_seconds:
            return True

        if self.system_control_value is None:
            return True

        if self.vertical_control_anchor_y is None:
            self.vertical_control_anchor_y = wrist_y
            return True

        movement = self.vertical_control_anchor_y - wrist_y
        if abs(movement) < self.vertical_control_deadband:
            return True

        if now - self.last_system_control_time < self.system_control_interval:
            return True

        # Moving the hand up raises the level; moving it down lowers it.
        steps = max(1, min(5, int(abs(movement) / self.vertical_control_deadband)))
        change = steps * self.vertical_control_step * (1 if movement > 0 else -1)
        new_value = max(0, min(100, self.system_control_value + change))

        if new_value != self.system_control_value and self.set_system_control_value(gesture, new_value):
            self.system_control_value = new_value
            self.last_action = (
                f"VOLUME: {new_value}%"
                if gesture == "FIST"
                else f"BRIGHTNESS: {new_value}%"
            )
            self.last_system_control_time = now
            self.vertical_control_anchor_y = wrist_y

        return True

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

        if gesture in (
            "FIST", "NO HAND", "UNKNOWN", "OPEN PALM", "ROCK SIGN"
        ):
            self.last_action_gesture = None
            return

        current_time = time.perf_counter()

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
            self.last_action = "LEFT CLICK"

        elif gesture == "TWO FINGERS" and self.tracking_enabled:

            pyautogui.click(button="right")
            self.last_action = "RIGHT CLICK"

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

            self.current_gesture = "NO HAND"
            self.last_action = "—"

            self.thumbs_up_since = None
            self.thumbs_up_triggered = False
            self.thumbs_up_last_trigger = 0.0

            self.reaction_candidate = None
            self.reaction_since = None
            self.reaction_triggered_once = False
            self.reaction_lost_since = None
            self.last_reaction_time = 0.0

            self.active_reaction = None
            self.reaction_started_at = 0.0
            self.reaction_display_until = 0.0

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

                        hand = None

                        if len(hands) == 2:

                            self.reset_vertical_control()
                            self.thumbs_up_since = None
                            self.thumbs_up_triggered = False

                            self.handle_gesture("NO HAND")

                            for detected_hand in hands:
                                self.draw_hand(frame, detected_hand)

                            reaction = self.detect_multi_hand_reaction(
                                hands
                            )

                            reaction_active = (
                                self.handle_multi_hand_reaction(reaction)
                            )

                            if reaction_active and reaction is not None:
                                gesture_text = f"{reaction} - HOLD"
                            else:
                                gesture_text = "TWO HANDS DETECTED"

                            if reaction is not None:
                                self.current_gesture = (
                                    f"{reaction} REACTION"
                                )
                            else:
                                self.current_gesture = "TWO HANDS"

                            # Two-hand reactions do not move the cursor.
                            hand = None

                        elif len(hands) == 1:

                            hand = hands[0]

                            self.draw_hand(frame, hand)

                            thumbs_down = self.detect_thumbs_down(hand)

                            if thumbs_down:

                                self.reset_vertical_control()
                                self.thumbs_up_since = None
                                self.thumbs_up_triggered = False

                                reaction_active = self.handle_multi_hand_reaction(
                                    "CANCEL"
                                )

                                if (
                                    reaction_active
                                    and self.reaction_triggered_once
                                ):
                                    gesture_text = "CANCEL REACTION"
                                    self.current_gesture = "CANCEL REACTION"
                                else:
                                    gesture_text = "THUMBS DOWN - HOLD"
                                    self.current_gesture = "THUMBS DOWN"

                                # Thumbs-down is a command gesture, not cursor input.
                                hand = None

                            else:

                                thumbs_up = self.detect_thumbs_up(hand)

                                if thumbs_up:

                                    self.reset_vertical_control()
                                    self.handle_multi_hand_reaction(None)
                                    self.handle_thumbs_up(True)

                                    gesture_text = "THUMBS UP - HOLD"
                                    self.current_gesture = "THUMBS UP"

                                else:

                                    self.handle_thumbs_up(False)

                                    gesture = self.detect_gesture(hand)

                                    if gesture == "ROCK SIGN":
                                        self.reset_vertical_control()
                                        reaction_active = self.handle_multi_hand_reaction(
                                            "ROCK"
                                        )

                                        if (
                                            reaction_active
                                            and self.reaction_triggered_once
                                        ):
                                            gesture_text = "🤘 ROCK SIGN REACTION"
                                        else:
                                            gesture_text = "🤘 ROCK SIGN - HOLD"

                                        self.current_gesture = "ROCK SIGN"
                                        # Rock sign is a reaction command, not cursor input.
                                        hand = None

                                    else:
                                        self.handle_multi_hand_reaction(None)
                                        self.handle_gesture(gesture)

                                        if gesture in ("FIST", "OPEN PALM"):
                                            self.handle_vertical_control(gesture, hand)
                                            gesture_text = (
                                                "✊ MOVE UP/DOWN: VOLUME"
                                                if gesture == "FIST"
                                                else "🖐️ MOVE UP/DOWN: BRIGHTNESS"
                                            )
                                            self.current_gesture = gesture
                                            # These modes use hand position, not cursor movement.
                                            hand = None
                                        else:
                                            self.reset_vertical_control()
                                            gesture_text = f"Gesture: {gesture}"
                                            self.current_gesture = gesture

                        else:

                            self.reset_vertical_control()
                            self.thumbs_up_since = None
                            self.thumbs_up_triggered = False

                            self.reaction_candidate = None
                            self.reaction_since = None
                            self.reaction_triggered_once = False
                            self.reaction_lost_since = None

                            self.reacquire_hand = True

                            self.handle_gesture("NO HAND")

                            hand = None
                            gesture_text = "Gesture: NO HAND"
                            self.current_gesture = "NO HAND"

                        cv2.putText(
                            frame,
                            gesture_text,
                            (10, 100),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.65,
                            (0, 255, 255),
                            2
                        )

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

                        virtual_output = self.apply_invisibility(
                            clean_frame,
                            segmenter
                        )

                        # Emoji effects are applied after invisibility,
                        # so they remain visible in the virtual camera.
                        virtual_output = self.draw_reaction_overlay(
                            virtual_output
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
                            "hand_loss_duration": metrics["hand_loss_duration"],

                            "current_gesture": self.current_gesture,
                            "last_action": self.last_action
                        })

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