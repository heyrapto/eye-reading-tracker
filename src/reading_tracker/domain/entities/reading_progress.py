"""Reading progression and coverage tracking domain entities."""

from __future__ import annotations

from dataclasses import dataclass, field

from reading_tracker.domain.enums import CoverageStatus, TrackingQuality


@dataclass(slots=True)
class WordCoverageState:
    """Estimated visual attention state for a single word."""

    word_index: int
    paragraph_index: int
    confidence: float = 0.0
    fixation_duration_sec: float = 0.0
    visit_count: int = 0
    covered: bool = False


@dataclass(slots=True)
class ParagraphProgressState:
    """Estimated coverage and revisit state for an article paragraph."""

    paragraph_index: int
    total_words: int
    covered_words: int = 0
    coverage_ratio: float = 0.0
    status: CoverageStatus = CoverageStatus.NOT_VISITED
    first_visited_timestamp: float | None = None
    last_visited_timestamp: float | None = None
    revisit_count: int = 0
    tracking_confidence: float = 0.0


@dataclass(slots=True)
class RevisitEvent:
    """Recorded return to previously covered content."""

    paragraph_index: int
    from_word_index: int
    to_word_index: int
    timestamp: float
    duration_sec: float = 0.0


@dataclass(slots=True)
class ReadingProgress:
    """Aggregated reading progression across words, lines, and paragraphs."""

    document_id: str
    covered_words: set[int] = field(default_factory=set)
    covered_lines: set[tuple[int, int]] = field(default_factory=set)
    covered_paragraphs: set[int] = field(default_factory=set)
    skipped_candidates: list[int] = field(default_factory=list)
    revisited_sections: list[RevisitEvent] = field(default_factory=list)
    last_estimated_word_index: int | None = None
    current_word_index: int | None = None
    current_paragraph_index: int | None = None
    total_words: int = 0
    total_lines: int = 0
    total_paragraphs: int = 0
    word_coverage_map: dict[int, WordCoverageState] = field(default_factory=dict)
    paragraph_states: dict[int, ParagraphProgressState] = field(default_factory=dict)
    overall_coverage_ratio: float = 0.0
    tracking_quality: TrackingQuality = TrackingQuality.UNAVAILABLE
