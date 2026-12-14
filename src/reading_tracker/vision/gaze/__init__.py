"""Gaze estimation models."""

from reading_tracker.vision.gaze.polynomial_gaze_estimator import (
    PolynomialGazeEstimator,
    build_polynomial_design_matrix,
    fit_ridge_regression,
)

__all__ = [
    "PolynomialGazeEstimator",
    "build_polynomial_design_matrix",
    "fit_ridge_regression",
]
