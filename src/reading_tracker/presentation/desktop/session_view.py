"""Active Reading Session view with unobtrusive companion metrics and controls."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from reading_tracker.domain.enums import SessionStatus, TrackingStatus
from reading_tracker.presentation.components.widgets import MetricTile, StatusPill, format_duration

if TYPE_CHECKING:
    from reading_tracker.application.services import LiveSessionSnapshot
    from reading_tracker.presentation.viewmodels.app_viewmodel import DesktopAppViewModel


class ActiveSessionView(QWidget):
    """Compact, unobtrusive session progress monitor and Pause/Resume/Stop controls."""

    def __init__(self, vm: DesktopAppViewModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._vm = vm
        root = QVBoxLayout(self)
        root.setSpacing(12)

        header = QHBoxLayout()
        self._article_lbl = QLabel("No active reading session")
        self._article_lbl.setWordWrap(True)
        self._article_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #f8fafc;")
        self._status_pill = StatusPill("Idle", self)
        header.addWidget(self._article_lbl, stretch=1)
        header.addWidget(self._status_pill)
        root.addLayout(header)

        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setFormat("Estimated Coverage: %p%")
        root.addWidget(self._progress_bar)

        row1 = QHBoxLayout()
        self._tile_elapsed = MetricTile("Elapsed Time", "0:00")
        self._tile_active = MetricTile("Active Reading Time", "0:00")
        self._tile_para = MetricTile("Current Paragraph", "—")
        row1.addWidget(self._tile_elapsed)
        row1.addWidget(self._tile_active)
        row1.addWidget(self._tile_para)
        root.addLayout(row1)

        row2 = QHBoxLayout()
        self._tile_speed = MetricTile("Estimated Speed", "—")
        self._tile_quality = MetricTile("Tracking Quality", "—")
        self._tile_words = MetricTile("Words / Lines Covered", "0 / 0")
        row2.addWidget(self._tile_speed)
        row2.addWidget(self._tile_quality)
        row2.addWidget(self._tile_words)
        root.addLayout(row2)

        ctrl = QHBoxLayout()
        self._pause_btn = QPushButton("Pause")
        self._pause_btn.setEnabled(False)
        self._pause_btn.clicked.connect(vm.toggle_pause_session)
        self._stop_btn = QPushButton("Stop Session & Generate Report")
        self._stop_btn.setEnabled(False)
        self._stop_btn.setStyleSheet(
            "QPushButton { background: #ef4444; color: #ffffff; font-weight: 700; "
            "padding: 9px 16px; border-radius: 6px; }"
            "QPushButton:disabled { background: #334155; color: #64748b; }"
        )
        self._stop_btn.clicked.connect(vm.stop_reading_session)
        ctrl.addWidget(self._pause_btn)
        ctrl.addWidget(self._stop_btn)
        ctrl.addStretch(1)
        root.addLayout(ctrl)
        root.addStretch(1)

        vm.snapshot_updated.connect(self.update_snapshot)

    def update_snapshot(self, snap: LiveSessionSnapshot) -> None:
        sess = snap.session
        doc = snap.document
        prog = snap.progress

        if sess is None or sess.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
            self._article_lbl.setText(
                doc.title if doc else "Start a session from the Article tab or Chrome popup."
            )
            self._status_pill.set_state("Inactive", tone="muted")
            self._progress_bar.setValue(0)
            self._pause_btn.setEnabled(False)
            self._stop_btn.setEnabled(False)
            return

        self._article_lbl.setText(doc.title if doc else sess.document_id)
        pct = round(sess.estimated_coverage * 100.0)
        self._progress_bar.setValue(pct)
        self._tile_elapsed.set_value(format_duration(sess.total_duration))
        self._tile_active.set_value(format_duration(sess.active_duration))
        self._tile_speed.set_value(f"{sess.current_reading_speed:.0f} WPM")
        self._tile_quality.set_value(sess.tracking_quality.value.title())

        if prog is not None:
            p_cur = (
                f"Paragraph {prog.current_paragraph_index + 1} / {prog.total_paragraphs}"
                if prog.current_paragraph_index is not None
                else f"— / {prog.total_paragraphs}"
            )
            self._tile_para.set_value(p_cur)
            self._tile_words.set_value(
                f"{len(prog.covered_words)} words • {len(prog.covered_lines)} lines"
            )

        tone = {
            TrackingStatus.LOOKING_AT_ARTICLE: "ok",
            TrackingStatus.LOOKING_OUTSIDE_ARTICLE: "warn",
            TrackingStatus.PAUSED: "info",
            TrackingStatus.UNCALIBRATED: "warn",
        }.get(snap.tracking_status, "danger")
        self._status_pill.set_state(snap.tracking_status.value.replace("_", " ").title(), tone=tone)

        self._pause_btn.setEnabled(True)
        self._pause_btn.setText("Resume" if sess.status == SessionStatus.PAUSED else "Pause")
        self._stop_btn.setEnabled(True)
