"""SQLAlchemy ORM models for local SQLite persistence."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utc_now() -> datetime:
    return datetime.now(tz=UTC)


class Base(DeclarativeBase):
    """Base declarative class for Reading Tracker ORM tables."""


class SchemaMigrationRow(Base):
    """Tracks applied schema migration versions."""

    __tablename__ = "schema_migrations"

    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class DocumentRow(Base):
    """Persisted article metadata and content hash (text omitted by default)."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    paragraph_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sentence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_reading_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    reading_speed_wpm: Mapped[float] = mapped_column(Float, nullable=False, default=200.0)
    average_sentence_length: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    complexity_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    # Only populated if the user explicitly opts in to retaining article text
    optional_structure_json: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)


class SessionRow(Base):
    """Persisted reading session record."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    calibration_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    active_duration: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_duration: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    away_duration: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    paused_duration: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    current_reading_speed: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    estimated_coverage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    tracking_quality: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)


class ParagraphProgressRow(Base):
    """Per-paragraph reading progression aggregated for a session."""

    __tablename__ = "paragraph_progress"
    __table_args__ = (UniqueConstraint("session_id", "paragraph_index", name="uq_session_para"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    paragraph_index: Mapped[int] = mapped_column(Integer, nullable=False)
    total_words: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    covered_words: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    coverage_status: Mapped[str] = mapped_column(String(32), nullable=False)
    coverage_percentage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    first_visited_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_visited_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    revisit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tracking_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class CalibrationRow(Base):
    """Persisted versioned eye-tracking calibration profile."""

    __tablename__ = "calibrations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    feature_extraction_version: Mapped[str] = mapped_column(String(64), nullable=False)
    viewport_dimensions_json: Mapped[str] = mapped_column(Text, nullable=False)
    regression_parameters_json: Mapped[str] = mapped_column(Text, nullable=False)
    validation_metrics_json: Mapped[str] = mapped_column(Text, nullable=False)
    camera_config_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class SettingsRow(Base):
    """Persisted user preferences (singleton row id=1)."""

    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    preferred_reading_speed_wpm: Mapped[float] = mapped_column(Float, nullable=False, default=200.0)
    camera_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    camera_fps: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    calibration_point_duration_sec: Mapped[float] = mapped_column(
        Float, nullable=False, default=1.4
    )
    min_calibration_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.35)
    retain_article_text: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    enable_debug_traces: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    show_camera_preview: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
