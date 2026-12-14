"""Session Report and History breakdown view."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from reading_tracker.presentation.components.widgets import MetricTile, format_duration
from reading_tracker.reading.reporting import JsonReportExporter

if TYPE_CHECKING:
    from reading_tracker.domain.entities import ReadingReport
    from reading_tracker.presentation.viewmodels.app_viewmodel import DesktopAppViewModel


class ReportView(QWidget):
    """Displays complete end-of-session reading coverage, skips, revisits, and reliability."""

    def __init__(self, vm: DesktopAppViewModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._vm = vm
        self._current_report: ReadingReport | None = None

        root = QVBoxLayout(self)
        root.setSpacing(12)

        top = QHBoxLayout()
        self._title_lbl = QLabel("No session report loaded yet")
        self._title_lbl.setWordWrap(True)
        self._title_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #f8fafc;")
        self._export_btn = QPushButton("Export JSON")
        self._export_btn.setEnabled(False)
        self._export_btn.clicked.connect(self._export_json)
        top.addWidget(self._title_lbl, stretch=1)
        top.addWidget(self._export_btn)
        root.addLayout(top)

        row1 = QHBoxLayout()
        self._tile_cov = MetricTile("Estimated Coverage", "—")
        self._tile_words = MetricTile("Words Covered", "—")
        self._tile_lines = MetricTile("Lines / Paragraphs", "—")
        self._tile_wpm = MetricTile("Estimated Speed", "—")
        for tile in (self._tile_cov, self._tile_words, self._tile_lines, self._tile_wpm):
            row1.addWidget(tile)
        root.addLayout(row1)

        row2 = QHBoxLayout()
        self._tile_dur = MetricTile("Total / Active Duration", "—")
        self._tile_skips = MetricTile("Potentially Skipped", "—")
        self._tile_revisits = MetricTile("Revisited Sections", "—")
        self._tile_qual = MetricTile("Tracking / Calibration", "—")
        for tile in (self._tile_dur, self._tile_skips, self._tile_revisits, self._tile_qual):
            row2.addWidget(tile)
        root.addLayout(row2)

        self._disclaimer_lbl = QLabel(
            "Note: Estimated coverage reflects visual attention from calibrated gaze samples "
            "and is not a verified measure of reading comprehension."
        )
        self._disclaimer_lbl.setWordWrap(True)
        self._disclaimer_lbl.setStyleSheet("color: #94a3b8; font-size: 12px;")
        root.addWidget(self._disclaimer_lbl)

        self._para_table = QTableWidget(0, 4)
        self._para_table.setHorizontalHeaderLabels(
            ["Paragraph", "Coverage Status", "Coverage %", "Revisits"]
        )
        self._para_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        root.addWidget(self._para_table, stretch=1)

        vm.report_ready.connect(self.display_report)

    def display_report(self, report: ReadingReport) -> None:
        self._current_report = report
        self._export_btn.setEnabled(True)
        self._title_lbl.setText(f"{report.article_title}  ({report.article_url})")
        self._tile_cov.set_value(f"{report.estimated_word_coverage_ratio * 100:.0f}%")
        self._tile_words.set_value(
            f"{report.estimated_word_coverage_count:,} / {report.total_words:,}"
        )
        self._tile_lines.set_value(
            f"{report.covered_lines_count} lines • {report.covered_paragraphs_count} / {report.total_paragraphs} paras"
        )
        self._tile_wpm.set_value(f"{report.estimated_reading_speed_wpm:.0f} WPM")
        self._tile_dur.set_value(
            f"{format_duration(report.actual_session_duration_seconds)} total / "
            f"{format_duration(report.active_reading_duration_seconds)} active"
        )
        skips = (
            ", ".join(f"P{p + 1}" for p in report.potentially_skipped_paragraphs)
            if report.potentially_skipped_paragraphs
            else "None"
        )
        revisits = (
            ", ".join(f"P{p + 1}" for p in report.revisited_paragraphs)
            if report.revisited_paragraphs
            else "None"
        )
        self._tile_skips.set_value(skips)
        self._tile_revisits.set_value(f"{revisits} ({report.revisit_event_count} events)")
        self._tile_qual.set_value(
            f"{report.tracking_quality.value.title()} / {report.calibration_quality.value.title()}"
        )
        self._disclaimer_lbl.setText(report.disclaimer)

        self._para_table.setRowCount(len(report.paragraph_summaries))
        for idx, ps in enumerate(report.paragraph_summaries):
            self._para_table.setItem(
                idx, 0, QTableWidgetItem(f"Paragraph {ps.paragraph_index + 1}")
            )
            self._para_table.setItem(
                idx, 1, QTableWidgetItem(ps.status.value.replace("_", " ").title())
            )
            self._para_table.setItem(idx, 2, QTableWidgetItem(f"{ps.coverage_percentage:.1f}%"))
            self._para_table.setItem(idx, 3, QTableWidgetItem(str(ps.revisit_count)))

    def _export_json(self) -> None:
        if self._current_report is None:
            return
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            "Export Reading Report",
            f"reading-report-{self._current_report.session_id}.json",
            "JSON Files (*.json)",
        )
        if not path_str:
            return
        Path(path_str).write_text(
            JsonReportExporter().export(self._current_report), encoding="utf-8"
        )
