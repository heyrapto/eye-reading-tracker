"""Concrete SQLAlchemy repository implementations."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import CursorResult, delete, desc, select
from sqlalchemy.orm import sessionmaker

from reading_tracker.domain.entities import (
    ParagraphProgressState,
    ReadingDocument,
    ReadingParagraph,
    ReadingSession,
    ReadingWord,
)
from reading_tracker.domain.enums import CoverageStatus, SessionStatus, TrackingQuality
from reading_tracker.domain.interfaces import AppSettingsRecord
from reading_tracker.domain.value_objects import (
    CalibrationMetrics,
    CalibrationProfile,
    CameraConfigSnapshot,
    ViewportDimensions,
)
from reading_tracker.infrastructure.database.models import (
    CalibrationRow,
    DocumentRow,
    ParagraphProgressRow,
    SessionRow,
    SettingsRow,
)
from reading_tracker.shared.types import utc_now

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy import Engine


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class SqlAlchemyDocumentRepository:
    """SQLAlchemy-backed DocumentRepository."""

    def __init__(self, engine: Engine) -> None:
        self._session_factory = sessionmaker(bind=engine, future=True, expire_on_commit=False)

    def save(self, document: ReadingDocument, *, persist_text: bool = False) -> None:
        structure_json: str | None = None
        if persist_text:
            structure_json = json.dumps(
                {
                    "paragraphs": [
                        {
                            "paragraph_index": p.paragraph_index,
                            "text": p.text,
                            "starting_word_index": p.starting_word_index,
                            "ending_word_index": p.ending_word_index,
                        }
                        for p in document.paragraphs
                    ],
                    "words": [
                        {
                            "word_index": w.word_index,
                            "paragraph_index": w.paragraph_index,
                            "text": w.text,
                            "start_offset": w.start_offset,
                            "end_offset": w.end_offset,
                        }
                        for w in document.words
                    ],
                }
            )

        with self._session_factory() as db:
            existing = db.get(DocumentRow, document.id)
            if existing is None:
                row = DocumentRow(
                    id=document.id,
                    url=document.url,
                    title=document.title,
                    word_count=document.word_count,
                    paragraph_count=document.paragraph_count,
                    sentence_count=document.sentence_count,
                    estimated_reading_seconds=document.estimated_reading_seconds,
                    reading_speed_wpm=document.reading_speed_wpm,
                    average_sentence_length=document.average_sentence_length,
                    complexity_score=document.complexity_score,
                    content_hash=document.content_hash,
                    created_at=_ensure_utc(document.extracted_at),
                    optional_structure_json=structure_json,
                )
                db.add(row)
            else:
                existing.url = document.url
                existing.title = document.title
                existing.word_count = document.word_count
                existing.paragraph_count = document.paragraph_count
                existing.sentence_count = document.sentence_count
                existing.estimated_reading_seconds = document.estimated_reading_seconds
                existing.reading_speed_wpm = document.reading_speed_wpm
                existing.average_sentence_length = document.average_sentence_length
                existing.complexity_score = document.complexity_score
                existing.content_hash = document.content_hash
                if persist_text:
                    existing.optional_structure_json = structure_json
            db.commit()

    def get_by_id(self, document_id: str) -> ReadingDocument | None:
        with self._session_factory() as db:
            row = db.get(DocumentRow, document_id)
            return self._to_entity(row) if row is not None else None

    def get_by_content_hash(self, content_hash: str) -> ReadingDocument | None:
        with self._session_factory() as db:
            stmt = select(DocumentRow).where(DocumentRow.content_hash == content_hash).limit(1)
            row = db.scalars(stmt).first()
            return self._to_entity(row) if row is not None else None

    def list_recent(self, *, limit: int = 20) -> Sequence[ReadingDocument]:
        with self._session_factory() as db:
            stmt = select(DocumentRow).order_by(desc(DocumentRow.created_at)).limit(limit)
            rows = db.scalars(stmt).all()
            return [self._to_entity(r) for r in rows]

    @staticmethod
    def _to_entity(row: DocumentRow) -> ReadingDocument:
        paragraphs: list[ReadingParagraph] = []
        words: list[ReadingWord] = []
        if row.optional_structure_json:
            parsed = json.loads(row.optional_structure_json)
            for p in parsed.get("paragraphs", []):
                paragraphs.append(
                    ReadingParagraph(
                        id=f"{row.id}_p{p['paragraph_index']}",
                        document_id=row.id,
                        paragraph_index=int(p["paragraph_index"]),
                        text=str(p["text"]),
                        starting_word_index=int(p["starting_word_index"]),
                        ending_word_index=int(p["ending_word_index"]),
                    )
                )
            for w in parsed.get("words", []):
                words.append(
                    ReadingWord(
                        id=f"{row.id}_w{w['word_index']}",
                        document_id=row.id,
                        paragraph_index=int(w["paragraph_index"]),
                        word_index=int(w["word_index"]),
                        text=str(w["text"]),
                        start_offset=int(w["start_offset"]),
                        end_offset=int(w["end_offset"]),
                    )
                )

        return ReadingDocument(
            id=row.id,
            title=row.title,
            url=row.url,
            word_count=row.word_count,
            paragraph_count=row.paragraph_count,
            sentence_count=row.sentence_count,
            estimated_reading_seconds=row.estimated_reading_seconds,
            reading_speed_wpm=row.reading_speed_wpm,
            extracted_at=_ensure_utc(row.created_at),
            content_hash=row.content_hash,
            average_sentence_length=row.average_sentence_length,
            complexity_score=row.complexity_score,
            paragraphs=paragraphs,
            words=words,
        )


class SqlAlchemySessionRepository:
    """SQLAlchemy-backed SessionRepository."""

    def __init__(self, engine: Engine) -> None:
        self._session_factory = sessionmaker(bind=engine, future=True, expire_on_commit=False)

    def save_session(self, session: ReadingSession) -> None:
        with self._session_factory() as db:
            existing = db.get(SessionRow, session.id)
            ended_at = _ensure_utc(session.ended_at) if session.ended_at is not None else None
            if existing is None:
                row = SessionRow(
                    id=session.id,
                    document_id=session.document_id,
                    calibration_id=session.calibration_id,
                    started_at=_ensure_utc(session.started_at),
                    ended_at=ended_at,
                    active_duration=session.active_duration,
                    total_duration=session.total_duration,
                    away_duration=session.away_duration,
                    paused_duration=session.paused_duration,
                    current_reading_speed=session.current_reading_speed,
                    estimated_coverage=session.estimated_coverage,
                    tracking_quality=session.tracking_quality.value,
                    status=session.status.value,
                )
                db.add(row)
            else:
                existing.calibration_id = session.calibration_id
                existing.ended_at = ended_at
                existing.active_duration = session.active_duration
                existing.total_duration = session.total_duration
                existing.away_duration = session.away_duration
                existing.paused_duration = session.paused_duration
                existing.current_reading_speed = session.current_reading_speed
                existing.estimated_coverage = session.estimated_coverage
                existing.tracking_quality = session.tracking_quality.value
                existing.status = session.status.value
            db.commit()

    def get_session(self, session_id: str) -> ReadingSession | None:
        with self._session_factory() as db:
            row = db.get(SessionRow, session_id)
            return self._to_entity(row) if row is not None else None

    def list_sessions(self, *, limit: int = 50) -> Sequence[ReadingSession]:
        with self._session_factory() as db:
            stmt = select(SessionRow).order_by(desc(SessionRow.started_at)).limit(limit)
            rows = db.scalars(stmt).all()
            return [self._to_entity(r) for r in rows]

    def save_paragraph_progress(
        self, session_id: str, states: Sequence[ParagraphProgressState]
    ) -> None:
        with self._session_factory() as db:
            db.execute(
                delete(ParagraphProgressRow).where(ParagraphProgressRow.session_id == session_id)
            )
            for ps in states:
                db.add(
                    ParagraphProgressRow(
                        session_id=session_id,
                        paragraph_index=ps.paragraph_index,
                        total_words=ps.total_words,
                        covered_words=ps.covered_words,
                        coverage_status=ps.status.value,
                        coverage_percentage=round(ps.coverage_ratio * 100.0, 2),
                        first_visited_time=ps.first_visited_timestamp,
                        last_visited_time=ps.last_visited_timestamp,
                        revisit_count=ps.revisit_count,
                        tracking_confidence=ps.tracking_confidence,
                    )
                )
            db.commit()

    def get_paragraph_progress(self, session_id: str) -> Sequence[ParagraphProgressState]:
        with self._session_factory() as db:
            stmt = (
                select(ParagraphProgressRow)
                .where(ParagraphProgressRow.session_id == session_id)
                .order_by(ParagraphProgressRow.paragraph_index)
            )
            rows = db.scalars(stmt).all()
            return [
                ParagraphProgressState(
                    paragraph_index=r.paragraph_index,
                    total_words=r.total_words,
                    covered_words=r.covered_words,
                    coverage_ratio=min(1.0, max(0.0, r.coverage_percentage / 100.0)),
                    status=CoverageStatus(r.coverage_status),
                    first_visited_timestamp=r.first_visited_time,
                    last_visited_timestamp=r.last_visited_time,
                    revisit_count=r.revisit_count,
                    tracking_confidence=r.tracking_confidence,
                )
                for r in rows
            ]

    def delete_session(self, session_id: str) -> bool:
        with self._session_factory() as db:
            row = db.get(SessionRow, session_id)
            if row is None:
                return False
            db.delete(row)
            db.commit()
            return True

    def delete_all_history(self) -> int:
        with self._session_factory() as db:
            res = cast("CursorResult[Any]", db.execute(delete(SessionRow)))
            db.execute(delete(DocumentRow))
            db.commit()
            return int(res.rowcount or 0)

    @staticmethod
    def _to_entity(row: SessionRow) -> ReadingSession:
        return ReadingSession(
            id=row.id,
            document_id=row.document_id,
            started_at=_ensure_utc(row.started_at),
            ended_at=_ensure_utc(row.ended_at) if row.ended_at is not None else None,
            active_duration=row.active_duration,
            total_duration=row.total_duration,
            away_duration=row.away_duration,
            paused_duration=row.paused_duration,
            current_reading_speed=row.current_reading_speed,
            estimated_coverage=row.estimated_coverage,
            tracking_quality=TrackingQuality(row.tracking_quality),
            status=SessionStatus(row.status),
            calibration_id=row.calibration_id,
        )


class SqlAlchemyCalibrationRepository:
    """SQLAlchemy-backed CalibrationRepository."""

    def __init__(self, engine: Engine) -> None:
        self._session_factory = sessionmaker(bind=engine, future=True, expire_on_commit=False)

    def save(self, profile: CalibrationProfile) -> None:
        viewport_json = json.dumps(
            {
                "width": profile.viewport.width,
                "height": profile.viewport.height,
                "device_pixel_ratio": profile.viewport.device_pixel_ratio,
                "zoom_level": profile.viewport.zoom_level,
                "scroll_x": profile.viewport.scroll_x,
                "scroll_y": profile.viewport.scroll_y,
                "viewport_id": profile.viewport.viewport_id,
            }
        )
        reg_json = json.dumps(
            {
                "weights_x": list(profile.weights_x),
                "weights_y": list(profile.weights_y),
                "feature_mean": list(profile.feature_mean),
                "feature_std": list(profile.feature_std),
                "degree": profile.degree,
                "ridge_alpha": profile.ridge_alpha,
            }
        )
        metrics_json = json.dumps(
            {
                "mean_error_px": profile.metrics.mean_error_px,
                "median_error_px": profile.metrics.median_error_px,
                "p90_error_px": profile.metrics.p90_error_px,
                "max_error_px": profile.metrics.max_error_px,
                "valid_prediction_ratio": profile.metrics.valid_prediction_ratio,
                "confidence": profile.metrics.confidence,
                "quality": profile.metrics.quality.value,
                "validation_sample_count": profile.metrics.validation_sample_count,
            }
        )
        cam_json = json.dumps(
            {
                "camera_index": profile.camera_config.camera_index,
                "frame_width": profile.camera_config.frame_width,
                "frame_height": profile.camera_config.frame_height,
                "fps": profile.camera_config.fps,
            }
        )

        with self._session_factory() as db:
            db.add(
                CalibrationRow(
                    id=profile.id,
                    model_version=profile.model_version,
                    feature_extraction_version=profile.feature_extraction_version,
                    viewport_dimensions_json=viewport_json,
                    regression_parameters_json=reg_json,
                    validation_metrics_json=metrics_json,
                    camera_config_json=cam_json,
                    created_at=_ensure_utc(profile.calibrated_at),
                )
            )
            db.commit()

    def get_latest(self) -> CalibrationProfile | None:
        with self._session_factory() as db:
            stmt = select(CalibrationRow).order_by(desc(CalibrationRow.created_at)).limit(1)
            row = db.scalars(stmt).first()
            return self._to_profile(row) if row is not None else None

    def get_by_id(self, calibration_id: str) -> CalibrationProfile | None:
        with self._session_factory() as db:
            row = db.get(CalibrationRow, calibration_id)
            return self._to_profile(row) if row is not None else None

    def delete_all(self) -> int:
        with self._session_factory() as db:
            res = cast("CursorResult[Any]", db.execute(delete(CalibrationRow)))
            db.commit()
            return int(res.rowcount or 0)

    @staticmethod
    def _to_profile(row: CalibrationRow) -> CalibrationProfile:
        vp = json.loads(row.viewport_dimensions_json)
        reg = json.loads(row.regression_parameters_json)
        met = json.loads(row.validation_metrics_json)
        cam = json.loads(row.camera_config_json)
        return CalibrationProfile(
            id=row.id,
            model_version=row.model_version,
            feature_extraction_version=row.feature_extraction_version,
            viewport=ViewportDimensions(
                width=float(vp["width"]),
                height=float(vp["height"]),
                device_pixel_ratio=float(vp.get("device_pixel_ratio", 1.0)),
                zoom_level=float(vp.get("zoom_level", 1.0)),
                scroll_x=float(vp.get("scroll_x", 0.0)),
                scroll_y=float(vp.get("scroll_y", 0.0)),
                viewport_id=str(vp.get("viewport_id", "default")),
            ),
            calibrated_at=_ensure_utc(row.created_at),
            weights_x=tuple(float(v) for v in reg["weights_x"]),
            weights_y=tuple(float(v) for v in reg["weights_y"]),
            feature_mean=tuple(float(v) for v in reg["feature_mean"]),
            feature_std=tuple(float(v) for v in reg["feature_std"]),
            degree=int(reg["degree"]),
            ridge_alpha=float(reg["ridge_alpha"]),
            metrics=CalibrationMetrics(
                mean_error_px=float(met["mean_error_px"]),
                median_error_px=float(met["median_error_px"]),
                p90_error_px=float(met["p90_error_px"]),
                max_error_px=float(met["max_error_px"]),
                valid_prediction_ratio=float(met["valid_prediction_ratio"]),
                confidence=float(met["confidence"]),
                quality=TrackingQuality(met["quality"]),
                validation_sample_count=int(met["validation_sample_count"]),
            ),
            camera_config=CameraConfigSnapshot(
                camera_index=int(cam["camera_index"]),
                frame_width=int(cam["frame_width"]),
                frame_height=int(cam["frame_height"]),
                fps=int(cam["fps"]),
            ),
        )


class SqlAlchemySettingsRepository:
    """SQLAlchemy-backed SettingsRepository."""

    def __init__(self, engine: Engine) -> None:
        self._session_factory = sessionmaker(bind=engine, future=True, expire_on_commit=False)

    def load(self) -> AppSettingsRecord:
        with self._session_factory() as db:
            row = db.get(SettingsRow, 1)
            if row is None:
                return AppSettingsRecord()
            return AppSettingsRecord(
                preferred_reading_speed_wpm=row.preferred_reading_speed_wpm,
                camera_index=row.camera_index,
                camera_fps=row.camera_fps,
                calibration_point_duration_sec=row.calibration_point_duration_sec,
                min_calibration_confidence=row.min_calibration_confidence,
                retain_article_text=row.retain_article_text,
                enable_debug_traces=row.enable_debug_traces,
                show_camera_preview=row.show_camera_preview,
            )

    def save(self, settings: AppSettingsRecord) -> None:
        with self._session_factory() as db:
            row = db.get(SettingsRow, 1)
            if row is None:
                row = SettingsRow(id=1)
                db.add(row)
            row.preferred_reading_speed_wpm = settings.preferred_reading_speed_wpm
            row.camera_index = settings.camera_index
            row.camera_fps = settings.camera_fps
            row.calibration_point_duration_sec = settings.calibration_point_duration_sec
            row.min_calibration_confidence = settings.min_calibration_confidence
            row.retain_article_text = settings.retain_article_text
            row.enable_debug_traces = settings.enable_debug_traces
            row.show_camera_preview = settings.show_camera_preview
            row.updated_at = utc_now()
            db.commit()
