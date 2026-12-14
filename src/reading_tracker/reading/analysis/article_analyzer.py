"""Deterministic article analysis, sentence counting, and reading-time estimation."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from reading_tracker.domain.entities import ReadingDocument, ReadingParagraph, ReadingWord
from reading_tracker.shared.constants import DEFAULT_READING_SPEED_WPM, MIN_READING_SPEED_WPM
from reading_tracker.shared.types import new_id, utc_now

if TYPE_CHECKING:
    from collections.abc import Sequence

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。\uff01\uff1f])\s+")
_WORD_FALLBACK_RE = re.compile(r"[^\s]+", re.UNICODE)


@dataclass(frozen=True, slots=True)
class ExtractedWordInput:
    """Raw word token supplied by a content provider (e.g., Chrome extension)."""

    word_index: int
    paragraph_index: int
    text: str
    start_offset: int
    end_offset: int


@dataclass(frozen=True, slots=True)
class ExtractedParagraphInput:
    """Raw paragraph supplied by a content provider."""

    paragraph_index: int
    text: str
    starting_word_index: int
    ending_word_index: int


def count_sentences(text: str) -> int:
    """Count sentences using punctuation boundaries without external NLP dependencies."""
    cleaned = text.strip()
    if not cleaned:
        return 0
    parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(cleaned) if p.strip()]
    return max(1, len(parts))


def compute_text_complexity(words: Sequence[str], sentence_count: int) -> float:
    """Compute a normalized [0.0, 1.0] lexical/syntactic complexity indicator."""
    if not words:
        return 0.0
    total_chars = sum(len(w) for w in words)
    avg_word_len = total_chars / len(words)
    avg_sentence_len = len(words) / max(1, sentence_count)
    # Heuristic combination mapped smoothly into [0, 1]
    raw = ((avg_word_len - 3.5) / 4.5) * 0.5 + ((avg_sentence_len - 8.0) / 22.0) * 0.5
    return max(0.0, min(1.0, raw))


def estimate_reading_seconds(total_words: int, reading_speed_wpm: float) -> float:
    """Calculate estimated reading duration in seconds from word count and WPM."""
    if total_words <= 0:
        return 0.0
    speed = max(MIN_READING_SPEED_WPM, reading_speed_wpm)
    return (float(total_words) / speed) * 60.0


class ArticleAnalyzer:
    """Builds a ReadingDocument with pre-reading metrics from extracted article content."""

    def __init__(self, *, default_wpm: float = DEFAULT_READING_SPEED_WPM) -> None:
        self._default_wpm = default_wpm

    def analyze(
        self,
        *,
        title: str,
        url: str,
        paragraphs: Sequence[ExtractedParagraphInput],
        words: Sequence[ExtractedWordInput],
        reading_speed_wpm: float | None = None,
        document_id: str | None = None,
    ) -> ReadingDocument:
        """Produce a structured ReadingDocument with deterministic statistics."""
        doc_id = document_id or new_id("doc")
        speed = reading_speed_wpm if reading_speed_wpm is not None else self._default_wpm
        speed = max(MIN_READING_SPEED_WPM, speed)

        domain_paragraphs: list[ReadingParagraph] = []
        full_text_parts: list[str] = []
        total_sentences = 0

        for p in paragraphs:
            total_sentences += count_sentences(p.text)
            full_text_parts.append(p.text)
            domain_paragraphs.append(
                ReadingParagraph(
                    id=f"{doc_id}_p{p.paragraph_index}",
                    document_id=doc_id,
                    paragraph_index=p.paragraph_index,
                    text=p.text,
                    starting_word_index=p.starting_word_index,
                    ending_word_index=p.ending_word_index,
                )
            )

        domain_words: list[ReadingWord] = [
            ReadingWord(
                id=f"{doc_id}_w{w.word_index}",
                document_id=doc_id,
                paragraph_index=w.paragraph_index,
                word_index=w.word_index,
                text=w.text,
                start_offset=w.start_offset,
                end_offset=w.end_offset,
            )
            for w in words
        ]

        # If caller supplied paragraphs without pre-segmented words, segment conservatively
        if not domain_words and domain_paragraphs:
            running_idx = 0
            for dp in domain_paragraphs:
                tokens = list(_WORD_FALLBACK_RE.finditer(dp.text))
                dp.starting_word_index = running_idx
                for m in tokens:
                    domain_words.append(
                        ReadingWord(
                            id=f"{doc_id}_w{running_idx}",
                            document_id=doc_id,
                            paragraph_index=dp.paragraph_index,
                            word_index=running_idx,
                            text=m.group(0),
                            start_offset=m.start(),
                            end_offset=m.end(),
                        )
                    )
                    running_idx += 1
                dp.ending_word_index = max(dp.starting_word_index, running_idx - 1)

        word_count = len(domain_words)
        paragraph_count = len(domain_paragraphs)
        avg_sentence_len = float(word_count) / max(1, total_sentences) if word_count > 0 else 0.0
        complexity = compute_text_complexity([w.text for w in domain_words], total_sentences)
        est_seconds = estimate_reading_seconds(word_count, speed)

        canonical_text = "\n".join(full_text_parts)
        content_hash = hashlib.sha256(canonical_text.encode("utf-8")).hexdigest()

        return ReadingDocument(
            id=doc_id,
            title=title.strip() or "Untitled Article",
            url=url.strip(),
            word_count=word_count,
            paragraph_count=paragraph_count,
            sentence_count=total_sentences,
            estimated_reading_seconds=est_seconds,
            reading_speed_wpm=speed,
            extracted_at=utc_now(),
            content_hash=content_hash,
            average_sentence_length=avg_sentence_len,
            complexity_score=complexity,
            paragraphs=domain_paragraphs,
            words=domain_words,
        )
