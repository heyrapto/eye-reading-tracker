"""Unit tests for Phase 1 core domain models and architecture boundaries."""

from __future__ import annotations

import ast
from pathlib import Path

from reading_tracker.domain.enums import (
    CameraState,
    CoverageStatus,
    SessionStatus,
    TrackingQuality,
    TrackingStatus,
)
from reading_tracker.domain.value_objects import (
    CalibrationMetrics,
    CalibrationProfile,
    EyeFeatures,
    ViewportDimensions,
    WordGeometry,
)
from reading_tracker.infrastructure.config import AppConfig
from reading_tracker.shared.types import utc_now


def test_domain_has_no_forbidden_infrastructure_imports() -> None:
    """Verify domain layer does not depend on OpenCV, MediaPipe, FastAPI, SQLite, or PySide6."""
    forbidden = {"cv2", "mediapipe", "fastapi", "sqlite3", "sqlalchemy", "PySide6", "uvicorn"}
    domain_dir = Path(__file__).resolve().parents[2] / "src" / "reading_tracker" / "domain"
    for py_file in domain_dir.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top not in forbidden, f"{py_file} imports forbidden module {top}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                assert top not in forbidden, f"{py_file} imports forbidden module {top}"


def test_viewport_substantial_difference_detection() -> None:
    vp1 = ViewportDimensions(width=1440, height=900, device_pixel_ratio=2.0, zoom_level=1.0)
    vp2 = ViewportDimensions(width=1440, height=900, device_pixel_ratio=2.0, zoom_level=1.0)
    vp_resized = ViewportDimensions(width=1200, height=900, device_pixel_ratio=2.0, zoom_level=1.0)
    vp_zoomed = ViewportDimensions(width=1440, height=900, device_pixel_ratio=2.0, zoom_level=1.25)

    assert not vp1.substantially_differs_from(vp2)
    assert vp1.substantially_differs_from(vp_resized)
    assert vp1.substantially_differs_from(vp_zoomed)


def test_eye_features_usability_and_vector() -> None:
    usable = EyeFeatures(
        timestamp=1.0,
        face_detected=True,
        face_count=1,
        face_confidence=0.9,
        left_iris_rel_x=0.1,
        left_iris_rel_y=-0.05,
        right_iris_rel_x=0.12,
        right_iris_rel_y=-0.04,
        left_ear=0.31,
        right_ear=0.30,
        blink_detected=False,
        head_yaw=0.02,
        head_pitch=-0.01,
        head_roll=0.0,
        head_center_x=0.5,
        head_center_y=0.45,
        head_scale=0.22,
        eye_visibility=0.92,
    )
    assert usable.is_usable()
    assert len(usable.feature_vector()) == 12

    blinking = EyeFeatures(
        timestamp=1.1,
        face_detected=True,
        face_count=1,
        face_confidence=0.9,
        left_iris_rel_x=0.1,
        left_iris_rel_y=-0.05,
        right_iris_rel_x=0.12,
        right_iris_rel_y=-0.04,
        left_ear=0.10,
        right_ear=0.10,
        blink_detected=True,
        head_yaw=0.02,
        head_pitch=-0.01,
        head_roll=0.0,
        head_center_x=0.5,
        head_center_y=0.45,
        head_scale=0.22,
        eye_visibility=0.92,
    )
    assert not blinking.is_usable()


def test_calibration_profile_compatibility() -> None:
    vp = ViewportDimensions(width=1280, height=800)
    profile = CalibrationProfile(
        id="cal_1",
        model_version="poly2-ridge-v1",
        feature_extraction_version="mp-face-iris-v1",
        viewport=vp,
        calibrated_at=utc_now(),
        weights_x=(0.0,),
        weights_y=(0.0,),
        feature_mean=(0.0,),
        feature_std=(1.0,),
        degree=2,
        ridge_alpha=1.0,
        metrics=CalibrationMetrics(
            mean_error_px=35.0,
            median_error_px=30.0,
            p90_error_px=55.0,
            max_error_px=70.0,
            valid_prediction_ratio=0.95,
            confidence=0.88,
            quality=TrackingQuality.GOOD,
            validation_sample_count=18,
        ),
    )
    ok, reason = profile.is_compatible_with(
        model_version="poly2-ridge-v1",
        feature_extraction_version="mp-face-iris-v1",
        viewport=vp,
    )
    assert ok and reason is None

    ok2, reason2 = profile.is_compatible_with(
        model_version="poly2-ridge-v1",
        feature_extraction_version="mp-face-iris-v1",
        viewport=ViewportDimensions(width=900, height=800),
    )
    assert not ok2 and reason2 is not None


def test_word_geometry_distance() -> None:
    box = WordGeometry(
        word_index=0,
        x=100.0,
        y=200.0,
        width=50.0,
        height=20.0,
        viewport_id="v1",
        timestamp=1.0,
    )
    assert box.distance_to(120.0, 210.0) == 0.0
    assert box.distance_to(100.0, 230.0) == 10.0


def test_app_config_loopback_validation() -> None:
    cfg = AppConfig()
    assert cfg.ensure_loopback_host() == "127.0.0.1"
    bad_cfg = AppConfig(api_host="0.0.0.0")
    try:
        bad_cfg.ensure_loopback_host()
    except ValueError as exc:
        assert "loopback" in str(exc)
    else:
        raise AssertionError("Expected ValueError for 0.0.0.0 host")


def test_enums_exist() -> None:
    assert SessionStatus.ACTIVE.value == "active"
    assert TrackingStatus.LOOKING_AT_ARTICLE.value == "looking_at_article"
    assert CoverageStatus.APPEARS_COVERED.value == "appears_covered"
    assert CameraState.RUNNING.value == "running"
