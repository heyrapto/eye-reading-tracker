"""Eye-tracking state and quality enumerations."""

from __future__ import annotations

from enum import StrEnum


class TrackingStatus(StrEnum):
    """Instantaneous gaze and tracking state during a reading session."""

    LOOKING_AT_ARTICLE = "looking_at_article"
    LOOKING_OUTSIDE_ARTICLE = "looking_outside_article"
    EYES_NOT_DETECTED = "eyes_not_detected"
    CAMERA_UNAVAILABLE = "camera_unavailable"
    LOW_CONFIDENCE = "low_confidence"
    PAUSED = "paused"
    UNCALIBRATED = "uncalibrated"


class TrackingQuality(StrEnum):
    """Aggregate reliability classification for a session or calibration."""

    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"
    UNAVAILABLE = "unavailable"
