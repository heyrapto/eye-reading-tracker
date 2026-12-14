"""Synthetic reading simulation tests covering all 8 Section 17 scenarios."""

from __future__ import annotations

from typing import TYPE_CHECKING

from reading_tracker.domain.enums import CoverageStatus, TrackingQuality, TrackingStatus
from reading_tracker.domain.value_objects import GazeSample, WordGeometry
from reading_tracker.reading.analysis import (
    ArticleAnalyzer,
    ExtractedParagraphInput,
    ExtractedWordInput,
)
from reading_tracker.reading.progression import (
    FixationDetectorConfig,
    ProgressionConfig,
    ReadingProgressionEngine,
)

if TYPE_CHECKING:
    from reading_tracker.domain.entities import ReadingDocument


def _build_synthetic_article(
    num_paragraphs: int = 4, words_per_para: int = 6
) -> tuple[ReadingDocument, list[WordGeometry]]:
    paragraphs: list[ExtractedParagraphInput] = []
    words: list[ExtractedWordInput] = []
    geometries: list[WordGeometry] = []
    w_idx = 0
    for p_idx in range(num_paragraphs):
        p_start = w_idx
        p_tokens: list[str] = []
        offset = 0
        y = 100.0 + p_idx * 90.0
        for j in range(words_per_para):
            token = f"w{p_idx}_{j}"
            p_tokens.append(token)
            words.append(ExtractedWordInput(w_idx, p_idx, token, offset, offset + len(token)))
            geometries.append(
                WordGeometry(
                    word_index=w_idx,
                    x=80.0 + j * 90.0,
                    y=y,
                    width=70.0,
                    height=24.0,
                    viewport_id="sim-vp",
                    timestamp=0.0,
                    paragraph_index=p_idx,
                    line_index=0,
                )
            )
            offset += len(token) + 1
            w_idx += 1
        paragraphs.append(
            ExtractedParagraphInput(
                paragraph_index=p_idx,
                text=" ".join(p_tokens),
                starting_word_index=p_start,
                ending_word_index=w_idx - 1,
            )
        )

    doc = ArticleAnalyzer().analyze(
        title="Synthetic Corpus",
        url="https://example.com/sim",
        paragraphs=paragraphs,
        words=words,
    )
    return doc, geometries


def _fixate_word(
    engine: ReadingProgressionEngine,
    geo: WordGeometry,
    start_ts: float,
    *,
    confidence: float = 0.92,
    samples: int = 3,
    dt: float = 0.08,
) -> float:
    ts = start_ts
    cx = geo.center_x
    cy = geo.center_y
    for _ in range(samples):
        ts += dt
        engine.process_gaze_sample(
            GazeSample(
                timestamp=ts,
                x=cx,
                y=cy,
                confidence=confidence,
                face_detected=True,
                blink_detected=False,
                tracking_valid=confidence >= 0.35,
                status=TrackingStatus.LOOKING_AT_ARTICLE
                if confidence >= 0.35
                else TrackingStatus.LOW_CONFIDENCE,
            )
        )
    return ts


def _make_engine(doc: ReadingDocument) -> ReadingProgressionEngine:
    return ReadingProgressionEngine(
        doc,
        progression_config=ProgressionConfig(
            word_hit_radius_px=35.0,
            line_tolerance_px=24.0,
            paragraph_covered_threshold=0.60,
            revisit_word_gap=4,
        ),
        fixation_config=FixationDetectorConfig(min_duration_sec=0.10, dispersion_threshold_px=35.0),
    )


def test_scenario_1_reading_every_line_in_order() -> None:
    doc, geos = _build_synthetic_article(num_paragraphs=3, words_per_para=5)
    engine = _make_engine(doc)
    engine.update_visible_layout(geos)

    ts = 0.0
    for geo in geos:
        ts = _fixate_word(engine, geo, ts)
    progress = engine.finish()

    assert len(progress.covered_words) == len(geos)
    assert len(progress.covered_paragraphs) == 3
    assert progress.skipped_candidates == []
    assert progress.tracking_quality == TrackingQuality.GOOD


def test_scenario_2_skipping_a_paragraph() -> None:
    doc, geos = _build_synthetic_article(num_paragraphs=4, words_per_para=5)
    engine = _make_engine(doc)
    engine.update_visible_layout(geos)

    ts = 0.0
    for geo in geos:
        if geo.paragraph_index in {1, 2}:
            continue
        ts = _fixate_word(engine, geo, ts)
    progress = engine.finish()

    assert 0 in progress.covered_paragraphs
    assert 3 in progress.covered_paragraphs
    assert 1 in progress.skipped_candidates
    assert 2 in progress.skipped_candidates


def test_scenario_3_returning_to_previous_paragraph() -> None:
    doc, geos = _build_synthetic_article(num_paragraphs=3, words_per_para=5)
    engine = _make_engine(doc)
    engine.update_visible_layout(geos)

    ts = 0.0
    for geo in geos[:10]:  # Read paragraphs 0 and 1
        ts = _fixate_word(engine, geo, ts)
    # Trigger saccade out of last word so its open fixation closes before measuring baseline
    ts += 0.08
    engine.process_gaze_sample(
        GazeSample(
            timestamp=ts,
            x=geos[0].center_x,
            y=geos[0].center_y,
            confidence=0.92,
            face_detected=True,
            blink_detected=False,
            tracking_valid=True,
            status=TrackingStatus.LOOKING_AT_ARTICLE,
        )
    )
    covered_before = len(engine.snapshot().covered_words)

    # Return to paragraph 0 words (already covered)
    for geo in geos[:3]:
        ts = _fixate_word(engine, geo, ts)
    progress = engine.finish()

    assert covered_before == 10
    assert len(progress.covered_words) == covered_before  # No double counting
    assert len(progress.revisited_sections) >= 1
    assert progress.paragraph_states[0].revisit_count >= 1


def test_scenario_4_looking_away_from_screen() -> None:
    doc, geos = _build_synthetic_article(num_paragraphs=2, words_per_para=4)
    engine = _make_engine(doc)
    engine.update_visible_layout(geos)

    ts = _fixate_word(engine, geos[0], 0.0)
    # Look outside article for 1.5 seconds
    for _ in range(15):
        ts += 0.1
        engine.process_gaze_sample(
            GazeSample(
                timestamp=ts,
                x=1500.0,
                y=900.0,
                confidence=0.85,
                face_detected=True,
                blink_detected=False,
                tracking_valid=True,
                status=TrackingStatus.LOOKING_OUTSIDE_ARTICLE,
            )
        )
    progress = engine.finish()
    assert engine.away_duration_sec >= 1.3
    assert len(progress.covered_words) == 1


def test_scenario_5_losing_face_detection() -> None:
    doc, geos = _build_synthetic_article(num_paragraphs=2, words_per_para=4)
    engine = _make_engine(doc)
    engine.update_visible_layout(geos)

    ts = 0.0
    for _ in range(12):
        ts += 0.1
        engine.process_gaze_sample(
            GazeSample(
                timestamp=ts,
                x=geos[0].center_x,
                y=geos[0].center_y,
                confidence=0.0,
                face_detected=False,
                blink_detected=False,
                tracking_valid=False,
                status=TrackingStatus.EYES_NOT_DETECTED,
            )
        )
    progress = engine.finish()
    assert len(progress.covered_words) == 0
    assert progress.tracking_quality == TrackingQuality.UNAVAILABLE


def test_scenario_6_calibration_or_low_confidence_errors() -> None:
    doc, geos = _build_synthetic_article(num_paragraphs=3, words_per_para=4)
    engine = _make_engine(doc)
    engine.update_visible_layout(geos)

    # All samples have poor tracking confidence (< 0.35)
    ts = 0.0
    for geo in geos:
        ts = _fixate_word(engine, geo, ts, confidence=0.15)
    progress = engine.finish()

    # Unreliable tracking must NOT count as covered and must not label skips
    assert len(progress.covered_words) == 0
    assert progress.skipped_candidates == []


def test_scenario_7_scrolling_while_reading() -> None:
    doc, geos = _build_synthetic_article(num_paragraphs=3, words_per_para=4)
    engine = _make_engine(doc)

    # Initially only paragraph 0 & 1 visible
    engine.update_visible_layout(geos[:8])
    ts = 0.0
    for geo in geos[:4]:
        ts = _fixate_word(engine, geo, ts)

    # User scrolls down so paragraph 2 moves up into viewport y=120
    scrolled_p2 = [
        WordGeometry(
            word_index=g.word_index,
            x=g.x,
            y=120.0,
            width=g.width,
            height=g.height,
            viewport_id=g.viewport_id,
            timestamp=ts,
            paragraph_index=g.paragraph_index,
            line_index=g.line_index,
        )
        for g in geos[8:]
    ]
    engine.update_visible_layout(scrolled_p2)
    for geo in scrolled_p2:
        ts = _fixate_word(engine, geo, ts)

    progress = engine.finish()
    assert 0 in progress.covered_paragraphs
    assert 2 in progress.covered_paragraphs
    assert progress.paragraph_states[1].status == CoverageStatus.NOT_VISITED


def test_scenario_8_pausing_and_resuming() -> None:
    doc, geos = _build_synthetic_article(num_paragraphs=2, words_per_para=4)
    engine = _make_engine(doc)
    engine.update_visible_layout(geos)

    ts = _fixate_word(engine, geos[0], 0.0)
    engine.set_paused(True, timestamp=ts)
    # Gaze during pause must not cover words
    for _ in range(5):
        ts += 0.1
        engine.process_gaze_sample(
            GazeSample(
                timestamp=ts,
                x=geos[2].center_x,
                y=geos[2].center_y,
                confidence=0.95,
                face_detected=True,
                blink_detected=False,
                tracking_valid=True,
                status=TrackingStatus.LOOKING_AT_ARTICLE,
            )
        )
    assert engine.last_status == TrackingStatus.PAUSED
    assert engine.paused_duration_sec >= 0.4

    engine.set_paused(False, timestamp=ts)
    ts = _fixate_word(engine, geos[3], ts)
    progress = engine.finish()
    assert 0 in progress.covered_words
    assert 2 not in progress.covered_words
    assert 3 in progress.covered_words
