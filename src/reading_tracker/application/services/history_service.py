"""History listing, deletion, and user-settings application service."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from reading_tracker.domain.entities import ReadingDocument, ReadingSession
    from reading_tracker.domain.interfaces import (
        AppSettingsRecord,
        CalibrationRepository,
        DocumentRepository,
        SessionRepository,
        SettingsRepository,
    )


@dataclass(frozen=True, slots=True)
class SessionHistoryEntry:
    """Combined session and document metadata entry for UI history tables."""

    session: ReadingSession
    document: ReadingDocument | None


class HistoryAndSettingsService:
    """Manages persisted reading history, user privacy deletion, and preferences."""

    def __init__(
        self,
        *,
        document_repo: DocumentRepository,
        session_repo: SessionRepository,
        calibration_repo: CalibrationRepository,
        settings_repo: SettingsRepository,
    ) -> None:
        self._doc_repo = document_repo
        self._session_repo = session_repo
        self._cal_repo = calibration_repo
        self._settings_repo = settings_repo

    def list_recent_history(self, *, limit: int = 30) -> Sequence[SessionHistoryEntry]:
        sessions = self._session_repo.list_sessions(limit=limit)
        entries: list[SessionHistoryEntry] = []
        for sess in sessions:
            doc = self._doc_repo.get_by_id(sess.document_id)
            entries.append(SessionHistoryEntry(session=sess, document=doc))
        return entries

    def delete_session(self, session_id: str) -> bool:
        return self._session_repo.delete_session(session_id)

    def clear_all_history(self) -> int:
        return self._session_repo.delete_all_history()

    def clear_calibrations(self) -> int:
        return self._cal_repo.delete_all()

    def load_settings(self) -> AppSettingsRecord:
        return self._settings_repo.load()

    def save_settings(self, settings: AppSettingsRecord) -> None:
        self._settings_repo.save(settings)
