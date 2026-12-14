"""Polynomial ridge-regression gaze estimator mapping normalized eye features to CSS viewport."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np

from reading_tracker.domain.enums import TrackingStatus
from reading_tracker.domain.value_objects import (
    CalibrationProfile,
    EyeFeatures,
    GazeSample,
    ViewportDimensions,
)
from reading_tracker.shared.constants import (
    CALIBRATION_MODEL_VERSION,
    FEATURE_EXTRACTION_VERSION,
)

if TYPE_CHECKING:
    from numpy.typing import NDArray


def build_polynomial_design_matrix(
    features: NDArray[np.float64],
    *,
    degree: int = 2,
) -> NDArray[np.float64]:
    """Expand standardized N x D features into [1, x_i, x_i^2, x_i*x_j] design matrix."""
    n_samples, n_features = features.shape
    columns: list[NDArray[np.float64]] = [np.ones((n_samples, 1), dtype=np.float64)]
    columns.append(features)
    if degree >= 2:
        # Include squared terms and key iris/head interaction terms without exploding dimensionality
        columns.append(features * features)
        interactions: list[NDArray[np.float64]] = []
        # Interact iris features (0..5) with head pose features (6..11) and each other
        for i in range(min(6, n_features)):
            for j in range(i + 1, n_features):
                interactions.append((features[:, i] * features[:, j])[:, np.newaxis])
        if interactions:
            columns.extend(interactions)
    return np.hstack(columns)


def fit_ridge_regression(
    design_matrix: NDArray[np.float64],
    targets: NDArray[np.float64],
    *,
    alpha: float = 1.0,
) -> NDArray[np.float64]:
    """Solve regularized least squares (X^T X + alpha I) w = X^T y (unpenalized intercept)."""
    n_cols = design_matrix.shape[1]
    reg = np.eye(n_cols, dtype=np.float64) * float(alpha)
    reg[0, 0] = 0.0  # Do not penalize the intercept term
    lhs = design_matrix.T @ design_matrix + reg
    rhs = design_matrix.T @ targets
    weights: NDArray[np.float64] = np.linalg.solve(lhs, rhs)
    return weights


class PolynomialGazeEstimator:
    """Configurable, versioned polynomial ridge-regression gaze estimator."""

    def __init__(
        self,
        *,
        model_version: str = CALIBRATION_MODEL_VERSION,
        feature_extraction_version: str = FEATURE_EXTRACTION_VERSION,
        min_calibration_confidence: float = 0.50,
        outside_margin_px: float = 80.0,
    ) -> None:
        self._model_version = model_version
        self._feature_extraction_version = feature_extraction_version
        self._min_calibration_confidence = min_calibration_confidence
        self._outside_margin_px = outside_margin_px

        self._profile: CalibrationProfile | None = None
        self._weights_x: NDArray[np.float64] | None = None
        self._weights_y: NDArray[np.float64] | None = None
        self._mean: NDArray[np.float64] | None = None
        self._std: NDArray[np.float64] | None = None
        self._invalidation_reason: str | None = None

    @property
    def model_version(self) -> str:
        return self._model_version

    @property
    def is_calibrated(self) -> bool:
        return (
            self._profile is not None
            and self._weights_x is not None
            and self._weights_y is not None
        )

    @property
    def invalidation_reason(self) -> str | None:
        return self._invalidation_reason

    @property
    def active_profile(self) -> CalibrationProfile | None:
        return self._profile

    def set_calibration(
        self,
        profile: CalibrationProfile | None,
        viewport: ViewportDimensions | None = None,
    ) -> None:
        """Attach a calibration profile after verifying version and viewport compatibility."""
        if profile is None:
            self._clear()
            self._invalidation_reason = "No calibration profile loaded."
            return

        check_vp = viewport if viewport is not None else profile.viewport
        ok, reason = profile.is_compatible_with(
            model_version=self._model_version,
            feature_extraction_version=self._feature_extraction_version,
            viewport=check_vp,
            min_confidence=self._min_calibration_confidence,
        )
        if not ok:
            self._clear()
            self._invalidation_reason = reason
            return

        self._profile = profile
        self._weights_x = np.asarray(profile.weights_x, dtype=np.float64)
        self._weights_y = np.asarray(profile.weights_y, dtype=np.float64)
        self._mean = np.asarray(profile.feature_mean, dtype=np.float64)
        std = np.asarray(profile.feature_std, dtype=np.float64)
        self._std = np.where(std < 1e-6, 1.0, std)
        self._invalidation_reason = None

    def _clear(self) -> None:
        self._profile = None
        self._weights_x = None
        self._weights_y = None
        self._mean = None
        self._std = None

    def estimate(
        self,
        features: EyeFeatures,
        *,
        viewport: ViewportDimensions | None = None,
    ) -> GazeSample:
        """Predict calibrated viewport coordinates and confidence from EyeFeatures."""
        if not features.face_detected or features.face_count != 1:
            return GazeSample(
                timestamp=features.timestamp,
                x=0.0,
                y=0.0,
                confidence=0.0,
                face_detected=features.face_detected,
                blink_detected=features.blink_detected,
                tracking_valid=False,
                status=TrackingStatus.EYES_NOT_DETECTED,
            )

        if self._profile is None or self._weights_x is None or self._weights_y is None:
            return GazeSample(
                timestamp=features.timestamp,
                x=0.0,
                y=0.0,
                confidence=0.0,
                face_detected=True,
                blink_detected=features.blink_detected,
                tracking_valid=False,
                status=TrackingStatus.UNCALIBRATED,
            )

        active_vp = viewport if viewport is not None else self._profile.viewport
        if self._profile.viewport.substantially_differs_from(active_vp):
            self._clear()
            self._invalidation_reason = (
                "Browser viewport changed substantially; recalibration required."
            )
            return GazeSample(
                timestamp=features.timestamp,
                x=0.0,
                y=0.0,
                confidence=0.0,
                face_detected=True,
                blink_detected=features.blink_detected,
                tracking_valid=False,
                status=TrackingStatus.UNCALIBRATED,
            )

        if features.blink_detected or not features.is_usable():
            return GazeSample(
                timestamp=features.timestamp,
                x=0.0,
                y=0.0,
                confidence=0.0,
                face_detected=True,
                blink_detected=features.blink_detected,
                tracking_valid=False,
                status=TrackingStatus.LOW_CONFIDENCE,
            )

        assert self._mean is not None and self._std is not None
        vec = np.asarray(features.feature_vector(), dtype=np.float64)[np.newaxis, :]
        z = (vec - self._mean) / self._std
        design = build_polynomial_design_matrix(z, degree=self._profile.degree)
        pred_x = float((design @ self._weights_x)[0])
        pred_y = float((design @ self._weights_y)[0])

        # Penalize confidence if input features deviate far from calibration distribution
        mean_abs_z = float(np.mean(np.abs(z)))
        ood_factor = math.exp(-max(0.0, mean_abs_z - 2.0) * 0.5)
        confidence = max(
            0.0,
            min(
                1.0,
                features.face_confidence
                * features.eye_visibility
                * self._profile.metrics.confidence
                * ood_factor,
            ),
        )

        # Check whether gaze falls inside the browser viewport (with small tolerance margin)
        in_viewport = (
            -self._outside_margin_px <= pred_x <= active_vp.width + self._outside_margin_px
            and -self._outside_margin_px <= pred_y <= active_vp.height + self._outside_margin_px
        )
        status = (
            TrackingStatus.LOOKING_AT_ARTICLE
            if in_viewport
            else TrackingStatus.LOOKING_OUTSIDE_ARTICLE
        )
        if confidence < 0.35:
            status = TrackingStatus.LOW_CONFIDENCE

        clamped_x = min(
            max(pred_x, -self._outside_margin_px), active_vp.width + self._outside_margin_px
        )
        clamped_y = min(
            max(pred_y, -self._outside_margin_px), active_vp.height + self._outside_margin_px
        )

        return GazeSample(
            timestamp=features.timestamp,
            x=clamped_x,
            y=clamped_y,
            confidence=confidence,
            face_detected=True,
            blink_detected=False,
            tracking_valid=confidence >= 0.35,
            raw_x=pred_x,
            raw_y=pred_y,
            status=status,
        )
