"""Calibration and live visual gaze-debugging view."""

from __future__ import annotations

from typing import TYPE_CHECKING, override

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from reading_tracker.presentation.components.widgets import MetricTile, StatusPill

if TYPE_CHECKING:
    from reading_tracker.application.services import LiveSessionSnapshot
    from reading_tracker.presentation.viewmodels.app_viewmodel import DesktopAppViewModel
    from reading_tracker.vision.camera import VisionFramePacket


class GazePlotWidget(QFrame):
    """Visual gaze-debugging canvas showing calibrated viewport gaze position in real time."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(180)
        self.setStyleSheet(
            "GazePlotWidget { background: #0f172a; border: 1px solid #334155; border-radius: 8px; }"
        )
        self._norm_x: float | None = None
        self._norm_y: float | None = None
        self._valid = False
        self._label = "Uncalibrated"

    def set_gaze(
        self,
        *,
        norm_x: float | None,
        norm_y: float | None,
        valid: bool,
        label: str,
    ) -> None:
        self._norm_x = norm_x
        self._norm_y = norm_y
        self._valid = valid
        self._label = label
        self.update()

    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()

        # Draw 9-point reference grid
        painter.setPen(QPen(QColor("#334155"), 1))
        for nx in (0.10, 0.50, 0.90):
            for ny in (0.12, 0.50, 0.88):
                painter.drawEllipse(int(nx * w) - 4, int(ny * h) - 4, 8, 8)

        painter.setPen(QColor("#94a3b8"))
        painter.drawText(12, 20, self._label)

        if self._norm_x is not None and self._norm_y is not None:
            gx = max(8, min(w - 8, int(self._norm_x * w)))
            gy = max(8, min(h - 8, int(self._norm_y * h)))
            color = QColor("#38bdf8") if self._valid else QColor("#f59e0b")
            painter.setPen(QPen(color, 2))
            painter.setBrush(color)
            painter.drawEllipse(gx - 7, gy - 7, 14, 14)


class CalibrationView(QWidget):
    """Calibration instructions, quality metrics, optional preview, and gaze debugger."""

    def __init__(self, vm: DesktopAppViewModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._vm = vm
        root = QVBoxLayout(self)
        root.setSpacing(12)

        instr = QLabel(
            "9-Point Calibration: Enable your webcam, open an article tab in Chrome, "
            "and click '9-Point Calibration' in the Chrome extension popup to display the targets "
            "over the actual article viewport."
        )
        instr.setWordWrap(True)
        instr.setStyleSheet("color: #cbd5e1; font-size: 13px;")
        root.addWidget(instr)

        # Status & Quality Tiles
        metrics_row = QHBoxLayout()
        self._tile_quality = MetricTile("Calibration Quality", "Uncalibrated")
        self._tile_error = MetricTile("Holdout Mean Error", "—")
        self._tile_conf = MetricTile("Confidence", "—")
        self._tile_face = MetricTile("Face / Eyes", "No Feed")
        for tile in (self._tile_quality, self._tile_error, self._tile_conf, self._tile_face):
            metrics_row.addWidget(tile)
        root.addLayout(metrics_row)

        # Controls row
        ctrl_row = QHBoxLayout()
        self._preview_chk = QCheckBox("Show Optional Camera Preview")
        self._preview_chk.setChecked(vm.load_settings().show_camera_preview)
        self._preview_chk.toggled.connect(vm.set_preview_enabled)
        self._preview_chk.toggled.connect(self._on_preview_toggled)

        self._face_pill = StatusPill("No Face", self)
        retry_btn = QPushButton("Reset Calibration Profile")
        retry_btn.clicked.connect(vm.clear_calibrations)

        ctrl_row.addWidget(self._preview_chk)
        ctrl_row.addWidget(self._face_pill)
        ctrl_row.addStretch(1)
        ctrl_row.addWidget(retry_btn)
        root.addLayout(ctrl_row)

        # Optional Camera Preview + Live Gaze Debugger side-by-side
        vis_row = QHBoxLayout()
        self._preview_lbl = QLabel("Camera preview hidden (privacy default).")
        self._preview_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_lbl.setMinimumSize(280, 180)
        self._preview_lbl.setStyleSheet(
            "background: #0f172a; color: #64748b; border: 1px solid #334155; border-radius: 8px;"
        )
        self._gaze_plot = GazePlotWidget(self)
        vis_row.addWidget(self._preview_lbl, stretch=1)
        vis_row.addWidget(self._gaze_plot, stretch=1)
        root.addLayout(vis_row, stretch=1)

        vm.snapshot_updated.connect(self.update_snapshot)
        vm.preview_packet_ready.connect(self.update_preview)

    def _on_preview_toggled(self, checked: bool) -> None:
        if not checked:
            self._preview_lbl.setPixmap(QPixmap())
            self._preview_lbl.setText("Camera preview hidden (privacy default).")

    def update_snapshot(self, snap: LiveSessionSnapshot) -> None:
        profile = snap.calibration_profile
        if snap.calibrated and profile is not None:
            self._tile_quality.set_value(profile.metrics.quality.value.title(), color="#86efac")
            self._tile_error.set_value(
                f"{profile.metrics.mean_error_px:.1f} px (med {profile.metrics.median_error_px:.1f})"
            )
            self._tile_conf.set_value(f"{profile.metrics.confidence * 100:.0f}%")
        else:
            self._tile_quality.set_value("Uncalibrated", color="#fde68a")
            self._tile_error.set_value("—")
            self._tile_conf.set_value("—")

        gaze = snap.latest_gaze
        if (
            gaze is not None
            and snap.viewport is not None
            and snap.viewport.width > 0
            and snap.viewport.height > 0
        ):
            nx = gaze.x / snap.viewport.width
            ny = gaze.y / snap.viewport.height
            self._gaze_plot.set_gaze(
                norm_x=nx,
                norm_y=ny,
                valid=gaze.tracking_valid,
                label=f"Live Gaze: ({gaze.x:.0f}, {gaze.y:.0f}) px • {gaze.status.value}",
            )
        else:
            self._gaze_plot.set_gaze(
                norm_x=None,
                norm_y=None,
                valid=False,
                label=f"Gaze Status: {snap.tracking_status.value}",
            )

    def update_preview(self, packet: VisionFramePacket) -> None:
        feat = packet.features
        if feat.face_detected and feat.face_count == 1:
            if feat.blink_detected:
                self._face_pill.set_state("Blink", tone="warn")
            else:
                self._face_pill.set_state("Face & Eyes Tracked", tone="ok")
            self._tile_face.set_value(
                f"EAR {feat.mean_ear:.2f} | Vis {feat.eye_visibility * 100:.0f}%",
                color="#86efac",
            )
        elif feat.face_count > 1:
            self._face_pill.set_state("Multiple Faces", tone="warn")
            self._tile_face.set_value("Multiple Faces", color="#fde68a")
        else:
            self._face_pill.set_state("No Face Detected", tone="danger")
            self._tile_face.set_value("Not Detected", color="#fca5a5")

        if self._preview_chk.isChecked() and isinstance(packet.rgb_preview, np.ndarray):
            arr = packet.rgb_preview
            h, w, ch = arr.shape
            img = QImage(arr.data, w, h, ch * w, QImage.Format.Format_RGB888)
            pix = QPixmap.fromImage(img).scaled(
                self._preview_lbl.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._preview_lbl.setPixmap(pix)
