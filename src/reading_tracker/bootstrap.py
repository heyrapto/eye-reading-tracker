"""Dependency injection container and lifecycle bootstrap for Reading Tracker."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from reading_tracker.application.services import (
    CalibrationService,
    EventBus,
    HistoryAndSettingsService,
    ReadingSessionCoordinator,
)
from reading_tracker.infrastructure.api import (
    LocalApiServer,
    TokenAndPairingManager,
    create_api_app,
)
from reading_tracker.infrastructure.browser import ChromeBrowserContentProvider
from reading_tracker.infrastructure.camera import OpenCVCameraSource
from reading_tracker.infrastructure.config import AppConfig
from reading_tracker.infrastructure.database import (
    SqlAlchemyCalibrationRepository,
    SqlAlchemyDocumentRepository,
    SqlAlchemySessionRepository,
    SqlAlchemySettingsRepository,
    create_sqlite_engine,
    run_migrations,
)
from reading_tracker.infrastructure.logging import configure_logging
from reading_tracker.reading.progression import FixationDetectorConfig, ProgressionConfig
from reading_tracker.vision.calibration import NinePointCalibrator
from reading_tracker.vision.camera import CameraVisionWorker, VisionFramePacket
from reading_tracker.vision.filtering import GazeFilterConfig
from reading_tracker.vision.gaze import PolynomialGazeEstimator
from reading_tracker.vision.landmarks import MediaPipeFaceLandmarkerProvider

if TYPE_CHECKING:
    from sqlalchemy import Engine

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ApplicationContainer:
    """Holds wired application services, workers, and shutdown cleanup."""

    config: AppConfig
    engine: Engine
    event_bus: EventBus
    auth_manager: TokenAndPairingManager
    calibration_service: CalibrationService
    coordinator: ReadingSessionCoordinator
    history_service: HistoryAndSettingsService
    browser_provider: ChromeBrowserContentProvider
    camera_worker: CameraVisionWorker
    api_server: LocalApiServer

    def start_background_services(self) -> None:
        """Start the local loopback API server (camera remains off until user consent)."""
        self.api_server.start()

    def shutdown(self) -> None:
        """Stop camera worker, local API server, and dispose SQLite engine cleanly."""
        logger.info("Shutting down Reading Tracker services...")
        try:
            self.camera_worker.stop()
        except Exception:
            logger.exception("Failed stopping camera worker cleanly")
        try:
            self.api_server.stop()
        except Exception:
            logger.exception("Failed stopping local API server cleanly")
        try:
            self.engine.dispose()
        except Exception:
            logger.exception("Failed disposing database engine cleanly")


def build_application(config: AppConfig | None = None) -> ApplicationContainer:
    """Construct and wire all subsystems using explicit dependency injection."""
    cfg = config or AppConfig()
    cfg.ensure_loopback_host()
    configure_logging(cfg.log_level)

    engine = create_sqlite_engine(cfg.resolved_database_path())
    run_migrations(engine)

    doc_repo = SqlAlchemyDocumentRepository(engine)
    session_repo = SqlAlchemySessionRepository(engine)
    cal_repo = SqlAlchemyCalibrationRepository(engine)
    settings_repo = SqlAlchemySettingsRepository(engine)
    stored_settings = settings_repo.load()

    event_bus = EventBus()
    estimator = PolynomialGazeEstimator(
        model_version=cfg.calibration_model_version,
        feature_extraction_version=cfg.feature_extraction_version,
        min_calibration_confidence=min(
            cfg.min_calibration_confidence, stored_settings.min_calibration_confidence
        ),
    )
    calibrator = NinePointCalibrator(
        model_version=cfg.calibration_model_version,
        feature_extraction_version=cfg.feature_extraction_version,
        degree=cfg.calibration_polynomial_degree,
        ridge_alpha=cfg.calibration_ridge_alpha,
        good_error_px=cfg.good_calibration_error_px,
        fair_error_px=cfg.fair_calibration_error_px,
    )
    calibration_service = CalibrationService(
        calibrator=calibrator,
        gaze_estimator=estimator,
        calibration_repo=cal_repo,
        event_bus=event_bus,
        settle_sec=cfg.calibration_settle_sec,
    )
    coordinator = ReadingSessionCoordinator(
        document_repo=doc_repo,
        session_repo=session_repo,
        settings_repo=settings_repo,
        gaze_estimator=estimator,
        calibration_service=calibration_service,
        event_bus=event_bus,
        progression_config=ProgressionConfig(
            word_hit_radius_px=cfg.word_hit_radius_px,
            line_tolerance_px=cfg.line_tolerance_px,
            paragraph_covered_threshold=cfg.paragraph_covered_threshold,
            paragraph_partial_threshold=cfg.paragraph_partial_threshold,
        ),
        fixation_config=FixationDetectorConfig(
            min_duration_sec=cfg.fixation_min_duration_sec,
            dispersion_threshold_px=cfg.fixation_dispersion_px,
            max_gap_sec=cfg.fixation_max_gap_sec,
        ),
        gaze_filter_config=GazeFilterConfig(
            ema_alpha=cfg.gaze_ema_alpha,
            max_velocity_px_per_sec=cfg.gaze_max_velocity_px_per_sec,
            outlier_jump_px=cfg.gaze_outlier_jump_px,
        ),
    )
    history_service = HistoryAndSettingsService(
        document_repo=doc_repo,
        session_repo=session_repo,
        calibration_repo=cal_repo,
        settings_repo=settings_repo,
    )
    browser_provider = ChromeBrowserContentProvider(coordinator)

    camera_source = OpenCVCameraSource(
        camera_index=stored_settings.camera_index,
        width=cfg.camera_width,
        height=cfg.camera_height,
        fps=stored_settings.camera_fps,
    )
    landmarker = MediaPipeFaceLandmarkerProvider(
        model_path=cfg.resolved_face_landmarker_model_path(),
        min_face_confidence=cfg.min_face_confidence,
        blink_ear_threshold=cfg.blink_ear_threshold,
    )

    def _on_vision_packet(packet: VisionFramePacket) -> None:
        coordinator.ingest_eye_features(packet.features)

    camera_worker = CameraVisionWorker(
        camera_source,
        landmarker,
        target_fps=stored_settings.camera_fps,
        queue_max_size=cfg.frame_queue_max_size,
        on_features=_on_vision_packet,
        on_camera_state=coordinator.on_camera_state_changed,
    )
    camera_worker.set_preview_enabled(stored_settings.show_camera_preview)

    auth_manager = TokenAndPairingManager(
        token_path=cfg.resolved_token_path(),
        initial_token=cfg.api_token,
        allowed_extension_ids=cfg.allowed_extension_ids,
        allowed_local_origins=(
            f"http://{cfg.api_host}:{cfg.api_port}",
            f"http://localhost:{cfg.api_port}",
        ),
    )
    api_app = create_api_app(
        config=cfg,
        coordinator=coordinator,
        calibration_service=calibration_service,
        auth_manager=auth_manager,
        camera_worker=camera_worker,
        history_service=history_service,
    )
    api_server = LocalApiServer(api_app, host=cfg.api_host, port=cfg.api_port)

    return ApplicationContainer(
        config=cfg,
        engine=engine,
        event_bus=event_bus,
        auth_manager=auth_manager,
        calibration_service=calibration_service,
        coordinator=coordinator,
        history_service=history_service,
        browser_provider=browser_provider,
        camera_worker=camera_worker,
        api_server=api_server,
    )
