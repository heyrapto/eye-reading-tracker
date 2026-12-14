"""Normalized eye and facial pose features extracted from vision adapters."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EyeFeatures:
    """Normalized, backend-agnostic eye and head pose features for gaze estimation."""

    timestamp: float
    face_detected: bool
    face_count: int
    face_confidence: float
    left_iris_rel_x: float
    left_iris_rel_y: float
    right_iris_rel_x: float
    right_iris_rel_y: float
    left_ear: float
    right_ear: float
    blink_detected: bool
    head_yaw: float
    head_pitch: float
    head_roll: float
    head_center_x: float
    head_center_y: float
    head_scale: float
    eye_visibility: float
    lighting_score: float = 1.0

    @property
    def mean_iris_rel_x(self) -> float:
        """Average horizontal iris offset across both eyes."""
        return 0.5 * (self.left_iris_rel_x + self.right_iris_rel_x)

    @property
    def mean_iris_rel_y(self) -> float:
        """Average vertical iris offset across both eyes."""
        return 0.5 * (self.left_iris_rel_y + self.right_iris_rel_y)

    @property
    def mean_ear(self) -> float:
        """Average Eye Aspect Ratio across both eyes."""
        return 0.5 * (self.left_ear + self.right_ear)

    def is_usable(self, *, min_confidence: float = 0.4, min_visibility: float = 0.4) -> bool:
        """Return True when features are valid for calibration or gaze estimation."""
        return (
            self.face_detected
            and self.face_count == 1
            and not self.blink_detected
            and self.face_confidence >= min_confidence
            and self.eye_visibility >= min_visibility
        )

    def feature_vector(self) -> tuple[float, ...]:
        """Return the ordered numeric feature vector used by gaze regression models."""
        return (
            self.left_iris_rel_x,
            self.left_iris_rel_y,
            self.right_iris_rel_x,
            self.right_iris_rel_y,
            self.mean_iris_rel_x,
            self.mean_iris_rel_y,
            self.head_yaw,
            self.head_pitch,
            self.head_roll,
            self.head_center_x,
            self.head_center_y,
            self.head_scale,
        )
