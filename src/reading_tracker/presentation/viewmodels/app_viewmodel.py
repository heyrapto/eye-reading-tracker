"""Qt ViewModel bridging application services and PySide6 views via signals and slots."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer, Signal

from reading_tracker.domain.enums import CameraState, SessionStatus

if TYPE_CHECKING:
    from reading_tracker.application.services import (
        CalibrationService,
        HistoryAndSettingsService,
        LiveSessionSnapshot,
        ReadingSessionCoordinator,
    )
    from reading_tracker.domain.entities import ReadingReport
    from reading_tracker.domain.interfaces import AppSettingsRecord
    from reading_tracker.infrastructure.api import TokenAndPairingManager
    from reading_tracker.vision.camera import CameraVisionWorker, VisionFramePacket

logger = logging.getLogger(__name__)


class DesktopAppViewModel(QObject):
    """Reactive Qt ViewModel dispatching snapshots, camera previews, and errors to UI tabs."""

    snapshot_updated = Signal(object)  # LiveSessionSnapshot
    history_updated = Signal(object)  # list[SessionHistoryEntry]
    report_ready = Signal(object)  # ReadingReport
    preview_packet_ready = Signal(object)  # VisionFramePacket
    error_occurred = Signal(str)
    pairing_code_changed = Signal(str)

    def __init__(
        self,
        *,
        coordinator: ReadingSessionCoordinator,
        calibration_service: CalibrationService,
        history_service: HistoryAndSettingsService,
        camera_worker: CameraVisionWorker,
        auth_manager: TokenAndPairingManager,
        api_base_url: str,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._coordinator = coordinator
        self._calibration_service = calibration_service
        self._history_service = history_service
        self._camera_worker = camera_worker
        self._auth_manager = auth_manager
        self._api_base_url = api_base_url

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(150)
        self._poll_timer.timeout.connect(self.refresh_state)

    @property
    def api_base_url(self) -> str:
        return self._api_base_url

    @property
    def pairing_code(self) -> str:
        return self._auth_manager.pairing_code

    def start_polling(self) -> None:
        self.refresh_state()
        self.refresh_history()
        self._poll_timer.start()

    def stop_polling(self) -> None:
        self._poll_timer.stop()

    def refresh_state(self) -> None:
        snap: LiveSessionSnapshot = self._coordinator.snapshot()
        self.snapshot_updated.emit(snap)
        pkt: VisionFramePacket | None = self._camera_worker.latest_packet
        if pkt is not None:
            self.preview_packet_ready.emit(pkt)

    def refresh_history(self) -> None:
        entries = list(self._history_service.list_recent_history(limit=30))
        self.history_updated.emit(entries)

    def rotate_pairing_code(self) -> None:
        code = self._auth_manager.rotate_pairing_code()
        self.pairing_code_changed.emit(code)

    def toggle_camera(self) -> None:
        if self._camera_worker.is_running:
            self._camera_worker.stop()
            self._coordinator.on_camera_state_changed(CameraState.STOPPED, None)
        else:
            try:
                self._camera_worker.start()
            except Exception as exc:
                self.error_occurred.emit(str(exc))
        self.refresh_state()

    def set_preview_enabled(self, enabled: bool) -> None:
        self._camera_worker.set_preview_enabled(enabled)

    def start_reading_session(self) -> None:
        try:
            self._coordinator.start_session()
            self.refresh_state()
        except Exception as exc:
            self.error_occurred.emit(str(exc))

    def toggle_pause_session(self) -> None:
        snap = self._coordinator.snapshot()
        if snap.session is None:
            return
        try:
            if snap.session.status == SessionStatus.ACTIVE:
                self._coordinator.pause_session(snap.session.id)
            elif snap.session.status == SessionStatus.PAUSED:
                self._coordinator.resume_session(snap.session.id)
            self.refresh_state()
        except Exception as exc:
            self.error_occurred.emit(str(exc))

    def stop_reading_session(self) -> None:
        snap = self._coordinator.snapshot()
        if snap.session is None:
            return
        try:
            report = self._coordinator.stop_session(snap.session.id, abort=False)
            self.report_ready.emit(report)
            self.refresh_state()
            self.refresh_history()
        except Exception as exc:
            self.error_occurred.emit(str(exc))

    def open_session_report(self, session_id: str) -> None:
        try:
            report: ReadingReport = self._coordinator.get_report(session_id)
            self.report_ready.emit(report)
        except Exception as exc:
            self.error_occurred.emit(str(exc))

    def delete_session(self, session_id: str) -> None:
        self._history_service.delete_session(session_id)
        self.refresh_history()

    def clear_all_history(self) -> None:
        self._history_service.clear_all_history()
        self.refresh_history()

    def clear_calibrations(self) -> None:
        self._history_service.clear_calibrations()
        self._calibration_service.cancel_calibration()
        self.refresh_state()

    def load_settings(self) -> AppSettingsRecord:
        return self._history_service.load_settings()

    def save_settings(self, record: AppSettingsRecord) -> None:
        self._history_service.save_settings(record)
        self._camera_worker.set_preview_enabled(record.show_camera_preview)
        self.refresh_state()
