"""Domain interface protocols."""

from reading_tracker.domain.interfaces.camera import CameraFrame, CameraSource
from reading_tracker.domain.interfaces.content_provider import (
    BrowserContentProvider,
    ContentProvider,
    PDFContentProvider,
    ScreenContentProvider,
)
from reading_tracker.domain.interfaces.gaze import GazeEstimator, GazeProvider
from reading_tracker.domain.interfaces.repositories import (
    AppSettingsRecord,
    CalibrationRepository,
    DocumentRepository,
    ReadingReportExporter,
    SessionRepository,
    SettingsRepository,
)
from reading_tracker.domain.interfaces.vision import FaceLandmarkerProvider

__all__ = [
    "AppSettingsRecord",
    "BrowserContentProvider",
    "CalibrationRepository",
    "CameraFrame",
    "CameraSource",
    "ContentProvider",
    "DocumentRepository",
    "FaceLandmarkerProvider",
    "GazeEstimator",
    "GazeProvider",
    "PDFContentProvider",
    "ReadingReportExporter",
    "ScreenContentProvider",
    "SessionRepository",
    "SettingsRepository",
]
