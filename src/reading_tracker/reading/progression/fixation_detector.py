"""Dispersion-based fixation detector resilient to webcam gaze noise and blinks."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING

from reading_tracker.domain.entities import Fixation
from reading_tracker.domain.enums import TrackingStatus
from reading_tracker.shared.types import new_id

if TYPE_CHECKING:
    from reading_tracker.domain.value_objects import GazeSample


@dataclass(slots=True)
class FixationDetectorConfig:
    """Configurable dispersion-based fixation detection parameters."""

    min_duration_sec: float = 0.10
    dispersion_threshold_px: float = 45.0
    max_gap_sec: float = 0.20
    min_sample_confidence: float = 0.35
    min_samples: int = 2


class DispersionFixationDetector:
    """I-DT dispersion fixation detector adapted for 10-15 FPS webcam gaze."""

    def __init__(self, config: FixationDetectorConfig | None = None) -> None:
        self._cfg = config or FixationDetectorConfig()
        self._window: deque[GazeSample] = deque()
        self._last_valid_ts: float | None = None

    def reset(self) -> None:
        """Clear any open fixation window."""
        self._window.clear()
        self._last_valid_ts = None

    def process_sample(self, sample: GazeSample) -> list[Fixation]:
        """Consume a GazeSample and return any newly finalized Fixations."""
        emitted: list[Fixation] = []

        # Ignore unusable samples, blinks, or off-article gazes while preserving short gaps
        is_usable = (
            sample.tracking_valid
            and not sample.blink_detected
            and sample.face_detected
            and sample.confidence >= self._cfg.min_sample_confidence
            and sample.status == TrackingStatus.LOOKING_AT_ARTICLE
        )

        if not is_usable:
            if (
                self._last_valid_ts is not None
                and sample.timestamp - self._last_valid_ts > self._cfg.max_gap_sec
            ):
                if (closed := self._finalize_window()) is not None:
                    emitted.append(closed)
                self._last_valid_ts = None
            return emitted

        # If a timestamp jump exceeds max_gap_sec, finalize previous window first
        if (
            self._window and sample.timestamp - self._window[-1].timestamp > self._cfg.max_gap_sec
        ) and (closed := self._finalize_window()) is not None:
            emitted.append(closed)

        self._last_valid_ts = sample.timestamp
        self._window.append(sample)

        # Check dispersion of current window
        if self._window_dispersion(self._window) > self._cfg.dispersion_threshold_px:
            # If the window BEFORE adding the newest sample already qualified as a fixation,
            # finalize it and start a new window with the newest sample.
            newest = self._window.pop()
            if (closed := self._finalize_window()) is not None:
                emitted.append(closed)
                self._window.append(newest)
            else:
                # Slide window by dropping oldest points until dispersion fits
                self._window.append(newest)
                while (
                    len(self._window) > 1
                    and self._window_dispersion(self._window) > self._cfg.dispersion_threshold_px
                ):
                    self._window.popleft()

        return emitted

    def flush(self) -> Fixation | None:
        """Finalize and return any qualifying fixation currently in the window."""
        self._last_valid_ts = None
        return self._finalize_window()

    def _finalize_window(self) -> Fixation | None:
        if len(self._window) < self._cfg.min_samples:
            self._window.clear()
            return None

        start_ts = self._window[0].timestamp
        end_ts = self._window[-1].timestamp
        duration = end_ts - start_ts
        if duration < self._cfg.min_duration_sec:
            self._window.clear()
            return None

        xs = [s.x for s in self._window]
        ys = [s.y for s in self._window]
        confs = [s.confidence for s in self._window]
        dispersion = self._window_dispersion(self._window)
        center_x = sum(xs) / len(xs)
        center_y = sum(ys) / len(ys)
        avg_conf = sum(confs) / len(confs)
        count = len(self._window)
        self._window.clear()

        return Fixation(
            id=new_id("fix"),
            start_timestamp=start_ts,
            end_timestamp=end_ts,
            duration=duration,
            center_x=center_x,
            center_y=center_y,
            dispersion=dispersion,
            confidence=avg_conf,
            sample_count=count,
        )

    @staticmethod
    def _window_dispersion(samples: deque[GazeSample]) -> float:
        if len(samples) < 2:
            return 0.0
        xs = [s.x for s in samples]
        ys = [s.y for s in samples]
        return (max(xs) - min(xs)) + (max(ys) - min(ys))
