"""Stateful reading progression, coverage, skip, and revisit analysis engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from reading_tracker.domain.entities import (
    Fixation,
    ParagraphProgressState,
    ReadingDocument,
    ReadingProgress,
    RevisitEvent,
    WordCoverageState,
)
from reading_tracker.domain.enums import CoverageStatus, TrackingQuality, TrackingStatus
from reading_tracker.reading.coverage.line_mapper import SpatialLineMapper
from reading_tracker.reading.progression.fixation_detector import (
    DispersionFixationDetector,
    FixationDetectorConfig,
)
from reading_tracker.shared.constants import MIN_READING_SPEED_WPM

if TYPE_CHECKING:
    from collections.abc import Sequence

    from reading_tracker.domain.value_objects import GazeSample, WordGeometry


@dataclass(slots=True)
class ProgressionConfig:
    """Configurable thresholds for reading coverage and progression detection."""

    word_hit_radius_px: float = 36.0
    line_tolerance_px: float = 24.0
    min_word_confidence: float = 0.35
    min_word_fixation_sec: float = 0.08
    paragraph_covered_threshold: float = 0.60
    paragraph_partial_threshold: float = 0.15
    min_reliable_tracking_ratio: float = 0.50
    revisit_word_gap: int = 8


class ReadingProgressionEngine:
    """Combines article structure, word geometry, and gaze samples into ReadingProgress."""

    def __init__(
        self,
        document: ReadingDocument,
        *,
        progression_config: ProgressionConfig | None = None,
        fixation_config: FixationDetectorConfig | None = None,
    ) -> None:
        self._doc = document
        self._cfg = progression_config or ProgressionConfig()
        self._fixation_detector = DispersionFixationDetector(fixation_config)
        self._line_mapper = SpatialLineMapper(
            line_tolerance_px=self._cfg.line_tolerance_px,
            word_hit_radius_px=self._cfg.word_hit_radius_px,
        )

        self._word_states: dict[int, WordCoverageState] = {
            w.word_index: WordCoverageState(
                word_index=w.word_index,
                paragraph_index=w.paragraph_index,
            )
            for w in document.words
        }
        self._paragraph_states: dict[int, ParagraphProgressState] = {}
        for p in document.paragraphs:
            total_p_words = max(0, p.ending_word_index - p.starting_word_index + 1)
            if p.ending_word_index < p.starting_word_index:
                total_p_words = 0
            self._paragraph_states[p.paragraph_index] = ParagraphProgressState(
                paragraph_index=p.paragraph_index,
                total_words=total_p_words,
            )

        self._covered_words: set[int] = set()
        self._covered_lines: set[tuple[int, int]] = set()
        self._seen_lines: set[tuple[int, int]] = set()
        self._covered_paragraphs: set[int] = set()
        self._revisit_events: list[RevisitEvent] = []
        self._last_word_index: int | None = None
        self._instant_word_index: int | None = None
        self._max_paragraph_reached: int = -1
        self._current_paragraph_index: int | None = None

        # Monotonic timing & tracking reliability accumulators
        self._paused = False
        self._last_sample_ts: float | None = None
        self._total_duration_sec: float = 0.0
        self._active_duration_sec: float = 0.0
        self._away_duration_sec: float = 0.0
        self._paused_duration_sec: float = 0.0

        self._total_samples: int = 0
        self._valid_samples: int = 0
        self._last_status: TrackingStatus = TrackingStatus.UNCALIBRATED
        self._fixations: list[Fixation] = []

    @property
    def total_duration_sec(self) -> float:
        return self._total_duration_sec

    @property
    def active_duration_sec(self) -> float:
        return self._active_duration_sec

    @property
    def away_duration_sec(self) -> float:
        return self._away_duration_sec

    @property
    def paused_duration_sec(self) -> float:
        return self._paused_duration_sec

    @property
    def last_status(self) -> TrackingStatus:
        return self._last_status

    @property
    def fixations(self) -> Sequence[Fixation]:
        return self._fixations

    def set_paused(self, paused: bool, *, timestamp: float | None = None) -> None:
        """Pause or resume progression accumulation cleanly."""
        if paused == self._paused:
            return
        if timestamp is not None and self._last_sample_ts is not None:
            dt = max(0.0, timestamp - self._last_sample_ts)
            self._total_duration_sec += dt
            if self._paused:
                self._paused_duration_sec += dt
            self._last_sample_ts = timestamp

        if paused:
            if (closed := self._fixation_detector.flush()) is not None:
                self._apply_fixation(closed)
            self._instant_word_index = None
            self._last_status = TrackingStatus.PAUSED
        self._paused = paused

    def update_visible_layout(self, geometries: Sequence[WordGeometry]) -> None:
        """Update visible word boxes (e.g., on scroll or viewport resize)."""
        for geo in geometries:
            self._seen_lines.add((geo.paragraph_index, geo.line_index))
        self._line_mapper.update_layout(geometries)

    def process_gaze_sample(self, sample: GazeSample) -> ReadingProgress:
        """Ingest one GazeSample, update durations/fixations/coverage, and return snapshot."""
        if self._last_sample_ts is not None:
            dt = max(0.0, min(1.0, sample.timestamp - self._last_sample_ts))
            self._total_duration_sec += dt
            if self._paused:
                self._paused_duration_sec += dt
            elif sample.status == TrackingStatus.LOOKING_AT_ARTICLE and sample.tracking_valid:
                self._active_duration_sec += dt
            else:
                self._away_duration_sec += dt
        self._last_sample_ts = sample.timestamp

        if self._paused:
            self._instant_word_index = None
            self._last_status = TrackingStatus.PAUSED
            return self.snapshot()

        self._last_status = sample.status
        self._total_samples += 1
        if (
            sample.tracking_valid
            and not sample.blink_detected
            and sample.status == TrackingStatus.LOOKING_AT_ARTICLE
        ):
            self._valid_samples += 1
            hit = self._line_mapper.nearest_word(sample.x, sample.y, confidence=sample.confidence)
            if hit is not None:
                self._instant_word_index = hit.word.word_index
                self._current_paragraph_index = hit.word.paragraph_index
            else:
                self._instant_word_index = None
        else:
            self._instant_word_index = None

        new_fixations = self._fixation_detector.process_sample(sample)
        for fix in new_fixations:
            self._apply_fixation(fix)

        return self.snapshot()

    def finish(self) -> ReadingProgress:
        """Flush open fixation state at the end of a reading session."""
        if (closed := self._fixation_detector.flush()) is not None:
            self._apply_fixation(closed)
        return self.snapshot()

    def tracking_quality(self) -> TrackingQuality:
        """Compute aggregate session tracking reliability."""
        if self._total_samples == 0:
            return TrackingQuality.UNAVAILABLE
        ratio = self._valid_samples / self._total_samples
        if ratio >= 0.75:
            return TrackingQuality.GOOD
        if ratio >= self._cfg.min_reliable_tracking_ratio:
            return TrackingQuality.FAIR
        if ratio > 0.0:
            return TrackingQuality.POOR
        return TrackingQuality.UNAVAILABLE

    def estimated_reading_speed_wpm(self) -> float:
        """Compute observed reading speed WPM from covered words over active reading time."""
        if self._active_duration_sec < 5.0 or not self._covered_words:
            return self._doc.reading_speed_wpm
        wpm = len(self._covered_words) / (self._active_duration_sec / 60.0)
        return max(MIN_READING_SPEED_WPM, min(900.0, wpm))

    def _apply_fixation(self, fixation: Fixation) -> None:
        self._fixations.append(fixation)
        mapping = self._line_mapper.map_fixation(fixation)
        if mapping.matched_line is None or not mapping.word_hits:
            return

        line_key = (
            mapping.matched_line.paragraph_index,
            mapping.matched_line.line_index,
        )
        self._covered_lines.add(line_key)

        best_hit = mapping.word_hits[0]
        target_p_idx = best_hit.word.paragraph_index
        target_w_idx = best_hit.word.word_index

        # Detect regression / revisit when returning to an earlier paragraph or far-earlier word
        is_revisit = False
        if (
            self._max_paragraph_reached > target_p_idx
            and target_p_idx in self._paragraph_states
            and self._paragraph_states[target_p_idx].first_visited_timestamp is not None
        ) or (
            self._last_word_index is not None
            and (self._last_word_index - target_w_idx) >= self._cfg.revisit_word_gap
            and target_w_idx in self._covered_words
        ):
            is_revisit = True
            self._revisit_events.append(
                RevisitEvent(
                    paragraph_index=target_p_idx,
                    from_word_index=self._last_word_index
                    if self._last_word_index is not None
                    else target_w_idx,
                    to_word_index=target_w_idx,
                    timestamp=fixation.start_timestamp,
                    duration_sec=fixation.duration,
                )
            )
            if target_p_idx in self._paragraph_states:
                self._paragraph_states[target_p_idx].revisit_count += 1

        # Update word coverage (avoid double-counting already covered words)
        touched_paragraphs: set[int] = set()
        for hit in mapping.word_hits:
            w_idx = hit.word.word_index
            ws = self._word_states.get(w_idx)
            if ws is None:
                ws = WordCoverageState(
                    word_index=w_idx,
                    paragraph_index=hit.word.paragraph_index,
                )
                self._word_states[w_idx] = ws
            ws.visit_count += 1
            ws.fixation_duration_sec += fixation.duration
            ws.confidence = max(ws.confidence, hit.match_confidence)
            if (
                not ws.covered
                and ws.confidence >= self._cfg.min_word_confidence
                and ws.fixation_duration_sec >= self._cfg.min_word_fixation_sec
            ):
                ws.covered = True
                self._covered_words.add(w_idx)
            touched_paragraphs.add(hit.word.paragraph_index)

        # Update paragraph progress states
        for p_idx in touched_paragraphs:
            ps = self._paragraph_states.get(p_idx)
            if ps is None:
                continue
            if ps.first_visited_timestamp is None:
                ps.first_visited_timestamp = fixation.start_timestamp
            ps.last_visited_timestamp = fixation.end_timestamp
            self._recompute_paragraph(ps)

        self._last_word_index = target_w_idx
        self._current_paragraph_index = target_p_idx
        if not is_revisit and target_p_idx > self._max_paragraph_reached:
            self._max_paragraph_reached = target_p_idx

    def _recompute_paragraph(self, ps: ParagraphProgressState) -> None:
        p_words = [
            ws for ws in self._word_states.values() if ws.paragraph_index == ps.paragraph_index
        ]
        total = max(ps.total_words, len(p_words))
        if total == 0:
            ps.coverage_ratio = 0.0
            ps.status = CoverageStatus.NOT_VISITED
            return

        covered = sum(1 for ws in p_words if ws.covered)
        ps.covered_words = covered
        ps.coverage_ratio = min(1.0, covered / total)

        visited = [ws for ws in p_words if ws.visit_count > 0]
        if visited:
            ps.tracking_confidence = sum(ws.confidence for ws in visited) / len(visited)

        quality = self.tracking_quality()
        if (
            quality == TrackingQuality.POOR
            and ps.coverage_ratio < self._cfg.paragraph_covered_threshold
        ):
            ps.status = CoverageStatus.TRACKING_UNCERTAIN
        elif ps.coverage_ratio >= self._cfg.paragraph_covered_threshold:
            ps.status = CoverageStatus.APPEARS_COVERED
            self._covered_paragraphs.add(ps.paragraph_index)
        elif ps.coverage_ratio >= self._cfg.paragraph_partial_threshold or visited:
            ps.status = CoverageStatus.PARTIALLY_COVERED
        else:
            ps.status = CoverageStatus.NOT_VISITED

    def _compute_skipped_candidates(self) -> list[int]:
        """Identify paragraphs skipped over before reaching later covered paragraphs."""
        if self.tracking_quality() in {TrackingQuality.POOR, TrackingQuality.UNAVAILABLE}:
            return []
        if self._max_paragraph_reached <= 0:
            return []

        skipped: list[int] = []
        for p_idx in sorted(self._paragraph_states):
            if p_idx >= self._max_paragraph_reached:
                break
            ps = self._paragraph_states[p_idx]
            if ps.status in {CoverageStatus.NOT_VISITED} and ps.total_words > 0:
                skipped.append(p_idx)
        return skipped

    def snapshot(self) -> ReadingProgress:
        """Build an immutable-style ReadingProgress view of current reading state."""
        total_words = max(self._doc.word_count, len(self._word_states))
        overall_ratio = min(1.0, len(self._covered_words) / total_words) if total_words > 0 else 0.0
        return ReadingProgress(
            document_id=self._doc.id,
            covered_words=set(self._covered_words),
            covered_lines=set(self._covered_lines),
            covered_paragraphs=set(self._covered_paragraphs),
            skipped_candidates=self._compute_skipped_candidates(),
            revisited_sections=list(self._revisit_events),
            last_estimated_word_index=self._last_word_index,
            current_word_index=(
                self._instant_word_index
                if self._instant_word_index is not None
                else self._last_word_index
            ),
            current_paragraph_index=self._current_paragraph_index,
            total_words=total_words,
            total_lines=max(len(self._seen_lines), len(self._covered_lines)),
            total_paragraphs=max(self._doc.paragraph_count, len(self._paragraph_states)),
            word_coverage_map=dict(self._word_states),
            paragraph_states=dict(self._paragraph_states),
            overall_coverage_ratio=overall_ratio,
            tracking_quality=self.tracking_quality(),
        )
