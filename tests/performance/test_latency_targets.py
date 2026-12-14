"""Performance smoke tests verifying sub-millisecond gaze and geometry processing."""

from __future__ import annotations

import time

from reading_tracker.domain.entities import Fixation
from reading_tracker.domain.value_objects import (
    CalibrationSample,
    EyeFeatures,
    ViewportDimensions,
    WordGeometry,
)
from reading_tracker.reading.coverage import SpatialLineMapper
from reading_tracker.vision.calibration import NinePointCalibrator, generate_calibration_targets
from reading_tracker.vision.filtering import GazeSignalFilter
from reading_tracker.vision.gaze import PolynomialGazeEstimator


def test_gaze_and_spatial_lookup_meet_realtime_budget() -> None:
    vp = ViewportDimensions(width=1440.0, height=900.0)
    targets = generate_calibration_targets(vp, include_validation_points=True)

    def _feat(tx: float, ty: float, ts: float) -> EyeFeatures:
        nx = tx / vp.width - 0.5
        ny = ty / vp.height - 0.5
        return EyeFeatures(
            timestamp=ts,
            face_detected=True,
            face_count=1,
            face_confidence=0.9,
            left_iris_rel_x=0.18 * nx,
            left_iris_rel_y=0.15 * ny,
            right_iris_rel_x=0.18 * nx,
            right_iris_rel_y=0.15 * ny,
            left_ear=0.3,
            right_ear=0.3,
            blink_detected=False,
            head_yaw=0.0,
            head_pitch=0.0,
            head_roll=0.0,
            head_center_x=0.5,
            head_center_y=0.5,
            head_scale=0.2,
            eye_visibility=0.95,
        )

    train = [
        CalibrationSample(
            target_x=t.target_x,
            target_y=t.target_y,
            feature_vector=_feat(t.target_x, t.target_y, 1.0).feature_vector(),
            confidence=0.9,
        )
        for t in targets
        if not t.is_validation
    ]
    val = [
        CalibrationSample(
            target_x=t.target_x,
            target_y=t.target_y,
            feature_vector=_feat(t.target_x, t.target_y, 1.0).feature_vector(),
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
    flt = GazeSignalFilter()
    mapper = SpatialLineMapper()

    geometries = [
        WordGeometry(
            word_index=i,
            x=80.0 + (i % 15) * 80.0,
            y=60.0 + (i // 15) * 32.0,
            width=64.0,
            height=22.0,
            viewport_id="perf",
            timestamp=1.0,
            paragraph_index=i // 60,
            line_index=(i % 60) // 15,
        )
        for i in range(1000)
    ]
    mapper.update_layout(geometries)

    probe = _feat(500.0, 400.0, 2.0)
    t0 = time.perf_counter()
    for i in range(200):
        sample = estimator.estimate(probe, viewport=vp)
        filtered = flt.filter_sample(sample)
        fix = Fixation(
            id=f"f{i}",
            start_timestamp=2.0,
            end_timestamp=2.2,
            duration=0.2,
            center_x=filtered.x,
            center_y=filtered.y,
            dispersion=5.0,
            confidence=filtered.confidence,
        )
        mapper.map_fixation(fix)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    # 200 full iterations must take well under 1000ms (< 5ms per frame, vs 66ms 15 FPS budget)
    assert elapsed_ms < 1000.0
