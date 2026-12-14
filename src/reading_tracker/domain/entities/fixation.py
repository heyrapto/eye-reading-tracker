"""Visual fixation entity."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Fixation:
    """Period during which calibrated gaze remains within a compact spatial dispersion."""

    id: str
    start_timestamp: float
    end_timestamp: float
    duration: float
    center_x: float
    center_y: float
    dispersion: float
    confidence: float
    sample_count: int = 1
