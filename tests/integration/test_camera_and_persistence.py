"""Integration tests for camera worker lifecycle and SQLite persistence across restarts."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from reading_tracker.domain.entities import ParagraphProgressState, ReadingSession
from reading_tracker.domain.enums import (
    CameraState,
    CoverageStatus,
    SessionStatus,
    TrackingQuality,
)
from reading_tracker.domain.interfaces import AppSettingsRecord, CameraFrame
from reading_tracker.domain.value_objects import (
    CalibrationMetrics,
    CalibrationProfile,
    EyeFeatures,
    ViewportDimensions,
)
from reading_tracker.infrastructure.database import (
    SqlAlchemyCalibrationRepository,
    SqlAlchemyDocumentRepository,
    SqlAlchemySessionRepository,
    SqlAlchemySettingsRepository,
    create_sqlite_engine,
    run_migrations,
)
from reading_tracker.reading.analysis import (
    ArticleAnalyzer,
    ExtractedParagraphInput,
    ExtractedWordInput,
)
from reading_tracker.shared.exceptions import CameraUnavailableError
from reading_tracker.shared.types import utc_now
from reading_tracker.vision.camera import CameraVisionWorker, VisionFramePacket

if TYPE_CHECKING:
    from pathlib import Path


class _MockCamera:
    def __init__(self, *, disconnect_after: int | None = None) -> None:
        self._state = CameraState.STOPPED
        self._last_error: str | None = None
        self._count = 0
        self._disconnect_after = disconnect_after
        self.released = False

    @property
    def state(self) -> CameraState:
        return self._state

    @property
    def last_error(self) -> str | None:
        return self._last_error

    def start(self) -> None:
        self._state = CameraState.RUNNING

    def stop(self) -> None:
        if self._state != CameraState.DISCONNECTED:
            self._state = CameraState.STOPPED

    def release(self) -> None:
        self.released = True
        if self._state != CameraState.DISCONNECTED:
            self._state = CameraState.STOPPED

    def read_frame(self) -> CameraFrame | None:
        self._count += 1
        if self._disconnect_after is not None and self._count > self._disconnect_after:
            self._state = CameraState.DISCONNECTED
            self._last_error = "Simulated USB camera disconnect"
            raise CameraUnavailableError(self._last_error)
        return CameraFrame(
            frame_id=self._count,
            timestamp=time.monotonic(),
            width=640,
            height=480,
            data=[[0]],
        )


class _MockLandmarker:
    def __init__(self) -> None:
        self.initialized = False
        self.closed = False

    @property
    def feature_extraction_version(self) -> str:
        return "mock-v1"

    def initialize(self) -> None:
        self.initialized = True

    def process_frame(self, frame: CameraFrame) -> EyeFeatures:
        return EyeFeatures(
            timestamp=frame.timestamp,
            face_detected=True,
            face_count=1,
            face_confidence=0.92,
            left_iris_rel_x=0.0,
            left_iris_rel_y=0.0,
            right_iris_rel_x=0.0,
            right_iris_rel_y=0.0,
            left_ear=0.30,
            right_ear=0.30,
            blink_detected=False,
            head_yaw=0.0,
            head_pitch=0.0,
            head_roll=0.0,
            head_center_x=0.5,
            head_center_y=0.5,
            head_scale=0.2,
            eye_visibility=0.95,
        )

    def close(self) -> None:
        self.closed = True


def test_camera_vision_worker_starts_processes_and_stops_cleanly() -> None:
    cam = _MockCamera()
    landmarker = _MockLandmarker()
    packets: list[VisionFramePacket] = []
    states: list[CameraState] = []

    worker = CameraVisionWorker(
        cam,
        landmarker,
        target_fps=20,
        queue_max_size=2,
        on_features=packets.append,
        on_camera_state=lambda st, _msg: states.append(st),
    )
    worker.start()
    deadline = time.monotonic() + 2.0
    while len(packets) < 3 and time.monotonic() < deadline:
        time.sleep(0.02)
    worker.stop()

    assert landmarker.initialized
    assert landmarker.closed
    assert cam.released
    assert len(packets) >= 3
    assert CameraState.RUNNING in states
    assert states[-1] == CameraState.STOPPED


def test_camera_vision_worker_reports_disconnection() -> None:
    cam = _MockCamera(disconnect_after=2)
    landmarker = _MockLandmarker()
    states: list[tuple[CameraState, str | None]] = []

    worker = CameraVisionWorker(
        cam,
        landmarker,
        target_fps=30,
        on_camera_state=lambda st, msg: states.append((st, msg)),
    )
    worker.start()
    deadline = time.monotonic() + 2.0
    while (
        not any(st == CameraState.DISCONNECTED for st, _ in states) and time.monotonic() < deadline
    ):
        time.sleep(0.02)
    worker.stop()

    assert any(st == CameraState.DISCONNECTED and msg is not None for st, msg in states)


def test_sqlite_persistence_privacy_migrations_and_deletion(tmp_path: Path) -> None:
    db_path = tmp_path / "reading.db"
    engine1 = create_sqlite_engine(db_path)
    applied1 = run_migrations(engine1)
    assert applied1 == [1, 2]
    # Re-running migrations is idempotent
    assert run_migrations(engine1) == []

    doc = ArticleAnalyzer().analyze(
        title="Privacy Test",
        url="https://example.com/privacy",
        paragraphs=[ExtractedParagraphInput(0, "Sensitive article words", 0, 2)],
        words=[
            ExtractedWordInput(0, 0, "Sensitive", 0, 9),
            ExtractedWordInput(1, 0, "article", 10, 17),
            ExtractedWordInput(2, 0, "words", 18, 23),
        ],
    )

    doc_repo1 = SqlAlchemyDocumentRepository(engine1)
    doc_repo1.save(doc, persist_text=False)

    sess_repo1 = SqlAlchemySessionRepository(engine1)
    session = ReadingSession(
        id="sess_1",
        document_id=doc.id,
        started_at=utc_now(),
        ended_at=utc_now(),
        active_duration=45.0,
        total_duration=50.0,
        current_reading_speed=210.0,
        estimated_coverage=0.85,
        tracking_quality=TrackingQuality.GOOD,
        status=SessionStatus.COMPLETED,
    )
    sess_repo1.save_session(session)
    sess_repo1.save_paragraph_progress(
        session.id,
        [
            ParagraphProgressState(
                paragraph_index=0,
                total_words=3,
                covered_words=3,
                coverage_ratio=1.0,
                status=CoverageStatus.APPEARS_COVERED,
                revisit_count=1,
            )
        ],
    )

    cal_repo1 = SqlAlchemyCalibrationRepository(engine1)
    cal_repo1.save(
        CalibrationProfile(
            id="cal_1",
            model_version="poly2-ridge-v1",
            feature_extraction_version="mp-face-iris-v1",
            viewport=ViewportDimensions(width=1280, height=800),
            calibrated_at=utc_now(),
            weights_x=(1.0, 2.0),
            weights_y=(3.0, 4.0),
            feature_mean=(0.0, 0.0),
            feature_std=(1.0, 1.0),
            degree=2,
            ridge_alpha=1.0,
            metrics=CalibrationMetrics(
                mean_error_px=30.0,
                median_error_px=25.0,
                p90_error_px=45.0,
                max_error_px=60.0,
                valid_prediction_ratio=0.95,
                confidence=0.88,
                quality=TrackingQuality.GOOD,
                validation_sample_count=4,
            ),
        )
    )

    settings_repo1 = SqlAlchemySettingsRepository(engine1)
    settings_repo1.save(AppSettingsRecord(preferred_reading_speed_wpm=245.0))
    engine1.dispose()

    # Simulate fresh application restart
    engine2 = create_sqlite_engine(db_path)
    doc_repo2 = SqlAlchemyDocumentRepository(engine2)
    sess_repo2 = SqlAlchemySessionRepository(engine2)
    cal_repo2 = SqlAlchemyCalibrationRepository(engine2)
    settings_repo2 = SqlAlchemySettingsRepository(engine2)

    loaded_doc = doc_repo2.get_by_id(doc.id)
    assert loaded_doc is not None
    assert loaded_doc.title == "Privacy Test"
    # Article text is NOT retained by default
    assert loaded_doc.paragraphs == []
    assert loaded_doc.words == []

    loaded_sess = sess_repo2.get_session("sess_1")
    assert loaded_sess is not None
    assert loaded_sess.estimated_coverage == 0.85
    loaded_p = sess_repo2.get_paragraph_progress("sess_1")
    assert len(loaded_p) == 1
    assert loaded_p[0].revisit_count == 1

    loaded_cal = cal_repo2.get_latest()
    assert loaded_cal is not None and loaded_cal.id == "cal_1"
    assert settings_repo2.load().preferred_reading_speed_wpm == 245.0

    # Delete history completely
    deleted = sess_repo2.delete_all_history()
    assert deleted == 1
    assert sess_repo2.list_sessions() == []
    assert doc_repo2.list_recent() == []
    engine2.dispose()
