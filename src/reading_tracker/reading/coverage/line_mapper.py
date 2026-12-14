"""Spatial line index and word-geometry matching for fixations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from reading_tracker.domain.entities import Fixation
    from reading_tracker.domain.value_objects import WordGeometry


@dataclass(frozen=True, slots=True)
class IndexedLine:
    """Line bucket grouping visible WordGeometry boxes for fast spatial lookup."""

    paragraph_index: int
    line_index: int
    min_x: float
    max_x: float
    min_y: float
    max_y: float
    mid_y: float
    words: tuple[WordGeometry, ...]


@dataclass(frozen=True, slots=True)
class WordHit:
    """Matched word candidate for a fixation with spatial match confidence."""

    word: WordGeometry
    distance_px: float
    match_confidence: float


@dataclass(frozen=True, slots=True)
class LineMappingResult:
    """Result of mapping a Fixation onto visible article lines and words."""

    matched_line: IndexedLine | None
    word_hits: tuple[WordHit, ...]


class SpatialLineMapper:
    """Indexes visible WordGeometry by line and maps fixations without O(N) full-article scans."""

    def __init__(
        self,
        *,
        line_tolerance_px: float = 24.0,
        word_hit_radius_px: float = 36.0,
    ) -> None:
        self._line_tolerance_px = line_tolerance_px
        self._word_hit_radius_px = word_hit_radius_px
        self._lines: list[IndexedLine] = []
        self._total_visible_words: int = 0

    @property
    def lines(self) -> Sequence[IndexedLine]:
        return self._lines

    @property
    def total_visible_words(self) -> int:
        return self._total_visible_words

    def update_layout(self, geometries: Sequence[WordGeometry]) -> None:
        """Rebuild the visible line index from the latest viewport WordGeometry snapshot."""
        self._total_visible_words = len(geometries)
        if not geometries:
            self._lines = []
            return

        buckets: dict[tuple[int, int], list[WordGeometry]] = {}
        for geo in geometries:
            key = (geo.paragraph_index, geo.line_index)
            buckets.setdefault(key, []).append(geo)

        indexed: list[IndexedLine] = []
        for (p_idx, l_idx), words in buckets.items():
            words_sorted = tuple(sorted(words, key=lambda w: w.x))
            min_x = min(w.x for w in words_sorted)
            max_x = max(w.right for w in words_sorted)
            min_y = min(w.y for w in words_sorted)
            max_y = max(w.bottom for w in words_sorted)
            mid_y = 0.5 * (min_y + max_y)
            indexed.append(
                IndexedLine(
                    paragraph_index=p_idx,
                    line_index=l_idx,
                    min_x=min_x,
                    max_x=max_x,
                    min_y=min_y,
                    max_y=max_y,
                    mid_y=mid_y,
                    words=words_sorted,
                )
            )
        indexed.sort(key=lambda ln: (ln.min_y, ln.paragraph_index, ln.line_index))
        self._lines = indexed

    def map_fixation(self, fixation: Fixation) -> LineMappingResult:
        """Identify candidate visible lines and intersecting/nearby words for a fixation."""
        if not self._lines:
            return LineMappingResult(matched_line=None, word_hits=())

        fx = fixation.center_x
        fy = fixation.center_y

        # Filter lines vertically within tolerance band
        candidate_lines: list[tuple[float, IndexedLine]] = []
        for line in self._lines:
            in_y = (
                (line.min_y - self._line_tolerance_px)
                <= fy
                <= (line.max_y + self._line_tolerance_px)
            )
            in_x = (
                (line.min_x - self._word_hit_radius_px)
                <= fx
                <= (line.max_x + self._word_hit_radius_px)
            )
            if in_y and in_x:
                v_dist = abs(fy - line.mid_y)
                candidate_lines.append((v_dist, line))

        if not candidate_lines:
            return LineMappingResult(matched_line=None, word_hits=())

        candidate_lines.sort(key=lambda pair: pair[0])
        best_line = candidate_lines[0][1]

        hits: list[WordHit] = []
        for word in best_line.words:
            dist = word.distance_to(fx, fy)
            if dist <= self._word_hit_radius_px:
                spatial_score = 1.0 - (dist / max(1.0, self._word_hit_radius_px)) * 0.65
                match_conf = max(0.0, min(1.0, fixation.confidence * spatial_score))
                hits.append(
                    WordHit(
                        word=word,
                        distance_px=dist,
                        match_confidence=match_conf,
                    )
                )

        hits.sort(key=lambda h: h.distance_px)
        return LineMappingResult(matched_line=best_line, word_hits=tuple(hits))

    def nearest_word(
        self,
        px: float,
        py: float,
        *,
        confidence: float = 1.0,
    ) -> WordHit | None:
        """Fast lookup of the nearest visible word for a live gaze coordinate."""
        if not self._lines:
            return None

        candidate_lines: list[tuple[float, IndexedLine]] = []
        for line in self._lines:
            in_y = (
                (line.min_y - self._line_tolerance_px)
                <= py
                <= (line.max_y + self._line_tolerance_px)
            )
            in_x = (
                (line.min_x - self._word_hit_radius_px)
                <= px
                <= (line.max_x + self._word_hit_radius_px)
            )
            if in_y and in_x:
                candidate_lines.append((abs(py - line.mid_y), line))

        if not candidate_lines:
            return None

        candidate_lines.sort(key=lambda pair: pair[0])
        best_line = candidate_lines[0][1]

        best_word: WordGeometry | None = None
        best_dist = self._word_hit_radius_px + 1.0
        for word in best_line.words:
            dist = word.distance_to(px, py)
            if dist <= self._word_hit_radius_px and dist < best_dist:
                best_dist = dist
                best_word = word

        if best_word is None:
            return None

        spatial_score = 1.0 - (best_dist / max(1.0, self._word_hit_radius_px)) * 0.65
        return WordHit(
            word=best_word,
            distance_px=best_dist,
            match_confidence=max(0.0, min(1.0, confidence * spatial_score)),
        )
