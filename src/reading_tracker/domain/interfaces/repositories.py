"""Persistence repository protocols and report exporter interface."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence

    from reading_tracker.domain.entities import (
        ParagraphProgressState,
        ReadingDocument,
        ReadingReport,
        ReadingSession,
    )
    from reading_tracker.domain.value_objects import CalibrationProfile


@dataclass(slots=True)
class AppSettingsRecord:
    """Persisted user preferences stored in the settings repository."""

    preferred_reading_speed_wpm: float = 200.0
    camera_index: int = 0
    camera_fps: int = 15
    calibration_point_duration_sec: float = 1.4
    min_calibration_confidence: float = 0.50
    retain_article_text: bool = False
    enable_debug_traces: bool = False
    show_camera_preview: bool = False


class DocumentRepository(Protocol):
    """Persistence contract for ReadingDocument metadata."""

    def save(self, document: ReadingDocument, *, persist_text: bool = False) -> None: ...

    def get_by_id(self, document_id: str) -> ReadingDocument | None: ...

    def get_by_content_hash(self, content_hash: str) -> ReadingDocument | None: ...

    def list_recent(self, *, limit: int = 20) -> Sequence[ReadingDocument]: ...


class SessionRepository(Protocol):
    """Persistence contract for reading sessions and paragraph progress."""

    def save_session(self, session: ReadingSession) -> None: ...

    def get_session(self, session_id: str) -> ReadingSession | None: ...

    def list_sessions(self, *, limit: int = 50) -> Sequence[ReadingSession]: ...

    def save_paragraph_progress(
        self, session_id: str, states: Sequence[ParagraphProgressState]
    ) -> None: ...

    def get_paragraph_progress(self, session_id: str) -> Sequence[ParagraphProgressState]: ...

    def delete_session(self, session_id: str) -> bool: ...

    def delete_all_history(self) -> int: ...


class CalibrationRepository(Protocol):
    """Persistence contract for versioned calibration profiles."""

    def save(self, profile: CalibrationProfile) -> None: ...

    def get_latest(self) -> CalibrationProfile | None: ...

    def get_by_id(self, calibration_id: str) -> CalibrationProfile | None: ...

    def delete_all(self) -> int: ...


class SettingsRepository(Protocol):
    """Persistence contract for user preferences."""

    def load(self) -> AppSettingsRecord: ...

    def save(self, settings: AppSettingsRecord) -> None: ...


class ReadingReportExporter(Protocol):
    """Interface for exporting ReadingReport instances (JSON, Markdown, CSV, etc.)."""

    @property
    def format_name(self) -> str: ...

    def export(self, report: ReadingReport) -> str: ...
