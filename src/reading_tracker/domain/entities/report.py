"""Reading session report domain entity."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import datetime

    from reading_tracker.domain.enums import CoverageStatus, TrackingQuality


@dataclass(frozen=True, slots=True)
class ParagraphReportSummary:
    """Paragraph-level breakdown inside a session report."""

    paragraph_index: int
    status: CoverageStatus
    coverage_percentage: float
    revisit_count: int


@dataclass(frozen=True, slots=True)
class ReadingReport:
    """End-of-session reading coverage and tracking reliability report."""

    session_id: str
    document_id: str
    article_title: str
    article_url: str
    total_words: int
    total_lines: int
    total_paragraphs: int
    estimated_reading_seconds: float
    actual_session_duration_seconds: float
    active_reading_duration_seconds: float
    away_duration_seconds: float
    estimated_reading_speed_wpm: float
    estimated_word_coverage_count: int
    estimated_word_coverage_ratio: float
    covered_lines_count: int
    covered_paragraphs_count: int
    potentially_skipped_paragraphs: tuple[int, ...]
    revisited_paragraphs: tuple[int, ...]
    revisit_event_count: int
    tracking_quality: TrackingQuality
    calibration_confidence: float | None
    calibration_quality: TrackingQuality
    generated_at: datetime
    paragraph_summaries: tuple[ParagraphReportSummary, ...] = field(default_factory=tuple)
    disclaimer: str = (
        "Coverage reflects estimated visual attention from calibrated gaze samples "
        "and is not a verified measure of comprehension."
    )
