"""Nine-point calibration sequence, holdout validation, and profile fitting."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from reading_tracker.domain.enums import TrackingQuality
from reading_tracker.domain.value_objects import (
    CalibrationMetrics,
    CalibrationProfile,
    CalibrationSample,
    CalibrationTarget,
    CameraConfigSnapshot,
    EyeFeatures,
    ViewportDimensions,
)
from reading_tracker.shared.constants import (
    CALIBRATION_MODEL_VERSION,
    FEATURE_EXTRACTION_VERSION,
)
from reading_tracker.shared.exceptions import CalibrationError
from reading_tracker.shared.types import new_id, utc_now
from reading_tracker.vision.gaze.polynomial_gaze_estimator import (
    build_polynomial_design_matrix,
    fit_ridge_regression,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from numpy.typing import NDArray

DEFAULT_NINE_POINT_NORM: tuple[tuple[float, float], ...] = (
    (0.10, 0.12),
    (0.50, 0.12),
    (0.90, 0.12),
    (0.10, 0.50),
    (0.50, 0.50),
    (0.90, 0.50),
    (0.10, 0.88),
    (0.50, 0.88),
    (0.90, 0.88),
)

DEFAULT_VALIDATION_NORM: tuple[tuple[float, float], ...] = (
    (0.28, 0.30),
    (0.72, 0.30),
    (0.28, 0.70),
    (0.72, 0.70),
)


def generate_calibration_targets(
    viewport: ViewportDimensions,
    *,
    include_validation_points: bool = True,
) -> list[CalibrationTarget]:
    """Create 9 calibration targets plus optional holdout validation targets."""
    if viewport.width <= 0 or viewport.height <= 0:
        raise CalibrationError("Viewport width and height must be positive.")

    targets: list[CalibrationTarget] = []
    for idx, (nx, ny) in enumerate(DEFAULT_NINE_POINT_NORM):
        targets.append(
            CalibrationTarget(
                point_index=idx,
                norm_x=nx,
                norm_y=ny,
                target_x=nx * viewport.width,
                target_y=ny * viewport.height,
                is_validation=False,
            )
        )
    if include_validation_points:
        offset = len(targets)
        for j, (nx, ny) in enumerate(DEFAULT_VALIDATION_NORM):
            targets.append(
                CalibrationTarget(
                    point_index=offset + j,
                    norm_x=nx,
                    norm_y=ny,
                    target_x=nx * viewport.width,
                    target_y=ny * viewport.height,
                    is_validation=True,
                )
            )
    return targets


@dataclass(slots=True)
class PointSampleAccumulator:
    """Collects and robustly aggregates eye features for a single calibration target."""

    target: CalibrationTarget
    settle_sec: float = 0.30
    min_valid_samples: int = 5
    start_timestamp: float | None = None
    valid_features: list[EyeFeatures] = field(default_factory=list)
    rejected_count: int = 0

    def add_features(self, features: EyeFeatures) -> bool:
        """Record a frame's EyeFeatures if past settle period and usable."""
        if self.start_timestamp is None:
            self.start_timestamp = features.timestamp
        if features.timestamp - self.start_timestamp < self.settle_sec:
            return False
        if not features.is_usable():
            self.rejected_count += 1
            return False
        self.valid_features.append(features)
        return True

    def representative_sample(self) -> CalibrationSample:
        """Compute robust median feature vector after trimming extreme outliers."""
        if len(self.valid_features) < self.min_valid_samples:
            raise CalibrationError(
                f"Point {self.target.point_index} has only {len(self.valid_features)} valid samples "
                f"(need at least {self.min_valid_samples})."
            )
        mat = np.asarray([f.feature_vector() for f in self.valid_features], dtype=np.float64)
        median_vec = np.median(mat, axis=0)
        # Reject frames with iris distance > 2.5 MAD from point median to suppress saccades
        iris_diffs = np.linalg.norm(mat[:, :4] - median_vec[:4], axis=1)
        mad = float(np.median(iris_diffs))
        if mad > 1e-6:
            keep = iris_diffs <= max(3.0 * mad, 0.05)
            if int(np.sum(keep)) >= self.min_valid_samples:
                mat = mat[keep]
        rep = np.median(mat, axis=0)
        mean_conf = float(
            np.mean([f.face_confidence * f.eye_visibility for f in self.valid_features])
        )
        return CalibrationSample(
            target_x=self.target.target_x,
            target_y=self.target.target_y,
            feature_vector=tuple(float(v) for v in rep),
            confidence=mean_conf,
            sample_count=int(mat.shape[0]),
            is_validation=self.target.is_validation,
        )

    def split_train_and_holdout(self) -> tuple[CalibrationSample, CalibrationSample]:
        """Split a single target's samples temporally into train and holdout subsets."""
        if len(self.valid_features) < self.min_valid_samples * 2:
            raise CalibrationError(
                f"Need at least {self.min_valid_samples * 2} valid samples on point "
                f"{self.target.point_index} to split train/holdout."
            )
        mid = max(self.min_valid_samples, int(len(self.valid_features) * 0.7))
        train_feats = self.valid_features[:mid]
        val_feats = self.valid_features[mid:]
        train_mat = np.median(
            np.asarray([f.feature_vector() for f in train_feats], dtype=np.float64), axis=0
        )
        val_mat = np.median(
            np.asarray([f.feature_vector() for f in val_feats], dtype=np.float64), axis=0
        )
        train_conf = float(np.mean([f.face_confidence * f.eye_visibility for f in train_feats]))
        val_conf = float(np.mean([f.face_confidence * f.eye_visibility for f in val_feats]))
        return (
            CalibrationSample(
                target_x=self.target.target_x,
                target_y=self.target.target_y,
                feature_vector=tuple(float(v) for v in train_mat),
                confidence=train_conf,
                sample_count=len(train_feats),
                is_validation=False,
            ),
            CalibrationSample(
                target_x=self.target.target_x,
                target_y=self.target.target_y,
                feature_vector=tuple(float(v) for v in val_mat),
                confidence=val_conf,
                sample_count=len(val_feats),
                is_validation=True,
            ),
        )


class NinePointCalibrator:
    """Fits and holdout-validates a polynomial ridge regression CalibrationProfile."""

    def __init__(
        self,
        *,
        model_version: str = CALIBRATION_MODEL_VERSION,
        feature_extraction_version: str = FEATURE_EXTRACTION_VERSION,
        degree: int = 2,
        ridge_alpha: float = 1.0,
        good_error_px: float = 65.0,
        fair_error_px: float = 120.0,
    ) -> None:
        self._model_version = model_version
        self._feature_extraction_version = feature_extraction_version
        self._degree = degree
        self._ridge_alpha = ridge_alpha
        self._good_error_px = good_error_px
        self._fair_error_px = fair_error_px

    def fit_and_validate(
        self,
        *,
        train_samples: Sequence[CalibrationSample],
        validation_samples: Sequence[CalibrationSample],
        viewport: ViewportDimensions,
        camera_config: CameraConfigSnapshot | None = None,
        total_attempt_count: int | None = None,
    ) -> CalibrationProfile:
        """Fit regression weights on train_samples and evaluate strictly on validation_samples."""
        if len(train_samples) < 6:
            raise CalibrationError(
                f"At least 6 calibration points are required, got {len(train_samples)}."
            )
        if not validation_samples:
            raise CalibrationError(
                "Holdout validation samples are required; refusing to validate on training data alone."
            )

        x_train = np.asarray([s.feature_vector for s in train_samples], dtype=np.float64)
        y_tx = np.asarray([s.target_x for s in train_samples], dtype=np.float64)
        y_ty = np.asarray([s.target_y for s in train_samples], dtype=np.float64)

        mean = np.mean(x_train, axis=0)
        std = np.std(x_train, axis=0)
        std_safe = np.where(std < 1e-6, 1.0, std)

        z_train = (x_train - mean) / std_safe
        design_train = build_polynomial_design_matrix(z_train, degree=self._degree)

        weights_x = fit_ridge_regression(design_train, y_tx, alpha=self._ridge_alpha)
        weights_y = fit_ridge_regression(design_train, y_ty, alpha=self._ridge_alpha)

        # Evaluate strictly on unseen validation samples
        x_val = np.asarray([s.feature_vector for s in validation_samples], dtype=np.float64)
        z_val = (x_val - mean) / std_safe
        design_val = build_polynomial_design_matrix(z_val, degree=self._degree)

        pred_vx = design_val @ weights_x
        pred_vy = design_val @ weights_y
        true_vx = np.asarray([s.target_x for s in validation_samples], dtype=np.float64)
        true_vy = np.asarray([s.target_y for s in validation_samples], dtype=np.float64)

        errors = np.hypot(pred_vx - true_vx, pred_vy - true_vy)
        metrics = self._compute_metrics(
            errors=errors,
            viewport=viewport,
            valid_count=len(validation_samples),
            total_attempts=total_attempt_count or len(validation_samples),
        )

        return CalibrationProfile(
            id=new_id("cal"),
            model_version=self._model_version,
            feature_extraction_version=self._feature_extraction_version,
            viewport=viewport,
            calibrated_at=utc_now(),
            weights_x=tuple(float(v) for v in weights_x),
            weights_y=tuple(float(v) for v in weights_y),
            feature_mean=tuple(float(v) for v in mean),
            feature_std=tuple(float(v) for v in std_safe),
            degree=self._degree,
            ridge_alpha=self._ridge_alpha,
            metrics=metrics,
            camera_config=camera_config
            or CameraConfigSnapshot(camera_index=0, frame_width=1280, frame_height=720, fps=15),
        )

    def fit_from_accumulators(
        self,
        *,
        accumulators: Sequence[PointSampleAccumulator],
        viewport: ViewportDimensions,
        camera_config: CameraConfigSnapshot | None = None,
    ) -> CalibrationProfile:
        """Fit from point accumulators, automatically using validation points or holdout splits."""
        train_samples: list[CalibrationSample] = []
        val_samples: list[CalibrationSample] = []
        total_attempts = 0

        has_explicit_val = any(acc.target.is_validation for acc in accumulators)
        for acc in accumulators:
            total_attempts += len(acc.valid_features) + acc.rejected_count
            if has_explicit_val:
                sample = acc.representative_sample()
                if acc.target.is_validation:
                    val_samples.append(sample)
                else:
                    train_samples.append(sample)
            else:
                tr, va = acc.split_train_and_holdout()
                train_samples.append(tr)
                val_samples.append(va)

        valid_frames = sum(len(acc.valid_features) for acc in accumulators)
        profile = self.fit_and_validate(
            train_samples=train_samples,
            validation_samples=val_samples,
            viewport=viewport,
            camera_config=camera_config,
            total_attempt_count=max(1, total_attempts),
        )
        # Recompute valid prediction ratio from actual frame capture acceptance rate
        ratio = min(1.0, valid_frames / max(1, total_attempts))
        updated_metrics = CalibrationMetrics(
            mean_error_px=profile.metrics.mean_error_px,
            median_error_px=profile.metrics.median_error_px,
            p90_error_px=profile.metrics.p90_error_px,
            max_error_px=profile.metrics.max_error_px,
            valid_prediction_ratio=ratio,
            confidence=profile.metrics.confidence * (0.4 + 0.6 * ratio),
            quality=profile.metrics.quality,
            validation_sample_count=profile.metrics.validation_sample_count,
        )
        return CalibrationProfile(
            id=profile.id,
            model_version=profile.model_version,
            feature_extraction_version=profile.feature_extraction_version,
            viewport=profile.viewport,
            calibrated_at=profile.calibrated_at,
            weights_x=profile.weights_x,
            weights_y=profile.weights_y,
            feature_mean=profile.feature_mean,
            feature_std=profile.feature_std,
            degree=profile.degree,
            ridge_alpha=profile.ridge_alpha,
            metrics=updated_metrics,
            camera_config=profile.camera_config,
        )

    def _compute_metrics(
        self,
        *,
        errors: NDArray[np.float64],
        viewport: ViewportDimensions,
        valid_count: int,
        total_attempts: int,
    ) -> CalibrationMetrics:
        mean_err = float(np.mean(errors))
        median_err = float(np.median(errors))
        p90_err = float(np.percentile(errors, 90))
        max_err = float(np.max(errors))
        valid_ratio = min(1.0, valid_count / max(1, total_attempts))

        diag = math.hypot(viewport.width, viewport.height)
        norm_err = mean_err / max(1.0, diag)
        confidence = max(0.0, min(1.0, math.exp(-norm_err * 8.0)))

        if mean_err <= self._good_error_px and confidence >= 0.70:
            quality = TrackingQuality.GOOD
        elif mean_err <= self._fair_error_px and confidence >= 0.50:
            quality = TrackingQuality.FAIR
        else:
            quality = TrackingQuality.POOR

        return CalibrationMetrics(
            mean_error_px=mean_err,
            median_error_px=median_err,
            p90_error_px=p90_err,
            max_error_px=max_err,
            valid_prediction_ratio=valid_ratio,
            confidence=confidence,
            quality=quality,
            validation_sample_count=int(errors.size),
        )
