"""Article Detected screen showing pre-reading analysis and session launch."""

from __future__ import annotations

from typing import TYPE_CHECKING
from urllib.parse import urlparse

from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from reading_tracker.domain.enums import SessionStatus
from reading_tracker.presentation.components.widgets import MetricTile, format_duration

if TYPE_CHECKING:
    from reading_tracker.application.services import LiveSessionSnapshot
    from reading_tracker.presentation.viewmodels.app_viewmodel import DesktopAppViewModel


class ArticleDetectedView(QWidget):
    """Displays detected Chrome article statistics and Start Reading action."""

    def __init__(self, vm: DesktopAppViewModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._vm = vm
        root = QVBoxLayout(self)
        root.setSpacing(14)

        card = QFrame()
        card.setStyleSheet(
            "QFrame { background: #1e293b; border: 1px solid #334155; border-radius: 8px; }"
        )
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(8)

        self._title_lbl = QLabel("No article detected yet")
        self._title_lbl.setWordWrap(True)
        self._title_lbl.setStyleSheet(
            "font-size: 18px; font-weight: 700; color: #f8fafc; border: none;"
        )

        self._site_lbl = QLabel(
            "Open an article in Google Chrome and click the Reading Tracker extension icon to detect it."
        )
        self._site_lbl.setWordWrap(True)
        self._site_lbl.setStyleSheet("color: #94a3b8; font-size: 13px; border: none;")

        card_layout.addWidget(self._title_lbl)
        card_layout.addWidget(self._site_lbl)
        root.addWidget(card)

        row1 = QHBoxLayout()
        self._tile_words = MetricTile("Word Count", "0")
        self._tile_est = MetricTile("Estimated Duration", "0:00")
        self._tile_speed = MetricTile("Reading Speed Used", "200 WPM")
        row1.addWidget(self._tile_words)
        row1.addWidget(self._tile_est)
        row1.addWidget(self._tile_speed)
        root.addLayout(row1)

        row2 = QHBoxLayout()
        self._tile_paras = MetricTile("Paragraphs", "0")
        self._tile_sents = MetricTile("Sentences", "0")
        self._tile_avg_len = MetricTile("Avg Sentence Length", "—")
        row2.addWidget(self._tile_paras)
        row2.addWidget(self._tile_sents)
        row2.addWidget(self._tile_avg_len)
        root.addLayout(row2)

        btn_row = QHBoxLayout()
        self._start_btn = QPushButton("Start Reading Session")
        self._start_btn.setEnabled(False)
        self._start_btn.setStyleSheet(
            "QPushButton { background: #38bdf8; color: #0f172a; font-weight: 700; "
            "padding: 10px 18px; border-radius: 6px; }"
            "QPushButton:disabled { background: #334155; color: #64748b; }"
        )
        self._start_btn.clicked.connect(vm.start_reading_session)
        btn_row.addWidget(self._start_btn)
        btn_row.addStretch(1)
        root.addLayout(btn_row)
        root.addStretch(1)

        vm.snapshot_updated.connect(self.update_snapshot)

    def update_snapshot(self, snap: LiveSessionSnapshot) -> None:
        doc = snap.document
        if doc is None:
            self._title_lbl.setText("No article detected yet")
            self._site_lbl.setText(
                "Open an article in Google Chrome and click the Reading Tracker extension icon."
            )
            self._tile_words.set_value("0")
            self._tile_est.set_value("0:00")
            self._tile_paras.set_value("0")
            self._tile_sents.set_value("0")
            self._tile_avg_len.set_value("—")
            self._start_btn.setEnabled(False)
            return

        host = urlparse(doc.url).netloc or doc.url
        self._title_lbl.setText(doc.title)
        self._site_lbl.setText(f"Website: {host}  •  {doc.url}")
        self._tile_words.set_value(f"{doc.word_count:,}")
        self._tile_est.set_value(format_duration(doc.estimated_reading_seconds))
        self._tile_speed.set_value(f"{doc.reading_speed_wpm:.0f} WPM")
        self._tile_paras.set_value(str(doc.paragraph_count))
        self._tile_sents.set_value(str(doc.sentence_count))
        self._tile_avg_len.set_value(f"{doc.average_sentence_length:.1f} words")

        session_running = snap.session is not None and snap.session.status in {
            SessionStatus.ACTIVE,
            SessionStatus.PAUSED,
        }
        self._start_btn.setEnabled(not session_running)
        self._start_btn.setText(
            "Session Already Active" if session_running else "Start Reading Session"
        )
