"""Dashboard view: connection pairing, camera consent toggle, statistics, and recent sessions."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from reading_tracker.domain.enums import CameraState
from reading_tracker.presentation.components.widgets import MetricTile, StatusPill, format_duration

if TYPE_CHECKING:
    from reading_tracker.application.services import LiveSessionSnapshot, SessionHistoryEntry
    from reading_tracker.presentation.viewmodels.app_viewmodel import DesktopAppViewModel


class DashboardView(QWidget):
    """Home overview with pairing info, explicit webcam control, and reading history."""

    def __init__(self, vm: DesktopAppViewModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._vm = vm
        self._history_entries: list[SessionHistoryEntry] = []

        root = QVBoxLayout(self)
        root.setSpacing(14)

        # Connection & Privacy Banner
        conn_card = QFrame()
        conn_card.setStyleSheet(
            "QFrame { background: #1e293b; border: 1px solid #334155; border-radius: 8px; }"
        )
        conn_layout = QHBoxLayout(conn_card)
        conn_layout.setContentsMargins(14, 12, 14, 12)

        info_col = QVBoxLayout()
        title = QLabel("Chrome Extension & Local API")
        title.setStyleSheet("font-size: 14px; font-weight: 700; color: #f8fafc; border: none;")
        self._pair_lbl = QLabel(
            f"Loopback API: {vm.api_base_url}  |  Pairing Code: {vm.pairing_code}"
        )
        self._pair_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px; border: none;")
        self._pair_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        info_col.addWidget(title)
        info_col.addWidget(self._pair_lbl)

        self._ext_pill = StatusPill("Extension Offline", self)
        rotate_btn = QPushButton("New Pairing Code")
        rotate_btn.clicked.connect(vm.rotate_pairing_code)

        self._cam_btn = QPushButton("Enable Camera")
        self._cam_btn.clicked.connect(vm.toggle_camera)

        conn_layout.addLayout(info_col, stretch=1)
        conn_layout.addWidget(self._ext_pill)
        conn_layout.addWidget(rotate_btn)
        conn_layout.addWidget(self._cam_btn)
        root.addWidget(conn_card)

        # Live Status Tiles
        tiles_row = QHBoxLayout()
        self._tile_camera = MetricTile("Camera Status", "Stopped (Consent Required)")
        self._tile_calibration = MetricTile("Calibration", "Not Calibrated")
        self._tile_activity = MetricTile("Current Activity", "Idle")
        self._tile_speed = MetricTile(
            "Learned Reading Speed", f"{vm.load_settings().preferred_reading_speed_wpm:.0f} WPM"
        )
        for tile in (
            self._tile_camera,
            self._tile_calibration,
            self._tile_activity,
            self._tile_speed,
        ):
            tiles_row.addWidget(tile)
        root.addLayout(tiles_row)

        self._camera_err_lbl = QLabel("")
        self._camera_err_lbl.setStyleSheet("color: #fca5a5; font-size: 12px;")
        self._camera_err_lbl.setVisible(False)
        self._camera_err_lbl.setWordWrap(True)
        root.addWidget(self._camera_err_lbl)

        # Recent Sessions Table
        hist_header = QHBoxLayout()
        hist_lbl = QLabel("Recent Reading Sessions")
        hist_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #f8fafc;")
        self._stats_lbl = QLabel("0 completed sessions")
        self._stats_lbl.setStyleSheet("color: #94a3b8; font-size: 12px;")
        self._open_report_btn = QPushButton("View Selected Report")
        self._open_report_btn.setEnabled(False)
        self._open_report_btn.clicked.connect(self._open_selected_report)
        self._delete_sess_btn = QPushButton("Delete Selected")
        self._delete_sess_btn.setEnabled(False)
        self._delete_sess_btn.clicked.connect(self._delete_selected)

        hist_header.addWidget(hist_lbl)
        hist_header.addWidget(self._stats_lbl)
        hist_header.addStretch(1)
        hist_header.addWidget(self._open_report_btn)
        hist_header.addWidget(self._delete_sess_btn)
        root.addLayout(hist_header)

        self._table = QTableWidget(0, 6)
        self._table.setHorizontalHeaderLabels(
            ["Article", "Status", "Coverage", "Active Time", "Speed", "Quality"]
        )
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.itemSelectionChanged.connect(self._on_selection_changed)
        self._table.doubleClicked.connect(self._open_selected_report)
        root.addWidget(self._table, stretch=1)

        vm.snapshot_updated.connect(self.update_snapshot)
        vm.history_updated.connect(self.update_history)
        vm.pairing_code_changed.connect(self._on_pairing_code_changed)

    def _on_pairing_code_changed(self, code: str) -> None:
        self._pair_lbl.setText(f"Loopback API: {self._vm.api_base_url}  |  Pairing Code: {code}")

    def update_snapshot(self, snap: LiveSessionSnapshot) -> None:
        if snap.extension_connected:
            self._ext_pill.set_state("Extension Connected", tone="ok")
        else:
            self._ext_pill.set_state("Extension Waiting", tone="muted")

        if snap.camera_state == CameraState.RUNNING:
            self._cam_btn.setText("Stop Camera")
            self._tile_camera.set_value("Active (Local Only)", color="#86efac")
        elif snap.camera_state == CameraState.PERMISSION_DENIED:
            self._cam_btn.setText("Retry Camera")
            self._tile_camera.set_value("Permission Denied", color="#fca5a5")
        elif snap.camera_state == CameraState.DISCONNECTED:
            self._cam_btn.setText("Reconnect Camera")
            self._tile_camera.set_value("Disconnected", color="#fca5a5")
        else:
            self._cam_btn.setText("Enable Camera")
            self._tile_camera.set_value("Stopped", color="#cbd5e1")

        if snap.camera_error:
            self._camera_err_lbl.setText(snap.camera_error)
            self._camera_err_lbl.setVisible(True)
        else:
            self._camera_err_lbl.setVisible(False)

        if snap.calibrated and snap.calibration_profile:
            err = snap.calibration_profile.metrics.mean_error_px
            qual = snap.calibration_profile.metrics.quality.value.title()
            self._tile_calibration.set_value(f"{qual} ({err:.0f} px)", color="#86efac")
        else:
            self._tile_calibration.set_value("Uncalibrated", color="#fde68a")

        if snap.session is not None:
            self._tile_activity.set_value(
                f"{snap.session.status.value.title()} ({snap.session.estimated_coverage * 100:.0f}%)"
            )
        elif snap.document is not None:
            self._tile_activity.set_value("Article Ready")
        else:
            self._tile_activity.set_value("Waiting for Article")

        settings = self._vm.load_settings()
        self._tile_speed.set_value(f"{settings.preferred_reading_speed_wpm:.0f} WPM")

    def update_history(self, entries: list[SessionHistoryEntry]) -> None:
        self._history_entries = entries
        self._table.setRowCount(len(entries))
        completed_count = sum(1 for e in entries if e.session.status.value == "completed")
        self._stats_lbl.setText(f"{completed_count} completed / {len(entries)} total sessions")

        for row_idx, entry in enumerate(entries):
            title = entry.document.title if entry.document else entry.session.document_id
            self._table.setItem(row_idx, 0, QTableWidgetItem(title))
            self._table.setItem(row_idx, 1, QTableWidgetItem(entry.session.status.value.title()))
            self._table.setItem(
                row_idx, 2, QTableWidgetItem(f"{entry.session.estimated_coverage * 100:.0f}%")
            )
            self._table.setItem(
                row_idx, 3, QTableWidgetItem(format_duration(entry.session.active_duration))
            )
            self._table.setItem(
                row_idx, 4, QTableWidgetItem(f"{entry.session.current_reading_speed:.0f} WPM")
            )
            self._table.setItem(
                row_idx, 5, QTableWidgetItem(entry.session.tracking_quality.value.title())
            )
        self._on_selection_changed()

    def _on_selection_changed(self) -> None:
        has_sel = len(self._table.selectedItems()) > 0
        self._open_report_btn.setEnabled(has_sel)
        self._delete_sess_btn.setEnabled(has_sel)

    def _open_selected_report(self) -> None:
        row = self._table.currentRow()
        if 0 <= row < len(self._history_entries):
            self._vm.open_session_report(self._history_entries[row].session.id)

    def _delete_selected(self) -> None:
        row = self._table.currentRow()
        if 0 <= row < len(self._history_entries):
            self._vm.delete_session(self._history_entries[row].session.id)
