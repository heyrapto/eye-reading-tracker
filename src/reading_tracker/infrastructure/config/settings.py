"""Centralized application configuration with development and production profiles."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from reading_tracker.shared.constants import (
    CALIBRATION_MODEL_VERSION,
    CALIBRATION_POINT_COUNT,
    DEFAULT_API_HOST,
    DEFAULT_API_PORT,
    DEFAULT_CAMERA_FPS,
    DEFAULT_CAMERA_INDEX,
    DEFAULT_FIXATION_DISPERSION_PX,
    DEFAULT_FIXATION_MAX_GAP_SEC,
    DEFAULT_FIXATION_MIN_DURATION_SEC,
    DEFAULT_LINE_TOLERANCE_PX,
    DEFAULT_PARAGRAPH_COVERED_THRESHOLD,
    DEFAULT_PARAGRAPH_PARTIAL_THRESHOLD,
    DEFAULT_READING_SPEED_WPM,
    DEFAULT_WORD_HIT_RADIUS_PX,
    FEATURE_EXTRACTION_VERSION,
    FRAME_QUEUE_MAX_SIZE,
    MAX_PAYLOAD_BYTES,
    MIN_CALIBRATION_CONFIDENCE,
    RATE_LIMIT_REQUESTS_PER_MINUTE,
)


def default_data_dir() -> Path:
    """Return the user-scoped local application data directory."""
    return Path.home() / "Library" / "Application Support" / "ReadingTracker"


def default_models_dir() -> Path:
    """Return the repository or application models directory."""
    package_root = Path(__file__).resolve().parents[4]
    repo_models = package_root / "models"
    if repo_models.exists():
        return repo_models
    return default_data_dir() / "models"


class AppConfig(BaseSettings):
    """Application settings loaded from environment variables or defaults."""

    model_config = SettingsConfigDict(
        env_prefix="READING_TRACKER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "production", "test"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Storage paths
    data_dir: Path = Field(default_factory=default_data_dir)
    database_path: Path | None = None
    token_file_path: Path | None = None
    models_dir: Path = Field(default_factory=default_models_dir)
    face_landmarker_model_filename: str = "face_landmarker.task"

    # Local API settings (always loopback)
    api_host: str = DEFAULT_API_HOST
    api_port: int = DEFAULT_API_PORT
    api_token: str | None = None
    allowed_extension_ids: tuple[str, ...] = ()
    max_payload_bytes: int = MAX_PAYLOAD_BYTES
    rate_limit_per_minute: int = RATE_LIMIT_REQUESTS_PER_MINUTE

    # Camera and computer vision
    camera_index: int = DEFAULT_CAMERA_INDEX
    camera_fps: int = DEFAULT_CAMERA_FPS
    camera_width: int = 1280
    camera_height: int = 720
    frame_queue_max_size: int = FRAME_QUEUE_MAX_SIZE
    min_face_confidence: float = 0.45
    min_eye_visibility: float = 0.40
    blink_ear_threshold: float = 0.19

    # Calibration & gaze mapping
    calibration_model_version: str = CALIBRATION_MODEL_VERSION
    feature_extraction_version: str = FEATURE_EXTRACTION_VERSION
    calibration_point_count: int = CALIBRATION_POINT_COUNT
    calibration_point_duration_sec: float = 1.4
    calibration_settle_sec: float = 0.30
    calibration_polynomial_degree: int = 2
    calibration_ridge_alpha: float = 1.0
    min_calibration_confidence: float = MIN_CALIBRATION_CONFIDENCE
    good_calibration_error_px: float = 80.0
    fair_calibration_error_px: float = 160.0

    # Gaze filtering
    gaze_ema_alpha: float = 0.35
    gaze_max_velocity_px_per_sec: float = 2600.0
    gaze_outlier_jump_px: float = 450.0

    # Reading progression & fixation detection
    default_reading_speed_wpm: float = DEFAULT_READING_SPEED_WPM
    fixation_min_duration_sec: float = DEFAULT_FIXATION_MIN_DURATION_SEC
    fixation_dispersion_px: float = DEFAULT_FIXATION_DISPERSION_PX
    fixation_max_gap_sec: float = DEFAULT_FIXATION_MAX_GAP_SEC
    word_hit_radius_px: float = DEFAULT_WORD_HIT_RADIUS_PX
    line_tolerance_px: float = DEFAULT_LINE_TOLERANCE_PX
    paragraph_covered_threshold: float = DEFAULT_PARAGRAPH_COVERED_THRESHOLD
    paragraph_partial_threshold: float = DEFAULT_PARAGRAPH_PARTIAL_THRESHOLD

    # Privacy defaults
    retain_article_text_by_default: bool = False
    enable_opt_in_debug_traces: bool = False

    def resolved_database_path(self) -> Path:
        """Return concrete SQLite database file path."""
        if self.database_path is not None:
            return self.database_path
        return self.data_dir / "reading_tracker.db"

    def resolved_token_path(self) -> Path:
        """Return concrete local API token file path."""
        if self.token_file_path is not None:
            return self.token_file_path
        return self.data_dir / "api_token"

    def resolved_face_landmarker_model_path(self) -> Path:
        """Return path to the MediaPipe Face Landmarker .task bundle."""
        return self.models_dir / self.face_landmarker_model_filename

    def ensure_loopback_host(self) -> str:
        """Validate that the API host is strictly loopback (never 0.0.0.0)."""
        if self.api_host not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError(f"Local API host must be a loopback address, got {self.api_host!r}")
        return self.api_host
