"""Integration test running the real MediaPipe Face Landmarker bundle and PySide6 UI offscreen."""

from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import pytest

from reading_tracker.bootstrap import build_application
from reading_tracker.domain.interfaces import CameraFrame
from reading_tracker.infrastructure.config import AppConfig
from reading_tracker.vision.landmarks import MediaPipeFaceLandmarkerProvider


def test_real_mediapipe_face_landmarker_loads_and_processes_frame() -> None:
    model_path = Path(__file__).resolve().parents[2] / "models" / "face_landmarker.task"
    if not model_path.exists():
        pytest.skip("face_landmarker.task not downloaded")

    provider = MediaPipeFaceLandmarkerProvider(model_path=model_path)
    provider.initialize()
    try:
        blank_rgb = np.zeros((480, 640, 3), dtype=np.uint8)
        frame = CameraFrame(
            frame_id=1,
            timestamp=time.monotonic(),
            width=640,
            height=480,
            data=blank_rgb,
        )
        features = provider.process_frame(frame)
        assert not features.face_detected
        assert features.face_count == 0
    finally:
        provider.close()


def test_pyside6_main_window_instantiates_and_shuts_down(tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from reading_tracker.presentation.desktop.main_window import MainWindow
    from reading_tracker.presentation.viewmodels.app_viewmodel import DesktopAppViewModel

    cfg = AppConfig(
        environment="test",
        data_dir=tmp_path,
        database_path=tmp_path / "ui.db",
        token_file_path=tmp_path / "token",
    )
    container = build_application(cfg)
    app = QApplication.instance() or QApplication([])

    vm = DesktopAppViewModel(
        coordinator=container.coordinator,
        calibration_service=container.calibration_service,
        history_service=container.history_service,
        camera_worker=container.camera_worker,
        auth_manager=container.auth_manager,
        api_base_url=container.api_server.base_url,
    )
    win = MainWindow(vm, on_shutdown=container.shutdown)
    vm.refresh_state()
    vm.refresh_history()
    assert win.windowTitle() == "Reading Tracker"
    win.close()
    app.processEvents()
    container.shutdown()
