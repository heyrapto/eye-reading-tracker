"""Domain enumerations."""

from reading_tracker.domain.enums.camera_state import CameraState
from reading_tracker.domain.enums.coverage_status import CoverageStatus
from reading_tracker.domain.enums.session_status import SessionStatus
from reading_tracker.domain.enums.tracking_status import TrackingQuality, TrackingStatus

__all__ = [
    "CameraState",
    "CoverageStatus",
    "SessionStatus",
    "TrackingQuality",
    "TrackingStatus",
]
