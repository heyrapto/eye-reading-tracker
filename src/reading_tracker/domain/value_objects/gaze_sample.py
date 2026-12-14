"""Gaze sample value object in calibrated viewport CSS coordinates."""

from __future__ import annotations

from dataclasses import dataclass

from reading_tracker.domain.enums import TrackingStatus


@dataclass(frozen=True, slots=True)
class GazeSample:
    """Single gaze estimate in browser viewport CSS coordinates."""

    timestamp: float
    x: float
    y: float
    confidence: float
    face_detected: bool
    blink_detected: bool
    tracking_valid: bool
    raw_x: float | None = None
    raw_y: float | None = None
    status: TrackingStatus = TrackingStatus.LOOKING_AT_ARTICLE
