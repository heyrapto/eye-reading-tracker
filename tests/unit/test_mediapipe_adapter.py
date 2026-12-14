"""Unit tests for MediaPipe Face Landmarker feature extraction and bootstrap wiring."""

from __future__ import annotations

from typing import TYPE_CHECKING

from reading_tracker.bootstrap import build_application
from reading_tracker.infrastructure.config import AppConfig
from reading_tracker.vision.landmarks import (
    NormalizedLandmarkPoint,
    extract_eye_features_from_landmarks,
)

if TYPE_CHECKING:
    from pathlib import Path


def _make_synthetic_478_landmarks(
    *,
    iris_dx: float = 0.0,
    iris_dy: float = 0.0,
    eyelid_open: float = 0.02,
) -> list[NormalizedLandmarkPoint]:
    pts = [NormalizedLandmarkPoint(0.5, 0.5, 0.0) for _ in range(478)]
    # Nose tip (1)
    pts[1] = NormalizedLandmarkPoint(0.5, 0.55, -0.05)

    # Subject's Left eye: inner=362, outer=263
    pts[362] = NormalizedLandmarkPoint(0.55, 0.45, 0.0)
    pts[263] = NormalizedLandmarkPoint(0.65, 0.45, 0.0)
    for idx in (385, 386, 387):
        pts[idx] = NormalizedLandmarkPoint(0.60, 0.45 - eyelid_open, 0.0)
    for idx in (380, 374, 373):
        pts[idx] = NormalizedLandmarkPoint(0.60, 0.45 + eyelid_open, 0.0)
    for idx in (474, 475, 476, 477):
        pts[idx] = NormalizedLandmarkPoint(0.60 + iris_dx, 0.45 + iris_dy, 0.0)

    # Subject's Right eye: outer=33, inner=133
    pts[33] = NormalizedLandmarkPoint(0.35, 0.45, 0.0)
    pts[133] = NormalizedLandmarkPoint(0.45, 0.45, 0.0)
    for idx in (160, 159, 158):
        pts[idx] = NormalizedLandmarkPoint(0.40, 0.45 - eyelid_open, 0.0)
    for idx in (144, 145, 153):
        pts[idx] = NormalizedLandmarkPoint(0.40, 0.45 + eyelid_open, 0.0)
    for idx in (469, 470, 471, 472):
        pts[idx] = NormalizedLandmarkPoint(0.40 + iris_dx, 0.45 + iris_dy, 0.0)

    return pts


def test_extract_eye_features_no_face() -> None:
    feat = extract_eye_features_from_landmarks(
        timestamp=1.0,
        face_landmarks_list=[],
        lighting_score=0.7,
    )
    assert not feat.face_detected
    assert feat.face_count == 0
    assert not feat.is_usable()


def test_extract_eye_features_multiple_faces_rejected() -> None:
    face = _make_synthetic_478_landmarks()
    feat = extract_eye_features_from_landmarks(
        timestamp=1.0,
        face_landmarks_list=[face, face],
    )
    assert feat.face_detected
    assert feat.face_count == 2
    assert not feat.is_usable()


def test_extract_eye_features_iris_shift_and_blink() -> None:
    open_face = _make_synthetic_478_landmarks(iris_dx=0.02, eyelid_open=0.018)
    feat_open = extract_eye_features_from_landmarks(
        timestamp=1.0,
        face_landmarks_list=[open_face],
        transformation_matrix=[
            [1.0, 0.0, 0.0, 0.0],
            [0.0, 1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ],
    )
    assert feat_open.is_usable()
    assert not feat_open.blink_detected
    assert feat_open.left_iris_rel_x > 0.1
    assert feat_open.right_iris_rel_x > 0.1

    closed_face = _make_synthetic_478_landmarks(eyelid_open=0.002)
    feat_blink = extract_eye_features_from_landmarks(
        timestamp=1.1,
        face_landmarks_list=[closed_face],
    )
    assert feat_blink.blink_detected
    assert not feat_blink.is_usable()


def test_build_application_wires_and_shuts_down(tmp_path: Path) -> None:
    cfg = AppConfig(
        environment="test",
        data_dir=tmp_path,
        database_path=tmp_path / "app.db",
        token_file_path=tmp_path / "api_token",
    )
    container = build_application(cfg)
    try:
        snap = container.coordinator.snapshot()
        assert snap.calibrated is False
        assert snap.extension_connected is False
    finally:
        container.shutdown()
