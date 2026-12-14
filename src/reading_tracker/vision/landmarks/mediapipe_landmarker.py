"""MediaPipe Tasks Face Landmarker adapter producing normalized EyeFeatures."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import vision
from mediapipe.tasks.python.core import base_options

from reading_tracker.domain.value_objects import EyeFeatures
from reading_tracker.shared.constants import FEATURE_EXTRACTION_VERSION
from reading_tracker.shared.exceptions import VisionModelError

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from reading_tracker.domain.interfaces import CameraFrame

logger = logging.getLogger(__name__)

# MediaPipe 478-point Face Landmarker indices (isolated strictly inside this adapter)
_LEFT_EYE_OUTER = 263
_LEFT_EYE_INNER = 362
_LEFT_EYE_TOP = (386, 385, 387)
_LEFT_EYE_BOTTOM = (374, 380, 373)
_LEFT_IRIS_RING = (474, 475, 476, 477)

_RIGHT_EYE_OUTER = 33
_RIGHT_EYE_INNER = 133
_RIGHT_EYE_TOP = (159, 160, 158)
_RIGHT_EYE_BOTTOM = (145, 144, 153)
_RIGHT_IRIS_RING = (469, 470, 471, 472)

_NOSE_TIP = 1


@dataclass(frozen=True, slots=True)
class NormalizedLandmarkPoint:
    """Backend-neutral landmark point used internally for pure feature conversion."""

    x: float
    y: float
    z: float = 0.0
    visibility: float = 1.0


def _dist2d(a: NormalizedLandmarkPoint, b: NormalizedLandmarkPoint) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def _compute_eye_metrics(
    landmarks: Sequence[NormalizedLandmarkPoint],
    *,
    outer_idx: int,
    inner_idx: int,
    top_indices: tuple[int, int, int],
    bottom_indices: tuple[int, int, int],
    iris_indices: tuple[int, int, int, int],
) -> tuple[float, float, float, float]:
    """Return (iris_rel_x, iris_rel_y, ear, visibility) normalized in eye-socket frame."""
    outer = landmarks[outer_idx]
    inner = landmarks[inner_idx]
    eye_dx = outer.x - inner.x
    eye_dy = outer.y - inner.y
    eye_width = math.hypot(eye_dx, eye_dy)
    if eye_width < 1e-5:
        return 0.0, 0.0, 0.0, 0.0

    # Local orthonormal basis along the eye-corner axis (invariant to slight head roll)
    ux = eye_dx / eye_width
    uy = eye_dy / eye_width
    vx = -uy
    vy = ux

    top_mid_x = sum(landmarks[i].x for i in top_indices) / len(top_indices)
    top_mid_y = sum(landmarks[i].y for i in top_indices) / len(top_indices)
    bot_mid_x = sum(landmarks[i].x for i in bottom_indices) / len(bottom_indices)
    bot_mid_y = sum(landmarks[i].y for i in bottom_indices) / len(bottom_indices)

    eye_center_x = 0.5 * (outer.x + inner.x)
    eye_center_y = 0.5 * (outer.y + inner.y)
    lid_center_y = 0.5 * (top_mid_y + bot_mid_y)
    lid_center_x = 0.5 * (top_mid_x + bot_mid_x)
    ref_x = 0.5 * (eye_center_x + lid_center_x)
    ref_y = 0.5 * (eye_center_y + lid_center_y)

    # Vertical aperture for EAR
    v1 = _dist2d(landmarks[top_indices[1]], landmarks[bottom_indices[1]])
    v2 = _dist2d(landmarks[top_indices[2]], landmarks[bottom_indices[2]])
    v_center = math.hypot(top_mid_x - bot_mid_x, top_mid_y - bot_mid_y)
    ear = (v1 + v2 + v_center) / (3.0 * eye_width)

    iris_x = sum(landmarks[i].x for i in iris_indices) / len(iris_indices)
    iris_y = sum(landmarks[i].y for i in iris_indices) / len(iris_indices)

    rel_dx = iris_x - ref_x
    rel_dy = iris_y - ref_y
    iris_rel_x = (rel_dx * ux + rel_dy * uy) / eye_width
    iris_rel_y = (rel_dx * vx + rel_dy * vy) / max(v_center, eye_width * 0.25)

    vis = min(1.0, max(0.0, (ear - 0.08) / 0.20))
    return iris_rel_x, iris_rel_y, ear, vis


def _euler_from_transformation_matrix(matrix: Any | None) -> tuple[float, float, float]:
    """Extract (yaw, pitch, roll) in radians from a 4x4 facial transformation matrix."""
    if matrix is None:
        return 0.0, 0.0, 0.0
    arr = np.asarray(matrix, dtype=np.float64)
    if arr.shape[0] < 3 or arr.shape[1] < 3:
        return 0.0, 0.0, 0.0
    r = arr[:3, :3]
    sy = math.sqrt(float(r[0, 0] * r[0, 0] + r[1, 0] * r[1, 0]))
    if sy > 1e-6:
        pitch = math.atan2(float(r[2, 1]), float(r[2, 2]))
        yaw = math.atan2(float(-r[2, 0]), sy)
        roll = math.atan2(float(r[1, 0]), float(r[0, 0]))
    else:
        pitch = math.atan2(float(-r[1, 2]), float(r[1, 1]))
        yaw = math.atan2(float(-r[2, 0]), sy)
        roll = 0.0
    return yaw, pitch, roll


def extract_eye_features_from_landmarks(
    *,
    timestamp: float,
    face_landmarks_list: Sequence[Sequence[NormalizedLandmarkPoint]],
    transformation_matrix: Any | None = None,
    blink_left_score: float = 0.0,
    blink_right_score: float = 0.0,
    blink_ear_threshold: float = 0.19,
    lighting_score: float = 1.0,
) -> EyeFeatures:
    """Convert raw MediaPipe-style face landmarks into a normalized EyeFeatures object."""
    face_count = len(face_landmarks_list)
    if face_count == 0:
        return EyeFeatures(
            timestamp=timestamp,
            face_detected=False,
            face_count=0,
            face_confidence=0.0,
            left_iris_rel_x=0.0,
            left_iris_rel_y=0.0,
            right_iris_rel_x=0.0,
            right_iris_rel_y=0.0,
            left_ear=0.0,
            right_ear=0.0,
            blink_detected=False,
            head_yaw=0.0,
            head_pitch=0.0,
            head_roll=0.0,
            head_center_x=0.0,
            head_center_y=0.0,
            head_scale=0.0,
            eye_visibility=0.0,
            lighting_score=lighting_score,
        )

    lms = face_landmarks_list[0]
    if len(lms) < 478:
        return EyeFeatures(
            timestamp=timestamp,
            face_detected=False,
            face_count=face_count,
            face_confidence=0.0,
            left_iris_rel_x=0.0,
            left_iris_rel_y=0.0,
            right_iris_rel_x=0.0,
            right_iris_rel_y=0.0,
            left_ear=0.0,
            right_ear=0.0,
            blink_detected=False,
            head_yaw=0.0,
            head_pitch=0.0,
            head_roll=0.0,
            head_center_x=0.0,
            head_center_y=0.0,
            head_scale=0.0,
            eye_visibility=0.0,
            lighting_score=lighting_score,
        )

    l_x, l_y, l_ear, l_vis = _compute_eye_metrics(
        lms,
        outer_idx=_LEFT_EYE_OUTER,
        inner_idx=_LEFT_EYE_INNER,
        top_indices=_LEFT_EYE_TOP,
        bottom_indices=_LEFT_EYE_BOTTOM,
        iris_indices=_LEFT_IRIS_RING,
    )
    # Invert right-eye x axis so positive iris_rel_x consistently maps rightwards on screen
    r_x_raw, r_y_raw, r_ear, r_vis = _compute_eye_metrics(
        lms,
        outer_idx=_RIGHT_EYE_OUTER,
        inner_idx=_RIGHT_EYE_INNER,
        top_indices=_RIGHT_EYE_TOP,
        bottom_indices=_RIGHT_EYE_BOTTOM,
        iris_indices=_RIGHT_IRIS_RING,
    )
    r_x = -r_x_raw
    r_y = -r_y_raw

    mean_ear = 0.5 * (l_ear + r_ear)
    blink_detected = (
        mean_ear < blink_ear_threshold or blink_left_score >= 0.55 or blink_right_score >= 0.55
    )

    yaw, pitch, roll = _euler_from_transformation_matrix(transformation_matrix)
    nose = lms[_NOSE_TIP]
    left_outer = lms[_LEFT_EYE_OUTER]
    right_outer = lms[_RIGHT_EYE_OUTER]
    head_scale = _dist2d(left_outer, right_outer)
    eye_visibility = 0.5 * (l_vis + r_vis)

    # Penalize confidence for multiple faces or very dark frames
    lighting_factor = min(1.0, max(0.2, lighting_score / 0.25)) if lighting_score < 0.25 else 1.0
    face_confidence = (0.90 if face_count == 1 else 0.20) * lighting_factor

    return EyeFeatures(
        timestamp=timestamp,
        face_detected=True,
        face_count=face_count,
        face_confidence=face_confidence,
        left_iris_rel_x=l_x,
        left_iris_rel_y=l_y,
        right_iris_rel_x=r_x,
        right_iris_rel_y=r_y,
        left_ear=l_ear,
        right_ear=r_ear,
        blink_detected=blink_detected,
        head_yaw=yaw,
        head_pitch=pitch,
        head_roll=roll,
        head_center_x=nose.x,
        head_center_y=nose.y,
        head_scale=head_scale,
        eye_visibility=eye_visibility,
        lighting_score=lighting_score,
    )


class MediaPipeFaceLandmarkerProvider:
    """FaceLandmarkerProvider implemented with the MediaPipe Tasks FaceLandmarker API."""

    def __init__(
        self,
        *,
        model_path: Path,
        min_face_confidence: float = 0.45,
        blink_ear_threshold: float = 0.19,
    ) -> None:
        self._model_path = model_path
        self._min_face_confidence = min_face_confidence
        self._blink_ear_threshold = blink_ear_threshold
        self._landmarker: vision.FaceLandmarker | None = None
        self._last_timestamp_ms: int = 0

    @property
    def feature_extraction_version(self) -> str:
        return FEATURE_EXTRACTION_VERSION

    def initialize(self) -> None:
        """Load the .task model bundle and instantiate FaceLandmarker in VIDEO mode."""
        if self._landmarker is not None:
            return
        if not self._model_path.exists():
            raise VisionModelError(
                f"MediaPipe Face Landmarker model missing at {self._model_path}. "
                "Run: uv run python scripts/download_models.py"
            )

        options = vision.FaceLandmarkerOptions(
            base_options=base_options.BaseOptions(model_asset_path=str(self._model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=2,
            min_face_detection_confidence=self._min_face_confidence,
            min_face_presence_confidence=self._min_face_confidence,
            min_tracking_confidence=self._min_face_confidence,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=True,
        )
        try:
            self._landmarker = vision.FaceLandmarker.create_from_options(options)
        except Exception as exc:
            raise VisionModelError(f"Failed to initialize FaceLandmarker: {exc}") from exc
        self._last_timestamp_ms = 0
        logger.info("Initialized MediaPipe FaceLandmarker from %s", self._model_path)

    def process_frame(self, frame: CameraFrame) -> EyeFeatures:
        """Run MediaPipe Face Landmarker on one RGB frame and return EyeFeatures."""
        if self._landmarker is None:
            raise VisionModelError("FaceLandmarkerProvider.initialize() must be called before use.")

        rgb_array = np.asarray(frame.data, dtype=np.uint8)
        lighting_score = float(np.mean(rgb_array) / 255.0)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_array)

        ts_ms = max(self._last_timestamp_ms + 1, int(frame.timestamp * 1000.0))
        self._last_timestamp_ms = ts_ms
        result = self._landmarker.detect_for_video(mp_image, ts_ms)

        face_lms = [
            [
                NormalizedLandmarkPoint(
                    x=float(lm.x),
                    y=float(lm.y),
                    z=float(lm.z),
                    visibility=float(getattr(lm, "visibility", 1.0) or 1.0),
                )
                for lm in face
            ]
            for face in result.face_landmarks
        ]

        matrix = (
            result.facial_transformation_matrixes[0]
            if result.facial_transformation_matrixes
            else None
        )
        blink_left = 0.0
        blink_right = 0.0
        if result.face_blendshapes:
            for bs in result.face_blendshapes[0]:
                if bs.category_name == "eyeBlinkLeft":
                    blink_left = float(bs.score)
                elif bs.category_name == "eyeBlinkRight":
                    blink_right = float(bs.score)

        return extract_eye_features_from_landmarks(
            timestamp=frame.timestamp,
            face_landmarks_list=face_lms,
            transformation_matrix=matrix,
            blink_left_score=blink_left,
            blink_right_score=blink_right,
            blink_ear_threshold=self._blink_ear_threshold,
            lighting_score=lighting_score,
        )

    def close(self) -> None:
        """Close MediaPipe FaceLandmarker cleanly."""
        if self._landmarker is not None:
            try:
                self._landmarker.close()
            finally:
                self._landmarker = None
