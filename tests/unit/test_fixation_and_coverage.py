"""Unit tests for fixation detection, spatial line mapping, and word/paragraph coverage."""

from __future__ import annotations

from reading_tracker.domain.entities import Fixation
from reading_tracker.domain.enums import CoverageStatus, TrackingStatus
from reading_tracker.domain.value_objects import GazeSample, WordGeometry
from reading_tracker.reading.analysis import (
    ArticleAnalyzer,
    ExtractedParagraphInput,
    ExtractedWordInput,
)
from reading_tracker.reading.coverage import SpatialLineMapper
from reading_tracker.reading.progression import (
    DispersionFixationDetector,
    FixationDetectorConfig,
    ProgressionConfig,
    ReadingProgressionEngine,
)


def _sample(
    ts: float, x: float, y: float, *, valid: bool = True, blink: bool = False
) -> GazeSample:
    return GazeSample(
        timestamp=ts,
        x=x,
        y=y,
        confidence=0.9 if valid else 0.1,
        face_detected=True,
        blink_detected=blink,
        tracking_valid=valid,
        status=TrackingStatus.LOOKING_AT_ARTICLE if valid else TrackingStatus.LOW_CONFIDENCE,
    )


def test_dispersion_fixation_detector_emits_on_saccade_and_ignores_brief_blink() -> None:
    det = DispersionFixationDetector(
        FixationDetectorConfig(
            min_duration_sec=0.12, dispersion_threshold_px=40.0, max_gap_sec=0.20
        )
    )
    emitted: list[Fixation] = []
    # Cluster 1 around (100, 100) for 210ms with a brief blink at 1.07s
    emitted.extend(det.process_sample(_sample(1.00, 100.0, 100.0)))
    emitted.extend(det.process_sample(_sample(1.07, 100.0, 100.0, valid=False, blink=True)))
    emitted.extend(det.process_sample(_sample(1.14, 108.0, 104.0)))
    emitted.extend(det.process_sample(_sample(1.21, 105.0, 102.0)))
    assert len(emitted) == 0

    # Saccade away to (320, 100) finalizes Cluster 1
    emitted.extend(det.process_sample(_sample(1.28, 320.0, 100.0)))
    assert len(emitted) == 1
    assert emitted[0].duration >= 0.20
    assert 98.0 <= emitted[0].center_x <= 110.0

    # Too short to qualify before flush -> returns None
    assert det.flush() is None


def test_spatial_line_mapper_matches_nearest_line_and_word() -> None:
    mapper = SpatialLineMapper(line_tolerance_px=20.0, word_hit_radius_px=30.0)
    geometries = [
        WordGeometry(0, 100.0, 100.0, 60.0, 22.0, "v1", 1.0, paragraph_index=0, line_index=0),
        WordGeometry(1, 170.0, 100.0, 70.0, 22.0, "v1", 1.0, paragraph_index=0, line_index=0),
        WordGeometry(2, 100.0, 145.0, 80.0, 22.0, "v1", 1.0, paragraph_index=0, line_index=1),
    ]
    mapper.update_layout(geometries)

    fix = Fixation(
        id="f1",
        start_timestamp=1.0,
        end_timestamp=1.25,
        duration=0.25,
        center_x=195.0,
        center_y=110.0,
        dispersion=10.0,
        confidence=0.92,
    )
    res = mapper.map_fixation(fix)
    assert res.matched_line is not None
    assert res.matched_line.line_index == 0
    assert len(res.word_hits) >= 1
    assert res.word_hits[0].word.word_index == 1

    near = mapper.nearest_word(195.0, 110.0, confidence=0.9)
    assert near is not None
    assert near.word.word_index == 1
    assert mapper.nearest_word(900.0, 900.0) is None


def test_progression_engine_coverage_and_no_double_counting_on_revisit() -> None:
    analyzer = ArticleAnalyzer()
    paragraphs = [
        ExtractedParagraphInput(0, "One two three", 0, 2),
        ExtractedParagraphInput(1, "Four five six", 3, 5),
    ]
    words = [
        ExtractedWordInput(0, 0, "One", 0, 3),
        ExtractedWordInput(1, 0, "two", 4, 7),
        ExtractedWordInput(2, 0, "three", 8, 13),
        ExtractedWordInput(3, 1, "Four", 0, 4),
        ExtractedWordInput(4, 1, "five", 5, 9),
        ExtractedWordInput(5, 1, "six", 10, 13),
    ]
    doc = analyzer.analyze(
        title="Test", url="https://example.com", paragraphs=paragraphs, words=words
    )
    engine = ReadingProgressionEngine(
        doc,
        progression_config=ProgressionConfig(
            word_hit_radius_px=35.0,
            paragraph_covered_threshold=0.60,
            revisit_word_gap=2,
        ),
        fixation_config=FixationDetectorConfig(min_duration_sec=0.10, dispersion_threshold_px=35.0),
    )

    geometries = [
        WordGeometry(0, 100.0, 100.0, 40.0, 20.0, "v1", 1.0, paragraph_index=0, line_index=0),
        WordGeometry(1, 150.0, 100.0, 40.0, 20.0, "v1", 1.0, paragraph_index=0, line_index=0),
        WordGeometry(2, 200.0, 100.0, 50.0, 20.0, "v1", 1.0, paragraph_index=0, line_index=0),
        WordGeometry(3, 100.0, 160.0, 45.0, 20.0, "v1", 1.0, paragraph_index=1, line_index=0),
        WordGeometry(4, 155.0, 160.0, 45.0, 20.0, "v1", 1.0, paragraph_index=1, line_index=0),
        WordGeometry(5, 210.0, 160.0, 45.0, 20.0, "v1", 1.0, paragraph_index=1, line_index=0),
    ]
    engine.update_visible_layout(geometries)

    ts = 0.0
    # Fixate across paragraph 0 then paragraph 1, then revisit paragraph 0
    for cx, cy in [
        (115.0, 110.0),
        (170.0, 110.0),
        (220.0, 110.0),
        (120.0, 170.0),
        (175.0, 170.0),
        (115.0, 110.0),  # Revisit paragraph 0 word 0
    ]:
        for _ in range(3):
            ts += 0.08
            engine.process_gaze_sample(_sample(ts, cx, cy))

    progress = engine.finish()
    assert len(progress.covered_words) == 5
    assert progress.paragraph_states[0].status == CoverageStatus.APPEARS_COVERED
    assert len(progress.revisited_sections) >= 1
    assert progress.paragraph_states[0].revisit_count >= 1
