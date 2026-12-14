"""Facial landmark and eye-feature extraction protocol."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from reading_tracker.domain.interfaces.camera import CameraFrame
    from reading_tracker.domain.value_objects import EyeFeatures


class FaceLandmarkerProvider(Protocol):
    """Protocol for extracting normalized EyeFeatures from a camera frame."""

    @property
    def feature_extraction_version(self) -> str:
        """Version identifier for the normalized feature schema."""
        ...

    def initialize(self) -> None:
        """Load underlying models and initialize runtime resources."""
        ...

    def process_frame(self, frame: CameraFrame) -> EyeFeatures:
        """Detect facial/eye landmarks and return normalized EyeFeatures."""
        ...

    def close(self) -> None:
        """Release model runtime resources cleanly."""
        ...
