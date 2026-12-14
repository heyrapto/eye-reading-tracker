"""Strict Pydantic v2 contracts for the versioned local HTTP API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictSchema(BaseModel):
    """Base schema rejecting unknown extra fields at process boundaries."""

    model_config = ConfigDict(extra="forbid")


class ApiErrorDetail(StrictSchema):
    code: str
    message: str
    request_id: str


class ApiErrorResponse(StrictSchema):
    error: ApiErrorDetail


class HealthResponse(StrictSchema):
    status: Literal["ok"]
    api_version: str
    camera_state: str
    calibrated: bool
    extension_connected: bool


class PairRequest(StrictSchema):
    extension_id: str = Field(min_length=32, max_length=32, pattern=r"^[a-p]{32}$")
    pairing_code: str = Field(min_length=4, max_length=32)
    extension_version: str = Field(default="0.1.0", max_length=32)


class PairResponse(StrictSchema):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    api_version: str


class ViewportPayload(StrictSchema):
    width: float = Field(gt=0.0, le=20000.0)
    height: float = Field(gt=0.0, le=20000.0)
    device_pixel_ratio: float = Field(default=1.0, gt=0.0, le=10.0)
    zoom_level: float = Field(default=1.0, gt=0.1, le=10.0)
    scroll_x: float = Field(default=0.0, ge=-10000.0, le=1000000.0)
    scroll_y: float = Field(default=0.0, ge=-10000.0, le=1000000.0)
    viewport_id: str = Field(default="default", min_length=1, max_length=64)


class ParagraphPayload(StrictSchema):
    paragraph_index: int = Field(ge=0, le=100000)
    text: str = Field(min_length=1, max_length=200000)
    starting_word_index: int = Field(ge=0, le=5000000)
    ending_word_index: int = Field(ge=0, le=5000000)


class WordPayload(StrictSchema):
    word_index: int = Field(ge=0, le=5000000)
    paragraph_index: int = Field(ge=0, le=100000)
    text: str = Field(min_length=1, max_length=512)
    start_offset: int = Field(ge=0, le=5000000)
    end_offset: int = Field(ge=0, le=5000000)


class CreateDocumentRequest(StrictSchema):
    title: str = Field(min_length=1, max_length=512)
    url: str = Field(min_length=1, max_length=2048)
    paragraphs: list[ParagraphPayload] = Field(min_length=1, max_length=10000)
    words: list[WordPayload] = Field(default_factory=list, max_length=250000)
    viewport: ViewportPayload | None = None

    @field_validator("url")
    @classmethod
    def validate_url_scheme(cls, value: str) -> str:
        lowered = value.strip().lower()
        if not (
            lowered.startswith("http://")
            or lowered.startswith("https://")
            or lowered.startswith("file://")
        ):
            raise ValueError("Document URL must use http://, https://, or file:// scheme.")
        return value.strip()


class DocumentResponse(StrictSchema):
    document_id: str
    title: str
    url: str
    word_count: int
    paragraph_count: int
    sentence_count: int
    estimated_reading_seconds: float
    reading_speed_wpm: float
    average_sentence_length: float
    complexity_score: float
    extracted_at: datetime


class CreateSessionRequest(StrictSchema):
    document_id: str | None = Field(default=None, min_length=1, max_length=64)


class PatchSessionRequest(StrictSchema):
    action: Literal["pause", "resume", "stop", "abort"]


class SessionResponse(StrictSchema):
    session_id: str
    document_id: str
    status: str
    started_at: datetime
    ended_at: datetime | None
    active_duration: float
    total_duration: float
    current_reading_speed: float
    estimated_coverage: float
    tracking_quality: str
    tracking_status: str
    calibrated: bool


class WordGeometryPayload(StrictSchema):
    word_index: int = Field(ge=0, le=5000000)
    paragraph_index: int = Field(ge=0, le=100000)
    line_index: int = Field(ge=0, le=500000)
    x: float = Field(ge=-5000.0, le=20000.0)
    y: float = Field(ge=-5000.0, le=20000.0)
    width: float = Field(ge=0.0, le=10000.0)
    height: float = Field(ge=0.0, le=5000.0)
    viewport_id: str = Field(default="default", min_length=1, max_length=64)
    timestamp: float = Field(ge=0.0)


class LayoutUpdateRequest(StrictSchema):
    viewport: ViewportPayload
    words: list[WordGeometryPayload] = Field(max_length=50000)


class LayoutUpdateResponse(StrictSchema):
    accepted_words: int
    calibrated: bool


class SessionEventRequest(StrictSchema):
    event_type: Literal[
        "scroll",
        "resize",
        "zoom",
        "visibility_change",
        "manual_selection",
        "heartbeat",
    ]
    timestamp: float = Field(ge=0.0)
    viewport: ViewportPayload | None = None
    visible: bool | None = None


class SessionEventResponse(StrictSchema):
    acknowledged: bool
    session_status: str
    calibrated: bool


class ParagraphReportSchema(StrictSchema):
    paragraph_index: int
    status: str
    coverage_percentage: float
    revisit_count: int


class ReadingReportResponse(StrictSchema):
    session_id: str
    document_id: str
    article_title: str
    article_url: str
    total_words: int
    total_lines: int
    total_paragraphs: int
    estimated_reading_seconds: float
    actual_session_duration_seconds: float
    active_reading_duration_seconds: float
    away_duration_seconds: float
    estimated_reading_speed_wpm: float
    estimated_word_coverage_count: int
    estimated_word_coverage_ratio: float
    covered_lines_count: int
    covered_paragraphs_count: int
    potentially_skipped_paragraphs: list[int]
    revisited_paragraphs: list[int]
    revisit_event_count: int
    tracking_quality: str
    calibration_confidence: float | None
    calibration_quality: str
    generated_at: datetime
    paragraph_summaries: list[ParagraphReportSchema]
    disclaimer: str


class CalibrationTargetSchema(StrictSchema):
    point_index: int
    norm_x: float
    norm_y: float
    target_x: float
    target_y: float
    is_validation: bool


class StartCalibrationRequest(StrictSchema):
    viewport: ViewportPayload
    include_validation_points: bool = True


class SelectCalibrationPointRequest(StrictSchema):
    point_index: int = Field(ge=0, le=32)


class CalibrationStateResponse(StrictSchema):
    active: bool
    current_point_index: int
    collected_valid_samples: int
    required_samples_per_point: int
    rejected_samples: int
    point_ready: bool
    live_issue: str | None
    error_message: str | None
    targets: list[CalibrationTargetSchema]
    calibrated: bool
    calibration_quality: str | None
    calibration_confidence: float | None
    mean_error_px: float | None


class ActiveStateResponse(StrictSchema):
    extension_connected: bool
    camera_state: str
    os_permission_status: str
    calibrated: bool
    tracking_status: str
    document: DocumentResponse | None
    session: SessionResponse | None
    calibration_active: bool


class CameraStatusResponse(StrictSchema):
    camera_state: str
    camera_error: str | None
    os_permission_status: str
    running: bool
    preview_enabled: bool
    face_detected: bool
    face_count: int
    blink_detected: bool
    eye_visibility: float
    lighting_score: float


class LiveTrackingResponse(StrictSchema):
    session_id: str
    status: str
    tracking_status: str
    calibrated: bool
    current_word_index: int | None
    current_paragraph_index: int | None
    gaze_x: float | None
    gaze_y: float | None
    gaze_valid: bool
    estimated_coverage: float
    current_reading_speed: float


class CameraPreviewToggleRequest(StrictSchema):
    enabled: bool


class CameraPreviewFrameResponse(StrictSchema):
    available: bool
    image_data_url: str | None = None


class SettingsSchema(StrictSchema):
    preferred_reading_speed_wpm: float = Field(ge=60.0, le=800.0)
    camera_index: int = Field(ge=0, le=8)
    camera_fps: int = Field(ge=5, le=30)
    calibration_point_duration_sec: float = Field(ge=0.5, le=5.0)
    min_calibration_confidence: float = Field(ge=0.1, le=1.0)
    retain_article_text: bool
    enable_debug_traces: bool
    show_camera_preview: bool


class LiveGazeSchema(StrictSchema):
    x: float
    y: float
    confidence: float
    tracking_valid: bool
    status: str


class LiveFeaturesSchema(StrictSchema):
    face_detected: bool
    face_count: int
    blink_detected: bool
    mean_ear: float
    eye_visibility: float
    lighting_score: float


class PreviewWordSchema(StrictSchema):
    word_index: int
    paragraph_index: int
    text: str
    covered: bool
    is_current: bool


class LiveProgressSchema(StrictSchema):
    covered_words: int
    total_words: int
    covered_lines: int
    total_lines: int
    covered_paragraphs: int
    total_paragraphs: int
    current_word_index: int | None
    current_paragraph_index: int | None
    skipped_candidates: list[int]
    revisit_count: int
    away_duration_seconds: float
    overall_coverage_ratio: float
    paragraph_summaries: list[ParagraphReportSchema]
    preview_words: list[PreviewWordSchema]


class CalibrationSummarySchema(StrictSchema):
    calibration_id: str
    quality: str
    confidence: float
    mean_error_px: float
    median_error_px: float
    p90_error_px: float
    validation_sample_count: int
    calibrated_at: datetime


class HistoryItemSchema(StrictSchema):
    session_id: str
    document_id: str
    title: str
    url: str
    status: str
    started_at: datetime
    ended_at: datetime | None
    active_duration: float
    total_duration: float
    estimated_coverage: float
    current_reading_speed: float
    tracking_quality: str


class PacePointSchema(StrictSchema):
    label: str
    reading_wpm: float
    baseline_wpm: float
    coverage_pct: float


class HeatmapCellSchema(StrictSchema):
    day: str
    slot: str
    minutes: float
    level: int


class UiOverviewResponse(StrictSchema):
    api_base_url: str
    pairing_code: str
    extension_connected: bool
    camera: CameraStatusResponse
    calibrated: bool
    calibration_active: bool
    calibration_state: CalibrationStateResponse
    calibration_profile: CalibrationSummarySchema | None
    tracking_status: str
    viewport: ViewportPayload | None
    latest_gaze: LiveGazeSchema | None
    latest_features: LiveFeaturesSchema | None
    document: DocumentResponse | None
    session: SessionResponse | None
    progress: LiveProgressSchema | None
    settings: SettingsSchema
    history: list[HistoryItemSchema]
    pace_series: list[PacePointSchema]
    activity_heatmap: list[HeatmapCellSchema]
