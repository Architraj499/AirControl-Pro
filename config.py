
from dataclasses import dataclass


@dataclass
class AirControlConfig:

    # Tracking boundaries
    zone_width: float = 0.80
    zone_height: float = 0.80

    # Cursor sensitivity
    sensitivity: float = 1.0

    # Cursor responsiveness
    responsiveness: float = 1.0

    # Adaptive smoothing
    min_smoothing: float = 0.12
    max_smoothing: float = 0.48

    # Ignore tiny movements
    dead_zone: float = 2.5

    # Hand detection confidence
    detection_confidence: float = 0.6
    tracking_confidence: float = 0.6

    # Webcam
    camera_index: int = 0
    camera_width: int = 640
    camera_height: int = 480


# Default application configuration
config = AirControlConfig()
