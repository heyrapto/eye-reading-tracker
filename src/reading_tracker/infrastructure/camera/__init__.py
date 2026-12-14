"""OpenCV camera infrastructure and macOS permission helpers."""

from reading_tracker.infrastructure.camera.opencv_camera import OpenCVCameraSource
from reading_tracker.infrastructure.camera.permissions import (
    CameraAuthStatus,
    get_camera_authorization_status,
    open_macos_camera_privacy_settings,
    request_camera_permission,
)

__all__ = [
    "CameraAuthStatus",
    "OpenCVCameraSource",
    "get_camera_authorization_status",
    "open_macos_camera_privacy_settings",
    "request_camera_permission",
]
