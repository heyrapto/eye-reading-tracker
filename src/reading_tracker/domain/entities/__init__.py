"""Domain entities."""

from reading_tracker.domain.entities.document import (
    ReadingDocument,
    ReadingParagraph,
    ReadingWord,
)
from reading_tracker.domain.entities.fixation import Fixation
from reading_tracker.domain.entities.reading_progress import (
    ParagraphProgressState,
    ReadingProgress,
    RevisitEvent,
    WordCoverageState,
)
from reading_tracker.domain.entities.report import ParagraphReportSummary, ReadingReport
from reading_tracker.domain.entities.session import ReadingSession

__all__ = [
    "Fixation",
    "ParagraphProgressState",
    "ParagraphReportSummary",
    "ReadingDocument",
    "ReadingParagraph",
    "ReadingProgress",
    "ReadingReport",
    "ReadingSession",
    "ReadingWord",
    "RevisitEvent",
    "WordCoverageState",
]
