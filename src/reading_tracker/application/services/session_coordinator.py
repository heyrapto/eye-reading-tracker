"""Application service coordinating article detection, reading sessions, and gaze ingestion."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from reading_tracker.domain.entities import (
    ReadingDocument,
    ReadingProgress,
    ReadingReport,
    ReadingSession,
)
from reading_tracker.domain.enums import (
    CameraState,
    SessionStatus,
    TrackingQuality,
    TrackingStatus,
)
from reading_tracker.domain.events import (
    CameraStateChangedEvent,
    DocumentDetectedEvent,
    SessionStateChangedEvent,
    TrackingStateChangedEvent,
)
from reading_tracker.reading.analysis import (
    ArticleAnalyzer,
    ExtractedParagraphInput,
    ExtractedWordInput,
)
from reading_tracker.reading.progression import (
    FixationDetectorConfig,
    ProgressionConfig,
    ReadingProgressionEngine,
)
from reading_tracker.reading.reporting import build_reading_report
from reading_tracker.shared.constants import MIN_READING_SPEED_WPM
from reading_tracker.shared.exceptions import NotFoundError, ValidationError
from reading_tracker.shared.types import new_id, utc_now
from reading_tracker.vision.filtering import GazeFilterConfig, GazeSignalFilter

if TYPE_CHECKING:
    from collections.abc import Sequence

    from reading_tracker.application.services.calibration_service import CalibrationService
    from reading_tracker.application.services.event_bus import EventBus
    from reading_tracker.domain.interfaces import (
        DocumentRepository,
        GazeEstimator,
        SessionRepository,
        SettingsRepository,
    )
    from reading_tracker.domain.value_objects import (
        CalibrationProfile,
        EyeFeatures,
        GazeSample,
        ViewportDimensions,
        WordGeometry,
    )

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LiveSessionSnapshot:
    """Read-only view of the active reading session for desktop UI and extension status."""

    document: ReadingDocument | None
    session: ReadingSession | None
    progress: ReadingProgress | None
    latest_gaze: GazeSample | None
    tracking_status: TrackingStatus
    camera_state: CameraState
    camera_error: str | None
    calibrated: bool
    calibration_profile: CalibrationProfile | None
    extension_connected: bool
    viewport: ViewportDimensions | None


class ReadingSessionCoordinator:
    """Central application coordinator tying browser content, gaze tracking, and persistence."""

    def __init__(
        self,
        *,
        document_repo: DocumentRepository,
        session_repo: SessionRepository,
        settings_repo: SettingsRepository,
        gaze_estimator: GazeEstimator,
        calibration_service: CalibrationService,
        event_bus: EventBus,
        progression_config: ProgressionConfig | None = None,
        fixation_config: FixationDetectorConfig | None = None,
        gaze_filter_config: GazeFilterConfig | None = None,
    ) -> None:
        self._doc_repo = document_repo
        self._session_repo = session_repo
        self._settings_repo = settings_repo
        self._gaze_estimator = gaze_estimator
        self._calibration_service = calibration_service
        self._event_bus = event_bus

        self._progression_cfg = progression_config or ProgressionConfig()
        self._fixation_cfg = fixation_config or FixationDetectorConfig()
        self._gaze_filter = GazeSignalFilter(gaze_filter_config)

        self._lock = threading.RLock()
        self._active_document: ReadingDocument | None = None
        self._active_session: ReadingSession | None = None
        self._engine: ReadingProgressionEngine | None = None
        self._latest_progress: ReadingProgress | None = None
        self._latest_gaze: GazeSample | None = None
        self._latest_viewport: ViewportDimensions | None = None
        self._latest_geometries: list[WordGeometry] = []
        self._tracking_status: TrackingStatus = TrackingStatus.CAMERA_UNAVAILABLE
        self._camera_state: CameraState = CameraState.STOPPED
        self._camera_error: str | None = None
        self._extension_last_seen_monotonic: float = 0.0
        self._reports_cache: dict[str, ReadingReport] = {}

    def record_extension_heartbeat(self) -> None:
        """Mark the browser extension as recently connected."""
        with self._lock:
            self._extension_last_seen_monotonic = time.monotonic()

    def is_extension_connected(self, *, timeout_sec: float = 15.0) -> bool:
        """Return True if an extension heartbeat or request arrived within timeout_sec."""
        with self._lock:
            if self._extension_last_seen_monotonic <= 0.0:
                return False
            return (time.monotonic() - self._extension_last_seen_monotonic) <= timeout_sec

    def on_camera_state_changed(self, state: CameraState, message: str | None = None) -> None:
        """Handle camera worker state notifications."""
        with self._lock:
            self._camera_state = state
            self._camera_error = message
            if state != CameraState.RUNNING:
                self._set_tracking_status(TrackingStatus.CAMERA_UNAVAILABLE)
        self._event_bus.publish(CameraStateChangedEvent(state=state, message=message))

    def register_document(
        self,
        *,
        title: str,
        url: str,
        paragraphs: Sequence[ExtractedParagraphInput],
        words: Sequence[ExtractedWordInput],
        viewport: ViewportDimensions | None = None,
    ) -> ReadingDocument:
        """Analyze an extracted article, persist metadata, and make it the active document."""
        self.record_extension_heartbeat()
        settings = self._settings_repo.load()
        analyzer = ArticleAnalyzer(default_wpm=settings.preferred_reading_speed_wpm)
        document = analyzer.analyze(
            title=title,
            url=url,
            paragraphs=paragraphs,
            words=words,
            reading_speed_wpm=settings.preferred_reading_speed_wpm,
        )
        self._doc_repo.save(document, persist_text=settings.retain_article_text)

        with self._lock:
            self._active_document = document
            if viewport is not None:
                self._latest_viewport = viewport
                self._calibration_service.load_compatible_profile(viewport)

        self._event_bus.publish(
            DocumentDetectedEvent(
                document_id=document.id,
                title=document.title,
                url=document.url,
                word_count=document.word_count,
            )
        )
        return document

    def get_document(self, document_id: str) -> ReadingDocument:
        """Fetch an active or persisted document by ID."""
        with self._lock:
            if self._active_document is not None and self._active_document.id == document_id:
                return self._active_document
        doc = self._doc_repo.get_by_id(document_id)
        if doc is None:
            raise NotFoundError(f"Document {document_id!r} not found.")
        return doc

    def start_session(self, document_id: str | None = None) -> ReadingSession:
        """Start a new active reading session for the given or active document."""
        with self._lock:
            if document_id is not None:
                doc = self.get_document(document_id)
                self._active_document = doc
            elif self._active_document is not None:
                doc = self._active_document
            else:
                raise ValidationError("No detected article is available to start a session.")

            if self._active_session is not None and self._active_session.status in {
                SessionStatus.ACTIVE,
                SessionStatus.PAUSED,
            }:
                raise ValidationError(
                    f"Session {self._active_session.id} is already {self._active_session.status.value}."
                )

            cal_state = self._calibration_service.get_state()
            cal_id = (
                cal_state.last_profile.id
                if self._gaze_estimator.is_calibrated and cal_state.last_profile
                else None
            )

            session = ReadingSession(
                id=new_id("sess"),
                document_id=doc.id,
                started_at=utc_now(),
                current_reading_speed=doc.reading_speed_wpm,
                status=SessionStatus.ACTIVE,
                calibration_id=cal_id,
            )
            engine = ReadingProgressionEngine(
                doc,
                progression_config=self._progression_cfg,
                fixation_config=self._fixation_cfg,
            )
            if self._latest_geometries:
                engine.update_visible_layout(self._latest_geometries)

            self._gaze_filter.reset()
            self._active_session = session
            self._engine = engine
            self._latest_progress = engine.snapshot()

        self._doc_repo.save(doc, persist_text=self._settings_repo.load().retain_article_text)
        self._session_repo.save_session(session)
        self._event_bus.publish(
            SessionStateChangedEvent(session_id=session.id, status=session.status)
        )
        return session

    def get_session(self, session_id: str) -> ReadingSession:
        """Retrieve a session by ID from memory or persistence."""
        with self._lock:
            if self._active_session is not None and self._active_session.id == session_id:
                return self._active_session
        sess = self._session_repo.get_session(session_id)
        if sess is None:
            raise NotFoundError(f"Session {session_id!r} not found.")
        return sess

    def pause_session(self, session_id: str | None = None) -> ReadingSession:
        """Pause an active reading session."""
        with self._lock:
            session = self._require_target_session(session_id)
            if session.status != SessionStatus.ACTIVE:
                raise ValidationError(f"Cannot pause session in status {session.status.value}.")
            session.status = SessionStatus.PAUSED
            if self._engine is not None:
                self._engine.set_paused(True, timestamp=time.monotonic())
                self._sync_session_metrics(session, self._engine)
            self._set_tracking_status(TrackingStatus.PAUSED)

        self._session_repo.save_session(session)
        self._event_bus.publish(
            SessionStateChangedEvent(session_id=session.id, status=session.status)
        )
        return session

    def resume_session(self, session_id: str | None = None) -> ReadingSession:
        """Resume a paused reading session."""
        with self._lock:
            session = self._require_target_session(session_id)
            if session.status != SessionStatus.PAUSED:
                raise ValidationError(f"Cannot resume session in status {session.status.value}.")
            session.status = SessionStatus.ACTIVE
            self._gaze_filter.reset()
            if self._engine is not None:
                self._engine.set_paused(False, timestamp=time.monotonic())
            self._set_tracking_status(
                TrackingStatus.LOOKING_AT_ARTICLE
                if self._gaze_estimator.is_calibrated
                else TrackingStatus.UNCALIBRATED
            )

        self._session_repo.save_session(session)
        self._event_bus.publish(
            SessionStateChangedEvent(session_id=session.id, status=session.status)
        )
        return session

    def stop_session(
        self,
        session_id: str | None = None,
        *,
        abort: bool = False,
    ) -> ReadingReport:
        """Complete or abort the reading session, persist results, and build ReadingReport."""
        with self._lock:
            session = self._require_target_session(session_id)
            doc = self.get_document(session.document_id)
            engine = self._engine
            if engine is None:
                raise ValidationError("Session progression engine is not initialized.")

            progress = engine.finish()
            self._sync_session_metrics(session, engine)
            session.ended_at = utc_now()
            session.status = SessionStatus.ABORTED if abort else SessionStatus.COMPLETED

            cal_profile = self._calibration_service.get_state().last_profile
            report = build_reading_report(
                session=session,
                document=doc,
                progress=progress,
                calibration=cal_profile,
            )
            self._latest_progress = progress
            self._reports_cache[session.id] = report
            paragraph_states = list(progress.paragraph_states.values())

        self._session_repo.save_session(session)
        self._session_repo.save_paragraph_progress(session.id, paragraph_states)

        if not abort:
            self._maybe_update_learned_reading_speed(session, progress)

        self._event_bus.publish(
            SessionStateChangedEvent(session_id=session.id, status=session.status)
        )
        return report

    def update_session_layout(
        self,
        session_id: str,
        *,
        viewport: ViewportDimensions,
        geometries: Sequence[WordGeometry],
    ) -> None:
        """Update visible word bounding boxes and verify calibration viewport compatibility."""
        self.record_extension_heartbeat()
        with self._lock:
            self._require_target_session(session_id)
            self._latest_viewport = viewport
            self._latest_geometries = list(geometries)
            self._calibration_service.load_compatible_profile(viewport)
            if self._engine is not None:
                self._engine.update_visible_layout(geometries)

    def update_viewport(self, viewport: ViewportDimensions) -> None:
        """Record viewport updates outside or before a session."""
        self.record_extension_heartbeat()
        with self._lock:
            self._latest_viewport = viewport
            self._calibration_service.load_compatible_profile(viewport)

    def ingest_eye_features(self, features: EyeFeatures) -> GazeSample:
        """Feed live camera EyeFeatures to calibration or active gaze/reading pipeline."""
        self._calibration_service.ingest_features(features)

        with self._lock:
            viewport = self._latest_viewport
            raw_sample = self._gaze_estimator.estimate(features, viewport=viewport)
            filtered = self._gaze_filter.filter_sample(raw_sample)
            self._latest_gaze = filtered

            if (
                self._active_session is not None
                and self._active_session.status == SessionStatus.PAUSED
            ):
                self._set_tracking_status(TrackingStatus.PAUSED)
                if self._engine is not None:
                    self._engine.process_gaze_sample(filtered)
                return filtered

            self._set_tracking_status(filtered.status)

            if (
                self._active_session is not None
                and self._active_session.status == SessionStatus.ACTIVE
                and self._engine is not None
            ):
                self._latest_progress = self._engine.process_gaze_sample(filtered)
                self._sync_session_metrics(self._active_session, self._engine)

            return filtered

    def ingest_gaze_sample(self, sample: GazeSample) -> ReadingProgress | None:
        """Inject a calibrated GazeSample directly (useful for hardware trackers or simulations)."""
        with self._lock:
            self._latest_gaze = sample
            if self._active_session is None or self._engine is None:
                return None
            if self._active_session.status == SessionStatus.PAUSED:
                self._set_tracking_status(TrackingStatus.PAUSED)
                return self._engine.process_gaze_sample(sample)
            if self._active_session.status != SessionStatus.ACTIVE:
                return self._latest_progress

            self._set_tracking_status(sample.status)
            self._latest_progress = self._engine.process_gaze_sample(sample)
            self._sync_session_metrics(self._active_session, self._engine)
            return self._latest_progress

    def get_report(self, session_id: str) -> ReadingReport:
        """Return a session report from cache or reconstruct from persisted data."""
        with self._lock:
            if session_id in self._reports_cache:
                return self._reports_cache[session_id]

        session = self.get_session(session_id)
        doc = self.get_document(session.document_id)
        p_states = self._session_repo.get_paragraph_progress(session_id)
        progress = ReadingProgress(
            document_id=doc.id,
            total_words=doc.word_count,
            total_paragraphs=doc.paragraph_count,
            paragraph_states={p.paragraph_index: p for p in p_states},
            covered_paragraphs={
                p.paragraph_index for p in p_states if p.status.value == "appears_covered"
            },
            overall_coverage_ratio=session.estimated_coverage,
            tracking_quality=session.tracking_quality,
        )
        cal = None
        if session.calibration_id:
            cal = self._calibration_service._repo.get_by_id(session.calibration_id)
        return build_reading_report(
            session=session,
            document=doc,
            progress=progress,
            calibration=cal,
        )

    def snapshot(self) -> LiveSessionSnapshot:
        """Return a thread-safe state snapshot for the desktop UI."""
        with self._lock:
            cal_state = self._calibration_service.get_state()
            return LiveSessionSnapshot(
                document=self._active_document,
                session=self._active_session,
                progress=self._latest_progress,
                latest_gaze=self._latest_gaze,
                tracking_status=self._tracking_status,
                camera_state=self._camera_state,
                camera_error=self._camera_error,
                calibrated=self._gaze_estimator.is_calibrated,
                calibration_profile=cal_state.last_profile,
                extension_connected=self.is_extension_connected(),
                viewport=self._latest_viewport,
            )

    def _require_target_session(self, session_id: str | None) -> ReadingSession:
        if self._active_session is None:
            if session_id:
                raise NotFoundError(f"Active session {session_id!r} not found.")
            raise ValidationError("No active reading session.")
        if session_id is not None and self._active_session.id != session_id:
            raise NotFoundError(f"Session {session_id!r} is not the active session.")
        return self._active_session

    def _sync_session_metrics(
        self, session: ReadingSession, engine: ReadingProgressionEngine
    ) -> None:
        progress = engine.snapshot()
        session.active_duration = engine.active_duration_sec
        session.total_duration = engine.total_duration_sec
        session.away_duration = engine.away_duration_sec
        session.paused_duration = engine.paused_duration_sec
        session.current_reading_speed = engine.estimated_reading_speed_wpm()
        session.estimated_coverage = progress.overall_coverage_ratio
        session.tracking_quality = progress.tracking_quality

    def _set_tracking_status(self, status: TrackingStatus) -> None:
        if status != self._tracking_status:
            self._tracking_status = status
            self._event_bus.publish(TrackingStateChangedEvent(status=status))

    def _maybe_update_learned_reading_speed(
        self, session: ReadingSession, progress: ReadingProgress
    ) -> None:
        """Update user reading speed only from completed, sufficiently reliable sessions."""
        if session.active_duration < 15.0 or len(progress.covered_words) < 30:
            return
        if session.tracking_quality not in {TrackingQuality.GOOD, TrackingQuality.FAIR}:
            return
        settings = self._settings_repo.load()
        observed_wpm = max(MIN_READING_SPEED_WPM, min(700.0, session.current_reading_speed))
        # Smoothly blend 30% of new reliable observation into learned profile
        updated_wpm = round(0.7 * settings.preferred_reading_speed_wpm + 0.3 * observed_wpm, 1)
        settings.preferred_reading_speed_wpm = updated_wpm
        self._settings_repo.save(settings)
        logger.info("Updated learned reading speed to %.1f WPM", updated_wpm)
