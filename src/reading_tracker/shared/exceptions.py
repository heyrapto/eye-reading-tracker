"""Explicit domain and infrastructure exception hierarchy."""

from __future__ import annotations


class ReadingTrackerError(Exception):
    """Base exception for all Reading Tracker errors."""

    def __init__(self, message: str, *, code: str = "internal_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class ConfigurationError(ReadingTrackerError):
    """Raised when configuration or paths are invalid."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="configuration_error")


class CameraError(ReadingTrackerError):
    """Base error for camera acquisition issues."""

    def __init__(self, message: str, *, code: str = "camera_error") -> None:
        super().__init__(message, code=code)


class CameraPermissionError(CameraError):
    """Raised when webcam permission is denied by the OS."""

    def __init__(self, message: str = "Webcam permission was denied.") -> None:
        super().__init__(message, code="camera_permission_denied")


class CameraUnavailableError(CameraError):
    """Raised when no camera device can be opened or it disconnects."""

    def __init__(self, message: str = "Webcam device is unavailable.") -> None:
        super().__init__(message, code="camera_unavailable")


class VisionModelError(ReadingTrackerError):
    """Raised when the facial landmark model is missing or fails to initialize."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="vision_model_error")


class CalibrationError(ReadingTrackerError):
    """Raised when calibration cannot be fitted, validated, or applied."""

    def __init__(self, message: str, *, code: str = "calibration_error") -> None:
        super().__init__(message, code=code)


class CalibrationInvalidatedError(CalibrationError):
    """Raised when an existing calibration profile is incompatible with current state."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="calibration_invalidated")


class ValidationError(ReadingTrackerError):
    """Raised for invalid domain inputs or state transitions."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="validation_error")


class NotFoundError(ReadingTrackerError):
    """Raised when a requested document, session, or calibration does not exist."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="not_found")


class AuthenticationError(ReadingTrackerError):
    """Raised when local API authentication or origin validation fails."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="authentication_error")


class PersistenceError(ReadingTrackerError):
    """Raised when database persistence fails."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="persistence_error")
