"""Main PySide6 desktop window uniting all required Reading Tracker screens."""

from __future__ import annotations

from typing import TYPE_CHECKING, override

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from reading_tracker.domain.enums import SessionStatus
from reading_tracker.presentation.desktop.article_view import ArticleDetectedView
from reading_tracker.presentation.desktop.calibration_view import CalibrationView
from reading_tracker.presentation.desktop.dashboard_view import DashboardView
from reading_tracker.presentation.desktop.report_view import ReportView
from reading_tracker.presentation.desktop.session_view import ActiveSessionView
from reading_tracker.presentation.desktop.settings_view import SettingsView

if TYPE_CHECKING:
    from PySide6.QtGui import QCloseEvent

    from reading_tracker.application.services import LiveSessionSnapshot
    from reading_tracker.presentation.viewmodels.app_viewmodel import DesktopAppViewModel


class MainWindow(QMainWindow):
    """Primary desktop companion window with compact mode and safe shutdown."""

    def __init__(
        self,
        vm: DesktopAppViewModel,
        *,
        on_shutdown: object | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._vm = vm
        self._on_shutdown = on_shutdown
        self._compact_mode = False

        self.setWindowTitle("Reading Tracker")
        self.resize(920, 640)
        self.setStyleSheet(
            "QMainWindow { background: #0f172a; color: #f8fafc; }"
            "QTabWidget::pane { border: 1px solid #334155; background: #0f172a; }"
            "QTabBar::tab { background: #1e293b; color: #94a3b8; padding: 8px 14px; }"
            "QTabBar::tab:selected { background: #334155; color: #f8fafc; font-weight: 700; }"
            "QPushButton { background: #334155; color: #f8fafc; border-radius: 6px; padding: 7px 12px; }"
            "QTableWidget { background: #1e293b; color: #f8fafc; gridline-color: #334155; }"
            "QHeaderView::section { background: #0f172a; color: #94a3b8; padding: 6px; border: none; }"
        )

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(12, 12, 12, 12)

        top_bar = QHBoxLayout()
        header_lbl = QLabel("Reading Tracker Companion")
        header_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #f8fafc;")
        self._compact_btn = QPushButton("Compact Mode")
        self._compact_btn.setCheckable(True)
        self._compact_btn.toggled.connect(self._toggle_compact_mode)
        top_bar.addWidget(header_lbl)
        top_bar.addStretch(1)
        top_bar.addWidget(self._compact_btn)
        layout.addLayout(top_bar)

        self._tabs = QTabWidget()
        self._dashboard = DashboardView(vm)
        self._article_view = ArticleDetectedView(vm)
        self._calibration_view = CalibrationView(vm)
        self._session_view = ActiveSessionView(vm)
        self._report_view = ReportView(vm)
        self._settings_view = SettingsView(vm)

        self._tabs.addTab(self._dashboard, "Dashboard")
        self._tabs.addTab(self._article_view, "Article Detected")
        self._tabs.addTab(self._calibration_view, "Calibration")
        self._tabs.addTab(self._session_view, "Active Session")
        self._tabs.addTab(self._report_view, "Session Report")
        self._tabs.addTab(self._settings_view, "Settings & Privacy")

        layout.addWidget(self._tabs)
        self.setCentralWidget(central)

        vm.report_ready.connect(lambda _rep: self._tabs.setCurrentWidget(self._report_view))
        vm.error_occurred.connect(self._show_error)
        vm.snapshot_updated.connect(self._auto_switch_on_session)
        self._last_session_status: SessionStatus | None = None

    def _auto_switch_on_session(self, snap: LiveSessionSnapshot) -> None:
        status = snap.session.status if snap.session else None
        if status == SessionStatus.ACTIVE and self._last_session_status != SessionStatus.ACTIVE:
            self._tabs.setCurrentWidget(self._session_view)
        self._last_session_status = status

    def _toggle_compact_mode(self, compact: bool) -> None:
        self._compact_mode = compact
        if compact:
            self._tabs.setCurrentWidget(self._session_view)
            self.resize(440, 340)
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
            self.show()
        else:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, False)
            self.resize(920, 640)
            self.show()

    def _show_error(self, message: str) -> None:
        QMessageBox.warning(self, "Reading Tracker", message)

    @override
    def closeEvent(self, event: QCloseEvent) -> None:
        self._vm.stop_polling()
        if callable(self._on_shutdown):
            self._on_shutdown()
        super().closeEvent(event)
