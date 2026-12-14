"""Reading document, paragraph, and word domain entities."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import datetime


@dataclass(slots=True)
class ReadingParagraph:
    """Single extracted paragraph within a ReadingDocument."""

    id: str
    document_id: str
    paragraph_index: int
    text: str
    starting_word_index: int
    ending_word_index: int


@dataclass(slots=True)
class ReadingWord:
    """Single word token within a ReadingDocument with a stable session-long index."""

    id: str
    document_id: str
    paragraph_index: int
    word_index: int
    text: str
    start_offset: int
    end_offset: int


@dataclass(slots=True)
class ReadingDocument:
    """Extracted article metadata and structural tokens."""

    id: str
    title: str
    url: str
    word_count: int
    paragraph_count: int
    sentence_count: int
    estimated_reading_seconds: float
    reading_speed_wpm: float
    extracted_at: datetime
    content_hash: str = ""
    average_sentence_length: float = 0.0
    complexity_score: float = 0.0
    paragraphs: list[ReadingParagraph] = field(default_factory=list)
    words: list[ReadingWord] = field(default_factory=list)
