"""Calibration domain value objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from reading_tracker.domain.value_objects.viewport import ViewportDimensions  # noqa: TC001

if TYPE_CHECKING:
    from datetime import datetime

    from reading_tracker.domain.enums import TrackingQuality


@dataclass(frozen=True, slots=True)
class CalibrationTarget:
    """Single viewport calibration point in normalized [0, 1] and CSS pixel coordinates."""

    point_index: int
    norm_x: float
    norm_y: float
    target_x: float
    target_y: float
    is_validation: bool = False


@dataclass(frozen=True, slots=True)
class CalibrationSample:
    """Representative eye features paired with a known viewport target coordinate."""

    target_x: float
    target_y: float
    feature_vector: tuple[float, ...]
    confidence: float
    sample_count: int = 1
    is_validation: bool = False


@dataclass(frozen=True, slots=True)
class CalibrationMetrics:
    """Holdout / cross-validated calibration accuracy metrics."""

    mean_error_px: float
    median_error_px: float
    p90_error_px: float
    max_error_px: float
    valid_prediction_ratio: float
    confidence: float
    quality: TrackingQuality
    validation_sample_count: int


@dataclass(frozen=True, slots=True)
class CameraConfigSnapshot:
    """Camera configuration recorded when a calibration profile was built."""

    camera_index: int
    frame_width: int
    frame_height: int
    fps: int


@dataclass(frozen=True, slots=True)
class CalibrationProfile:
    """Versioned, persisted calibration mapping from eye features to viewport coordinates."""

    id: str
    model_version: str
    feature_extraction_version: str
    viewport: ViewportDimensions
    calibrated_at: datetime
    weights_x: tuple[float, ...]
    weights_y: tuple[float, ...]
    feature_mean: tuple[float, ...]
    feature_std: tuple[float, ...]
    degree: int
    ridge_alpha: float
    metrics: CalibrationMetrics
    camera_config: CameraConfigSnapshot = field(
        default_factory=lambda: CameraConfigSnapshot(
            camera_index=0, frame_width=1280, frame_height=720, fps=15
        )
    )

    def is_compatible_with(
        self,
        *,
        model_version: str,
        feature_extraction_version: str,
        viewport: ViewportDimensions,
        min_confidence: float = 0.50,
    ) -> tuple[bool, str | None]:
        """Check whether this profile is still valid for the active environment."""
        if self.model_version != model_version:
            return False, "Calibration model version mismatch."
        if self.feature_extraction_version != feature_extraction_version:
            return False, "Eye feature extraction version mismatch."
        if self.viewport.substantially_differs_from(viewport):
            return False, "Browser viewport dimensions or zoom changed substantially."
        if self.metrics.confidence < min_confidence:
            return False, "Calibration validation confidence is below threshold."
        return True, None
