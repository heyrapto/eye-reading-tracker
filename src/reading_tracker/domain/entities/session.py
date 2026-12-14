"""Reading session domain entity."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from reading_tracker.domain.enums import SessionStatus, TrackingQuality

if TYPE_CHECKING:
    from datetime import datetime


@dataclass(slots=True)
class ReadingSession:
    """Lifecycle and aggregate state of a user reading session."""

    id: str
    document_id: str
    started_at: datetime
    ended_at: datetime | None = None
    active_duration: float = 0.0
    total_duration: float = 0.0
    current_reading_speed: float = 0.0
    estimated_coverage: float = 0.0
    tracking_quality: TrackingQuality = TrackingQuality.UNAVAILABLE
    status: SessionStatus = SessionStatus.CREATED
    calibration_id: str | None = None
    away_duration: float = 0.0
    paused_duration: float = 0.0
