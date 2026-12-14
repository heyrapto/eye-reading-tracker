"""Gaze estimation and generic gaze-provider protocols."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence

    from reading_tracker.domain.value_objects import (
        CalibrationProfile,
        EyeFeatures,
        GazeSample,
        ViewportDimensions,
    )


class GazeEstimator(Protocol):
    """Protocol for mapping EyeFeatures into calibrated viewport GazeSamples."""

    @property
    def model_version(self) -> str:
        """Model identifier string stored in calibration profiles."""
        ...

    @property
    def is_calibrated(self) -> bool:
        """Whether a valid calibration profile is currently loaded."""
        ...

    def set_calibration(
        self,
        profile: CalibrationProfile | None,
        viewport: ViewportDimensions | None = None,
    ) -> None:
        """Attach or clear the active calibration profile."""
        ...

    def estimate(
        self,
        features: EyeFeatures,
        *,
        viewport: ViewportDimensions | None = None,
    ) -> GazeSample:
        """Predict viewport gaze coordinates from normalized eye features."""
        ...


class GazeProvider(Protocol):
    """High-level gaze stream provider (webcam estimator or hardware tracker)."""

    def start(self) -> None:
        """Begin producing gaze samples."""
        ...

    def stop(self) -> None:
        """Stop producing gaze samples and release resources."""
        ...

    def latest_sample(self) -> GazeSample | None:
        """Return the most recent gaze sample, if available."""
        ...

    def drain_samples(self) -> Sequence[GazeSample]:
        """Drain buffered gaze samples since the previous call."""
        ...
