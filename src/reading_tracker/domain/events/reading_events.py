"""Domain events emitted across application services and presentation listeners."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from reading_tracker.shared.types import utc_now

if TYPE_CHECKING:
    from datetime import datetime

    from reading_tracker.domain.enums import CameraState, SessionStatus, TrackingStatus


@dataclass(frozen=True, slots=True)
class DomainEvent:
    """Base domain event with UTC occurrence timestamp."""

    occurred_at: datetime = field(default_factory=utc_now, kw_only=True)


@dataclass(frozen=True, slots=True)
class DocumentDetectedEvent(DomainEvent):
    """Emitted when an article is extracted and analyzed."""

    document_id: str
    title: str
    url: str
    word_count: int


@dataclass(frozen=True, slots=True)
class SessionStateChangedEvent(DomainEvent):
    """Emitted when a reading session transitions states."""

    session_id: str
    status: SessionStatus


@dataclass(frozen=True, slots=True)
class CameraStateChangedEvent(DomainEvent):
    """Emitted when the webcam source changes lifecycle state."""

    state: CameraState
    message: str | None = None


@dataclass(frozen=True, slots=True)
class TrackingStateChangedEvent(DomainEvent):
    """Emitted when gaze tracking state changes (e.g., looking away, eyes lost)."""

    status: TrackingStatus


@dataclass(frozen=True, slots=True)
class CalibrationCompletedEvent(DomainEvent):
    """Emitted when a calibration profile is fitted and validated."""

    calibration_id: str
    confidence: float
    mean_error_px: float
