"""Unit tests for deterministic article analysis and reading-time estimation."""

from __future__ import annotations

from reading_tracker.reading.analysis import (
    ArticleAnalyzer,
    ExtractedParagraphInput,
    ExtractedWordInput,
    compute_text_complexity,
    count_sentences,
    estimate_reading_seconds,
)


def test_count_sentences_unicode() -> None:
    assert count_sentences("") == 0
    assert count_sentences("Single sentence without punctuation") == 1
    assert count_sentences("First sentence. Second sentence! Third?") == 3


def test_estimate_reading_seconds() -> None:
    assert estimate_reading_seconds(0, 200.0) == 0.0
    assert estimate_reading_seconds(200, 200.0) == 60.0
    assert estimate_reading_seconds(400, 200.0) == 120.0
    # Respects minimum speed floor
    assert estimate_reading_seconds(120, 10.0) == 120.0


def test_article_analyzer_produces_stable_counts_and_hash() -> None:
    analyzer = ArticleAnalyzer(default_wpm=200.0)
    paragraphs = [
        ExtractedParagraphInput(
            paragraph_index=0,
            text="First sentence here. Second sentence follows.",
            starting_word_index=0,
            ending_word_index=5,
        ),
        ExtractedParagraphInput(
            paragraph_index=1,
            text="Café résumé naïve test!",
            starting_word_index=6,
            ending_word_index=9,
        ),
    ]
    words = [
        ExtractedWordInput(0, 0, "First", 0, 5),
        ExtractedWordInput(1, 0, "sentence", 6, 14),
        ExtractedWordInput(2, 0, "here", 15, 19),
        ExtractedWordInput(3, 0, "Second", 21, 27),
        ExtractedWordInput(4, 0, "sentence", 28, 36),
        ExtractedWordInput(5, 0, "follows", 37, 44),
        ExtractedWordInput(6, 1, "Café", 0, 4),
        ExtractedWordInput(7, 1, "résumé", 5, 11),
        ExtractedWordInput(8, 1, "naïve", 12, 17),
        ExtractedWordInput(9, 1, "test", 18, 22),
    ]

    doc = analyzer.analyze(
        title="  Sample Article  ",
        url="https://example.com/article",
        paragraphs=paragraphs,
        words=words,
    )
    assert doc.title == "Sample Article"
    assert doc.word_count == 10
    assert doc.paragraph_count == 2
    assert doc.sentence_count == 3
    assert abs(doc.estimated_reading_seconds - 3.0) < 1e-6
    assert abs(doc.average_sentence_length - (10.0 / 3.0)) < 1e-6
    assert len(doc.content_hash) == 64
    assert 0.0 <= doc.complexity_score <= 1.0


def test_compute_text_complexity_bounds() -> None:
    assert compute_text_complexity([], 0) == 0.0
    simple = compute_text_complexity(["cat", "sat", "on", "mat"], 2)
    complex_txt = compute_text_complexity(
        ["neurophysiological", "characterization", "electrophysiology", "methodologies"], 1
    )
    assert 0.0 <= simple < complex_txt <= 1.0
