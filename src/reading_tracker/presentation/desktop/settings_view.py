"""Settings and Privacy control view."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from reading_tracker.domain.interfaces import AppSettingsRecord

if TYPE_CHECKING:
    from reading_tracker.presentation.viewmodels.app_viewmodel import DesktopAppViewModel


class SettingsView(QWidget):
    """User preferences and explicit privacy data deletion controls."""

    def __init__(self, vm: DesktopAppViewModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._vm = vm
        settings = vm.load_settings()

        root = QVBoxLayout(self)
        root.setSpacing(14)

        form = QFormLayout()
        self._wpm_spin = QDoubleSpinBox()
        self._wpm_spin.setRange(60.0, 800.0)
        self._wpm_spin.setValue(settings.preferred_reading_speed_wpm)
        self._wpm_spin.setSuffix(" WPM")

        self._cam_idx_spin = QSpinBox()
        self._cam_idx_spin.setRange(0, 8)
        self._cam_idx_spin.setValue(settings.camera_index)

        self._fps_spin = QSpinBox()
        self._fps_spin.setRange(5, 30)
        self._fps_spin.setValue(settings.camera_fps)

        self._retain_text_chk = QCheckBox("Retain extracted article text locally (off by default)")
        self._retain_text_chk.setChecked(settings.retain_article_text)

        self._preview_chk = QCheckBox("Show camera preview during calibration")
        self._preview_chk.setChecked(settings.show_camera_preview)

        form.addRow("Default Reading Speed:", self._wpm_spin)
        form.addRow("Camera Device Index:", self._cam_idx_spin)
        form.addRow("Target Processing FPS:", self._fps_spin)
        form.addRow("Privacy:", self._retain_text_chk)
        form.addRow("Calibration Preview:", self._preview_chk)
        root.addLayout(form)

        save_btn = QPushButton("Save Preferences")
        save_btn.clicked.connect(self._save)

        clear_hist_btn = QPushButton("Delete All Reading History")
        clear_hist_btn.setStyleSheet("background: #7f1d1d; color: #fca5a5; padding: 8px 14px;")
        clear_hist_btn.clicked.connect(self._confirm_clear_history)

        btn_row = QHBoxLayout()
        btn_row.addWidget(save_btn)
        btn_row.addWidget(clear_hist_btn)
        btn_row.addStretch(1)
        root.addLayout(btn_row)

        note = QLabel(
            "Privacy guarantee: All computer vision and calibration run 100% locally. "
            "Raw webcam frames are never written to disk or sent over the network."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #94a3b8; font-size: 12px;")
        root.addWidget(note)
        root.addStretch(1)

    def _save(self) -> None:
        current = self._vm.load_settings()
        updated = AppSettingsRecord(
            preferred_reading_speed_wpm=self._wpm_spin.value(),
            camera_index=self._cam_idx_spin.value(),
            camera_fps=self._fps_spin.value(),
            calibration_point_duration_sec=current.calibration_point_duration_sec,
            min_calibration_confidence=current.min_calibration_confidence,
            retain_article_text=self._retain_text_chk.isChecked(),
            enable_debug_traces=current.enable_debug_traces,
            show_camera_preview=self._preview_chk.isChecked(),
        )
        self._vm.save_settings(updated)

    def _confirm_clear_history(self) -> None:
        reply = QMessageBox.question(
            self,
            "Delete Reading History",
            "Delete all stored reading sessions and article metadata?",
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._vm.clear_all_history()
