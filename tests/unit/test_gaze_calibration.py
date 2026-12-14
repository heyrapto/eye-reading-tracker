"""Unit tests for gaze filtering, polynomial gaze mapping, and 9-point calibration."""

from __future__ import annotations

import math

from reading_tracker.domain.enums import TrackingQuality, TrackingStatus
from reading_tracker.domain.value_objects import (
    CalibrationSample,
    EyeFeatures,
    GazeSample,
    ViewportDimensions,
)
from reading_tracker.vision.calibration import (
    NinePointCalibrator,
    PointSampleAccumulator,
    generate_calibration_targets,
)
from reading_tracker.vision.filtering import GazeFilterConfig, GazeSignalFilter, OneEuroFilter1D
from reading_tracker.vision.gaze import PolynomialGazeEstimator


def _synthetic_eye_features_for_target(
    target_x: float,
    target_y: float,
    viewport: ViewportDimensions,
    *,
    timestamp: float = 1.0,
    head_yaw: float = 0.0,
) -> EyeFeatures:
    """Deterministic smooth forward model mapping screen coordinates to iris features."""
    nx = target_x / viewport.width - 0.5
    ny = target_y / viewport.height - 0.5
    iris_x = 0.18 * nx + 0.02 * (nx * nx) - 0.04 * head_yaw
    iris_y = 0.14 * ny + 0.01 * (ny * nx)
    return EyeFeatures(
        timestamp=timestamp,
        face_detected=True,
        face_count=1,
        face_confidence=0.95,
        left_iris_rel_x=iris_x,
        left_iris_rel_y=iris_y,
        right_iris_rel_x=iris_x + 0.005,
        right_iris_rel_y=iris_y - 0.002,
        left_ear=0.31,
        right_ear=0.30,
        blink_detected=False,
        head_yaw=head_yaw,
        head_pitch=0.01,
        head_roll=0.0,
        head_center_x=0.5,
        head_center_y=0.48,
        head_scale=0.22,
        eye_visibility=0.94,
    )


def test_nine_point_calibration_and_holdout_validation() -> None:
    vp = ViewportDimensions(width=1280.0, height=800.0)
    targets = generate_calibration_targets(vp, include_validation_points=True)
    assert len(targets) == 13
    assert sum(1 for t in targets if not t.is_validation) == 9
    assert sum(1 for t in targets if t.is_validation) == 4

    accumulators: list[PointSampleAccumulator] = []
    ts = 10.0
    for target in targets:
        acc = PointSampleAccumulator(target=target, settle_sec=0.2, min_valid_samples=5)
        for _step in range(10):
            ts += 0.08
            feat = _synthetic_eye_features_for_target(
                target.target_x, target.target_y, vp, timestamp=ts
            )
            acc.add_features(feat)
        accumulators.append(acc)

    calibrator = NinePointCalibrator(degree=2, ridge_alpha=0.1)
    profile = calibrator.fit_from_accumulators(accumulators=accumulators, viewport=vp)

    assert profile.metrics.validation_sample_count == 4
    assert profile.metrics.mean_error_px < 25.0
    assert profile.metrics.quality == TrackingQuality.GOOD
    assert profile.metrics.confidence >= 0.70

    estimator = PolynomialGazeEstimator()
    estimator.set_calibration(profile, vp)
    assert estimator.is_calibrated

    # Test prediction at an unseen point near center-left
    probe = _synthetic_eye_features_for_target(420.0, 310.0, vp, timestamp=99.0)
    gaze = estimator.estimate(probe, viewport=vp)
    assert gaze.tracking_valid
    assert gaze.status == TrackingStatus.LOOKING_AT_ARTICLE
    assert math.hypot(gaze.x - 420.0, gaze.y - 310.0) < 30.0


def test_estimator_invalidates_when_viewport_resizes_substantially() -> None:
    vp = ViewportDimensions(width=1280.0, height=800.0)
    targets = generate_calibration_targets(vp, include_validation_points=True)
    train = [
        CalibrationSample(
            target_x=t.target_x,
            target_y=t.target_y,
            feature_vector=_synthetic_eye_features_for_target(
                t.target_x, t.target_y, vp
            ).feature_vector(),
            confidence=0.9,
            is_validation=False,
        )
        for t in targets
        if not t.is_validation
    ]
    val = [
        CalibrationSample(
            target_x=t.target_x,
            target_y=t.target_y,
            feature_vector=_synthetic_eye_features_for_target(
                t.target_x, t.target_y, vp
            ).feature_vector(),
            confidence=0.9,
            is_validation=True,
        )
        for t in targets
        if t.is_validation
    ]
    profile = NinePointCalibrator(ridge_alpha=0.1).fit_and_validate(
        train_samples=train, validation_samples=val, viewport=vp
    )
    estimator = PolynomialGazeEstimator()
    estimator.set_calibration(profile, vp)
    assert estimator.is_calibrated

    resized_vp = ViewportDimensions(width=800.0, height=600.0)
    probe = _synthetic_eye_features_for_target(400.0, 300.0, vp, timestamp=50.0)
    gaze = estimator.estimate(probe, viewport=resized_vp)
    assert not gaze.tracking_valid
    assert gaze.status == TrackingStatus.UNCALIBRATED
    assert not estimator.is_calibrated


def test_gaze_signal_filter_smooths_and_rejects_blinks_and_spikes() -> None:
    flt = GazeSignalFilter(
        GazeFilterConfig(
            use_one_euro=False,
            ema_alpha=0.5,
            max_velocity_px_per_sec=2000.0,
            outlier_jump_px=400.0,
        )
    )
    s1 = flt.filter_sample(
        GazeSample(
            timestamp=1.0,
            x=200.0,
            y=200.0,
            confidence=0.9,
            face_detected=True,
            blink_detected=False,
            tracking_valid=True,
        )
    )
    assert s1.x == 200.0

    # Normal saccade/reading step
    s2 = flt.filter_sample(
        GazeSample(
            timestamp=1.1,
            x=240.0,
            y=200.0,
            confidence=0.9,
            face_detected=True,
            blink_detected=False,
            tracking_valid=True,
        )
    )
    assert s2.tracking_valid and 215.0 <= s2.x <= 225.0

    # Blink rejected, retains last valid location with tracking_valid=False
    s3 = flt.filter_sample(
        GazeSample(
            timestamp=1.18,
            x=900.0,
            y=900.0,
            confidence=0.9,
            face_detected=True,
            blink_detected=True,
            tracking_valid=False,
        )
    )
    assert not s3.tracking_valid
    assert s3.x == s2.x

    # Extreme single-frame spike rejected
    s4 = flt.filter_sample(
        GazeSample(
            timestamp=1.22,
            x=950.0,
            y=800.0,
            confidence=0.8,
            face_detected=True,
            blink_detected=False,
            tracking_valid=True,
        )
    )
    assert not s4.tracking_valid
    assert s4.status == TrackingStatus.LOW_CONFIDENCE


def test_one_euro_filter_reduces_jitter_with_low_saccade_lag() -> None:
    euro = OneEuroFilter1D(min_cutoff=1.2, beta=0.02, d_cutoff=1.0)
    assert euro.filter(0.0, 100.0) == 100.0
    # Micro-jitter near 100 is damped strongly
    steady = euro.filter(0.08, 106.0)
    assert 100.0 < steady < 104.5
    # Fast saccade tracks closely without extreme lag
    saccade = euro.filter(0.16, 420.0)
    assert saccade > 200.0
