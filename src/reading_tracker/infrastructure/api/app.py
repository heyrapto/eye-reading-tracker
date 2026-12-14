"""FastAPI application factory, thin controllers, middleware, and structured errors."""

from __future__ import annotations

import base64
import logging
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

import cv2
import numpy as np
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from reading_tracker.domain.enums import CameraState
from reading_tracker.domain.interfaces import AppSettingsRecord
from reading_tracker.domain.value_objects import ViewportDimensions, WordGeometry
from reading_tracker.infrastructure.api.auth import (
    SlidingWindowRateLimiter,
    TokenAndPairingManager,
    make_auth_dependency,
)
from reading_tracker.infrastructure.api.schemas import (
    ActiveStateResponse,
    ApiErrorDetail,
    ApiErrorResponse,
    CalibrationStateResponse,
    CalibrationSummarySchema,
    CalibrationTargetSchema,
    CameraPreviewFrameResponse,
    CameraPreviewToggleRequest,
    CameraStatusResponse,
    CreateDocumentRequest,
    CreateSessionRequest,
    DocumentResponse,
    HealthResponse,
    HeatmapCellSchema,
    HistoryItemSchema,
    LayoutUpdateRequest,
    LayoutUpdateResponse,
    LiveFeaturesSchema,
    LiveGazeSchema,
    LiveProgressSchema,
    LiveTrackingResponse,
    PacePointSchema,
    PairRequest,
    PairResponse,
    ParagraphReportSchema,
    PatchSessionRequest,
    PreviewWordSchema,
    ReadingReportResponse,
    SelectCalibrationPointRequest,
    SessionEventRequest,
    SessionEventResponse,
    SessionResponse,
    SettingsSchema,
    StartCalibrationRequest,
    UiOverviewResponse,
    ViewportPayload,
)
from reading_tracker.infrastructure.camera.permissions import (
    get_camera_authorization_status,
    open_macos_camera_privacy_settings,
)
from reading_tracker.reading.analysis import ExtractedParagraphInput, ExtractedWordInput
from reading_tracker.shared.constants import API_PREFIX, API_VERSION
from reading_tracker.shared.exceptions import (
    CalibrationError,
    CameraError,
    NotFoundError,
    ReadingTrackerError,
    ValidationError,
)

if TYPE_CHECKING:
    from starlette.middleware.base import RequestResponseEndpoint

    from reading_tracker.application.services import (
        CalibrationService,
        HistoryAndSettingsService,
        ReadingSessionCoordinator,
    )
    from reading_tracker.domain.entities import ReadingDocument, ReadingReport, ReadingSession
    from reading_tracker.infrastructure.config import AppConfig
    from reading_tracker.vision.camera import CameraVisionWorker

logger = logging.getLogger(__name__)


def _to_document_response(doc: ReadingDocument) -> DocumentResponse:
    return DocumentResponse(
        document_id=doc.id,
        title=doc.title,
        url=doc.url,
        word_count=doc.word_count,
        paragraph_count=doc.paragraph_count,
        sentence_count=doc.sentence_count,
        estimated_reading_seconds=doc.estimated_reading_seconds,
        reading_speed_wpm=doc.reading_speed_wpm,
        average_sentence_length=doc.average_sentence_length,
        complexity_score=doc.complexity_score,
        extracted_at=doc.extracted_at,
    )


def _to_session_response(
    sess: ReadingSession,
    *,
    tracking_status: str,
    calibrated: bool,
) -> SessionResponse:
    return SessionResponse(
        session_id=sess.id,
        document_id=sess.document_id,
        status=sess.status.value,
        started_at=sess.started_at,
        ended_at=sess.ended_at,
        active_duration=sess.active_duration,
        total_duration=sess.total_duration,
        current_reading_speed=sess.current_reading_speed,
        estimated_coverage=sess.estimated_coverage,
        tracking_quality=sess.tracking_quality.value,
        tracking_status=tracking_status,
        calibrated=calibrated,
    )


def _to_report_response(report: ReadingReport) -> ReadingReportResponse:
    return ReadingReportResponse(
        session_id=report.session_id,
        document_id=report.document_id,
        article_title=report.article_title,
        article_url=report.article_url,
        total_words=report.total_words,
        total_lines=report.total_lines,
        total_paragraphs=report.total_paragraphs,
        estimated_reading_seconds=report.estimated_reading_seconds,
        actual_session_duration_seconds=report.actual_session_duration_seconds,
        active_reading_duration_seconds=report.active_reading_duration_seconds,
        away_duration_seconds=report.away_duration_seconds,
        estimated_reading_speed_wpm=report.estimated_reading_speed_wpm,
        estimated_word_coverage_count=report.estimated_word_coverage_count,
        estimated_word_coverage_ratio=report.estimated_word_coverage_ratio,
        covered_lines_count=report.covered_lines_count,
        covered_paragraphs_count=report.covered_paragraphs_count,
        potentially_skipped_paragraphs=list(report.potentially_skipped_paragraphs),
        revisited_paragraphs=list(report.revisited_paragraphs),
        revisit_event_count=report.revisit_event_count,
        tracking_quality=report.tracking_quality.value,
        calibration_confidence=report.calibration_confidence,
        calibration_quality=report.calibration_quality.value,
        generated_at=report.generated_at,
        paragraph_summaries=[
            ParagraphReportSchema(
                paragraph_index=p.paragraph_index,
                status=p.status.value,
                coverage_percentage=p.coverage_percentage,
                revisit_count=p.revisit_count,
            )
            for p in report.paragraph_summaries
        ],
        disclaimer=report.disclaimer,
    )


def create_api_app(
    *,
    config: AppConfig,
    coordinator: ReadingSessionCoordinator,
    calibration_service: CalibrationService,
    auth_manager: TokenAndPairingManager,
    camera_worker: CameraVisionWorker | None = None,
    history_service: HistoryAndSettingsService | None = None,
) -> FastAPI:
    """Create the local authenticated FastAPI application."""
    app = FastAPI(
        title="Reading Tracker Local API",
        version="0.1.0",
        docs_url="/docs" if config.environment == "development" else None,
        redoc_url=None,
    )

    rate_limiter = SlidingWindowRateLimiter(config.rate_limit_per_minute)
    require_auth = make_auth_dependency(auth_manager, rate_limiter)

    # Strict extension-origin CORS (never wildcard '*')
    if config.allowed_extension_ids:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[
                *(f"chrome-extension://{eid}" for eid in config.allowed_extension_ids),
                f"http://{config.api_host}:{config.api_port}",
                f"http://localhost:{config.api_port}",
            ],
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        )
    else:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[
                f"http://{config.api_host}:{config.api_port}",
                f"http://localhost:{config.api_port}",
            ],
            allow_origin_regex=r"^chrome-extension://[a-p]{32}$",
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        )

    @app.middleware("http")
    async def request_guard_middleware(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid4().hex[:16]
        request.state.request_id = request_id

        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > config.max_payload_bytes:
                    payload = ApiErrorResponse(
                        error=ApiErrorDetail(
                            code="payload_too_large",
                            message=f"Request exceeds max size of {config.max_payload_bytes} bytes.",
                            request_id=request_id,
                        )
                    )
                    return JSONResponse(
                        status_code=413,
                        content=payload.model_dump(),
                        headers={"X-Request-ID": request_id},
                    )
            except ValueError:
                pass

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        req_id = getattr(request.state, "request_id", "unknown")
        payload = ApiErrorResponse(
            error=ApiErrorDetail(
                code=f"http_{exc.status_code}",
                message=str(exc.detail),
                request_id=req_id,
            )
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=payload.model_dump(),
            headers={"X-Request-ID": req_id},
        )

    @app.exception_handler(NotFoundError)
    async def not_found_handler(request: Request, exc: NotFoundError) -> JSONResponse:
        req_id = getattr(request.state, "request_id", "unknown")
        payload = ApiErrorResponse(
            error=ApiErrorDetail(code=exc.code, message=exc.message, request_id=req_id)
        )
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=payload.model_dump(),
            headers={"X-Request-ID": req_id},
        )

    @app.exception_handler(ValidationError)
    async def validation_handler(request: Request, exc: ValidationError) -> JSONResponse:
        req_id = getattr(request.state, "request_id", "unknown")
        payload = ApiErrorResponse(
            error=ApiErrorDetail(code=exc.code, message=exc.message, request_id=req_id)
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=payload.model_dump(),
            headers={"X-Request-ID": req_id},
        )

    @app.exception_handler(CalibrationError)
    async def calibration_handler(request: Request, exc: CalibrationError) -> JSONResponse:
        req_id = getattr(request.state, "request_id", "unknown")
        payload = ApiErrorResponse(
            error=ApiErrorDetail(code=exc.code, message=exc.message, request_id=req_id)
        )
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=payload.model_dump(),
            headers={"X-Request-ID": req_id},
        )

    @app.exception_handler(ReadingTrackerError)
    async def domain_error_handler(request: Request, exc: ReadingTrackerError) -> JSONResponse:
        req_id = getattr(request.state, "request_id", "unknown")
        payload = ApiErrorResponse(
            error=ApiErrorDetail(code=exc.code, message=exc.message, request_id=req_id)
        )
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=payload.model_dump(),
            headers={"X-Request-ID": req_id},
        )

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        snap = coordinator.snapshot()
        return HealthResponse(
            status="ok",
            api_version=API_VERSION,
            camera_state=snap.camera_state.value,
            calibrated=snap.calibrated,
            extension_connected=snap.extension_connected,
        )

    @app.post(f"{API_PREFIX}/connection/pair", response_model=PairResponse)
    def pair_extension(
        body: PairRequest,
        origin: str | None = Header(default=None),
    ) -> PairResponse:
        rate_limiter.check()
        auth_manager.validate_origin(origin)
        token = auth_manager.pair_extension(
            extension_id=body.extension_id,
            pairing_code=body.pairing_code,
        )
        coordinator.record_extension_heartbeat()
        return PairResponse(access_token=token, api_version=API_VERSION)

    @app.get(
        f"{API_PREFIX}/session/active",
        response_model=ActiveStateResponse,
        dependencies=[Depends(require_auth)],
    )
    def get_active_state() -> ActiveStateResponse:
        coordinator.record_extension_heartbeat()
        snap = coordinator.snapshot()
        cal_state = calibration_service.get_state()
        return ActiveStateResponse(
            extension_connected=snap.extension_connected,
            camera_state=snap.camera_state.value,
            os_permission_status=get_camera_authorization_status(),
            calibrated=snap.calibrated,
            tracking_status=snap.tracking_status.value,
            document=_to_document_response(snap.document) if snap.document is not None else None,
            session=(
                _to_session_response(
                    snap.session,
                    tracking_status=snap.tracking_status.value,
                    calibrated=snap.calibrated,
                )
                if snap.session is not None
                else None
            ),
            calibration_active=cal_state.active,
        )

    @app.post(
        f"{API_PREFIX}/documents",
        response_model=DocumentResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_auth)],
    )
    def register_document(body: CreateDocumentRequest) -> DocumentResponse:
        vp = (
            ViewportDimensions(
                width=body.viewport.width,
                height=body.viewport.height,
                device_pixel_ratio=body.viewport.device_pixel_ratio,
                zoom_level=body.viewport.zoom_level,
                scroll_x=body.viewport.scroll_x,
                scroll_y=body.viewport.scroll_y,
                viewport_id=body.viewport.viewport_id,
            )
            if body.viewport is not None
            else None
        )
        doc = coordinator.register_document(
            title=body.title,
            url=body.url,
            paragraphs=[
                ExtractedParagraphInput(
                    paragraph_index=p.paragraph_index,
                    text=p.text,
                    starting_word_index=p.starting_word_index,
                    ending_word_index=p.ending_word_index,
                )
                for p in body.paragraphs
            ],
            words=[
                ExtractedWordInput(
                    word_index=w.word_index,
                    paragraph_index=w.paragraph_index,
                    text=w.text,
                    start_offset=w.start_offset,
                    end_offset=w.end_offset,
                )
                for w in body.words
            ],
            viewport=vp,
        )
        return _to_document_response(doc)

    @app.get(
        f"{API_PREFIX}/documents/{{document_id}}",
        response_model=DocumentResponse,
        dependencies=[Depends(require_auth)],
    )
    def get_document(document_id: str) -> DocumentResponse:
        doc = coordinator.get_document(document_id)
        return _to_document_response(doc)

    @app.post(
        f"{API_PREFIX}/sessions",
        response_model=SessionResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_auth)],
    )
    def create_session(body: CreateSessionRequest) -> SessionResponse:
        coordinator.record_extension_heartbeat()
        session = coordinator.start_session(body.document_id)
        snap = coordinator.snapshot()
        return _to_session_response(
            session,
            tracking_status=snap.tracking_status.value,
            calibrated=snap.calibrated,
        )

    @app.get(
        f"{API_PREFIX}/sessions/{{session_id}}",
        response_model=SessionResponse,
        dependencies=[Depends(require_auth)],
    )
    def get_session(session_id: str) -> SessionResponse:
        session = coordinator.get_session(session_id)
        snap = coordinator.snapshot()
        return _to_session_response(
            session,
            tracking_status=snap.tracking_status.value,
            calibrated=snap.calibrated,
        )

    @app.patch(
        f"{API_PREFIX}/sessions/{{session_id}}",
        response_model=SessionResponse,
        dependencies=[Depends(require_auth)],
    )
    def patch_session(session_id: str, body: PatchSessionRequest) -> SessionResponse:
        coordinator.record_extension_heartbeat()
        if body.action == "pause":
            session = coordinator.pause_session(session_id)
        elif body.action == "resume":
            session = coordinator.resume_session(session_id)
        elif body.action == "stop":
            coordinator.stop_session(session_id, abort=False)
            session = coordinator.get_session(session_id)
        else:
            coordinator.stop_session(session_id, abort=True)
            session = coordinator.get_session(session_id)

        snap = coordinator.snapshot()
        return _to_session_response(
            session,
            tracking_status=snap.tracking_status.value,
            calibrated=snap.calibrated,
        )

    @app.post(
        f"{API_PREFIX}/sessions/{{session_id}}/layout",
        response_model=LayoutUpdateResponse,
        dependencies=[Depends(require_auth)],
    )
    def update_layout(session_id: str, body: LayoutUpdateRequest) -> LayoutUpdateResponse:
        vp = ViewportDimensions(
            width=body.viewport.width,
            height=body.viewport.height,
            device_pixel_ratio=body.viewport.device_pixel_ratio,
            zoom_level=body.viewport.zoom_level,
            scroll_x=body.viewport.scroll_x,
            scroll_y=body.viewport.scroll_y,
            viewport_id=body.viewport.viewport_id,
        )
        geometries = [
            WordGeometry(
                word_index=w.word_index,
                paragraph_index=w.paragraph_index,
                line_index=w.line_index,
                x=w.x,
                y=w.y,
                width=w.width,
                height=w.height,
                viewport_id=w.viewport_id,
                timestamp=w.timestamp,
            )
            for w in body.words
        ]
        coordinator.update_session_layout(session_id, viewport=vp, geometries=geometries)
        snap = coordinator.snapshot()
        return LayoutUpdateResponse(accepted_words=len(geometries), calibrated=snap.calibrated)

    @app.post(
        f"{API_PREFIX}/sessions/{{session_id}}/events",
        response_model=SessionEventResponse,
        dependencies=[Depends(require_auth)],
    )
    def post_session_event(session_id: str, body: SessionEventRequest) -> SessionEventResponse:
        coordinator.record_extension_heartbeat()
        session = coordinator.get_session(session_id)
        if body.viewport is not None:
            coordinator.update_viewport(
                ViewportDimensions(
                    width=body.viewport.width,
                    height=body.viewport.height,
                    device_pixel_ratio=body.viewport.device_pixel_ratio,
                    zoom_level=body.viewport.zoom_level,
                    scroll_x=body.viewport.scroll_x,
                    scroll_y=body.viewport.scroll_y,
                    viewport_id=body.viewport.viewport_id,
                )
            )
        snap = coordinator.snapshot()
        return SessionEventResponse(
            acknowledged=True,
            session_status=session.status.value,
            calibrated=snap.calibrated,
        )

    @app.get(
        f"{API_PREFIX}/sessions/{{session_id}}/report",
        response_model=ReadingReportResponse,
        dependencies=[Depends(require_auth)],
    )
    def get_session_report(session_id: str) -> ReadingReportResponse:
        report = coordinator.get_report(session_id)
        return _to_report_response(report)

    @app.get(
        f"{API_PREFIX}/sessions/{{session_id}}/live",
        response_model=LiveTrackingResponse,
        dependencies=[Depends(require_auth)],
    )
    def get_session_live(session_id: str) -> LiveTrackingResponse:
        session = coordinator.get_session(session_id)
        snap = coordinator.snapshot()
        prog = snap.progress
        gaze = snap.latest_gaze
        return LiveTrackingResponse(
            session_id=session.id,
            status=session.status.value,
            tracking_status=snap.tracking_status.value,
            calibrated=snap.calibrated,
            current_word_index=prog.current_word_index if prog is not None else None,
            current_paragraph_index=prog.current_paragraph_index if prog is not None else None,
            gaze_x=gaze.x if gaze is not None else None,
            gaze_y=gaze.y if gaze is not None else None,
            gaze_valid=bool(gaze.tracking_valid) if gaze is not None else False,
            estimated_coverage=session.estimated_coverage,
            current_reading_speed=session.current_reading_speed,
        )

    @app.get(
        f"{API_PREFIX}/calibration/state",
        response_model=CalibrationStateResponse,
        dependencies=[Depends(require_auth)],
    )
    def get_calibration_state() -> CalibrationStateResponse:
        return _calibration_state_response(calibration_service, coordinator)

    @app.post(
        f"{API_PREFIX}/calibration/start",
        response_model=CalibrationStateResponse,
        dependencies=[Depends(require_auth)],
    )
    def start_calibration(body: StartCalibrationRequest) -> CalibrationStateResponse:
        coordinator.record_extension_heartbeat()
        vp = ViewportDimensions(
            width=body.viewport.width,
            height=body.viewport.height,
            device_pixel_ratio=body.viewport.device_pixel_ratio,
            zoom_level=body.viewport.zoom_level,
            scroll_x=body.viewport.scroll_x,
            scroll_y=body.viewport.scroll_y,
            viewport_id=body.viewport.viewport_id,
        )
        coordinator.update_viewport(vp)
        calibration_service.start_calibration(
            vp, include_validation_points=body.include_validation_points
        )
        return _calibration_state_response(calibration_service, coordinator)

    @app.post(
        f"{API_PREFIX}/calibration/point",
        response_model=CalibrationStateResponse,
        dependencies=[Depends(require_auth)],
    )
    def select_calibration_point(body: SelectCalibrationPointRequest) -> CalibrationStateResponse:
        calibration_service.select_point(body.point_index)
        return _calibration_state_response(calibration_service, coordinator)

    @app.post(
        f"{API_PREFIX}/calibration/finish",
        response_model=CalibrationStateResponse,
        dependencies=[Depends(require_auth)],
    )
    def finish_calibration() -> CalibrationStateResponse:
        calibration_service.finish_calibration()
        return _calibration_state_response(calibration_service, coordinator)

    @app.post(
        f"{API_PREFIX}/calibration/cancel",
        response_model=CalibrationStateResponse,
        dependencies=[Depends(require_auth)],
    )
    def cancel_calibration() -> CalibrationStateResponse:
        calibration_service.cancel_calibration()
        return _calibration_state_response(calibration_service, coordinator)

    @app.get(
        f"{API_PREFIX}/camera/status",
        response_model=CameraStatusResponse,
        dependencies=[Depends(require_auth)],
    )
    def get_camera_status() -> CameraStatusResponse:
        return _camera_status_response(coordinator, camera_worker)

    @app.post(
        f"{API_PREFIX}/camera/start",
        response_model=CameraStatusResponse,
        dependencies=[Depends(require_auth)],
    )
    def start_camera() -> CameraStatusResponse:
        if camera_worker is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Camera worker is not configured.",
            )
        try:
            camera_worker.start()
        except CameraError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN
                if exc.code == "camera_permission_denied"
                else status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=exc.message,
            ) from exc
        return _camera_status_response(coordinator, camera_worker)

    @app.post(
        f"{API_PREFIX}/camera/stop",
        response_model=CameraStatusResponse,
        dependencies=[Depends(require_auth)],
    )
    def stop_camera() -> CameraStatusResponse:
        if camera_worker is not None:
            camera_worker.stop()
            coordinator.on_camera_state_changed(CameraState.STOPPED, None)
        return _camera_status_response(coordinator, camera_worker)

    @app.post(
        f"{API_PREFIX}/camera/open-privacy-settings",
        dependencies=[Depends(require_auth)],
    )
    def open_camera_settings() -> dict[str, bool]:
        open_macos_camera_privacy_settings()
        return {"opened": True}

    @app.post(
        f"{API_PREFIX}/camera/preview",
        response_model=CameraStatusResponse,
        dependencies=[Depends(require_auth)],
    )
    def toggle_camera_preview(body: CameraPreviewToggleRequest) -> CameraStatusResponse:
        if camera_worker is not None:
            camera_worker.set_preview_enabled(body.enabled)
        return _camera_status_response(coordinator, camera_worker)

    @app.get(
        f"{API_PREFIX}/camera/preview-frame",
        response_model=CameraPreviewFrameResponse,
        dependencies=[Depends(require_auth)],
    )
    def get_camera_preview_frame() -> CameraPreviewFrameResponse:
        if camera_worker is None or not camera_worker.is_running:
            return CameraPreviewFrameResponse(available=False)
        pkt = camera_worker.latest_packet
        if pkt is None or not isinstance(pkt.rgb_preview, np.ndarray):
            return CameraPreviewFrameResponse(available=False)
        bgr = cv2.cvtColor(pkt.rgb_preview, cv2.COLOR_RGB2BGR)
        ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 72])
        if not ok:
            return CameraPreviewFrameResponse(available=False)
        encoded = base64.b64encode(buf.tobytes()).decode("ascii")
        return CameraPreviewFrameResponse(
            available=True,
            image_data_url=f"data:image/jpeg;base64,{encoded}",
        )

    @app.get(
        f"{API_PREFIX}/ui/overview",
        response_model=UiOverviewResponse,
        dependencies=[Depends(require_auth)],
    )
    def get_ui_overview() -> UiOverviewResponse:
        return _build_ui_overview(
            config=config,
            coordinator=coordinator,
            calibration_service=calibration_service,
            auth_manager=auth_manager,
            camera_worker=camera_worker,
            history_service=history_service,
        )

    @app.post(
        f"{API_PREFIX}/ui/pairing/rotate",
        dependencies=[Depends(require_auth)],
    )
    def rotate_pairing() -> dict[str, str]:
        return {"pairing_code": auth_manager.rotate_pairing_code()}

    @app.delete(
        f"{API_PREFIX}/sessions/{{session_id}}",
        dependencies=[Depends(require_auth)],
    )
    def delete_session(session_id: str) -> dict[str, bool]:
        if history_service is None:
            return {"deleted": False}
        return {"deleted": history_service.delete_session(session_id)}

    @app.delete(
        f"{API_PREFIX}/history",
        dependencies=[Depends(require_auth)],
    )
    def clear_history() -> dict[str, int]:
        if history_service is None:
            return {"deleted_count": 0}
        return {"deleted_count": history_service.clear_all_history()}

    @app.delete(
        f"{API_PREFIX}/calibration",
        dependencies=[Depends(require_auth)],
    )
    def clear_calibration() -> dict[str, int]:
        calibration_service.cancel_calibration()
        if history_service is None:
            return {"deleted_count": 0}
        deleted = history_service.clear_calibrations()
        return {"deleted_count": deleted}

    @app.put(
        f"{API_PREFIX}/settings",
        response_model=SettingsSchema,
        dependencies=[Depends(require_auth)],
    )
    def update_settings(body: SettingsSchema) -> SettingsSchema:
        if history_service is None:
            return body
        record = AppSettingsRecord(
            preferred_reading_speed_wpm=body.preferred_reading_speed_wpm,
            camera_index=body.camera_index,
            camera_fps=body.camera_fps,
            calibration_point_duration_sec=body.calibration_point_duration_sec,
            min_calibration_confidence=body.min_calibration_confidence,
            retain_article_text=body.retain_article_text,
            enable_debug_traces=body.enable_debug_traces,
            show_camera_preview=body.show_camera_preview,
        )
        history_service.save_settings(record)
        if camera_worker is not None:
            camera_worker.set_preview_enabled(record.show_camera_preview)
        return body

    web_dist = Path(__file__).resolve().parents[2] / "presentation" / "web" / "dist"
    assets_dir = web_dist / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="ui-assets")

    @app.get("/", include_in_schema=False)
    def serve_desktop_ui() -> Response:
        index_file = web_dist / "index.html"
        if not index_file.exists():
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={"detail": "Desktop web UI bundle is not built."},
            )
        return FileResponse(index_file)

    return app


def _camera_status_response(
    coordinator: ReadingSessionCoordinator,
    camera_worker: CameraVisionWorker | None,
) -> CameraStatusResponse:
    snap = coordinator.snapshot()
    pkt = camera_worker.latest_packet if camera_worker is not None else None
    running = bool(camera_worker is not None and camera_worker.is_running)
    preview_enabled = bool(pkt is not None and pkt.rgb_preview is not None)
    return CameraStatusResponse(
        camera_state=snap.camera_state.value,
        camera_error=snap.camera_error,
        os_permission_status=get_camera_authorization_status(),
        running=running,
        preview_enabled=preview_enabled,
        face_detected=bool(pkt.features.face_detected) if pkt is not None else False,
        face_count=int(pkt.features.face_count) if pkt is not None else 0,
        blink_detected=bool(pkt.features.blink_detected) if pkt is not None else False,
        eye_visibility=float(pkt.features.eye_visibility) if pkt is not None else 0.0,
        lighting_score=float(pkt.features.lighting_score) if pkt is not None else 0.0,
    )


def _build_ui_overview(
    *,
    config: AppConfig,
    coordinator: ReadingSessionCoordinator,
    calibration_service: CalibrationService,
    auth_manager: TokenAndPairingManager,
    camera_worker: CameraVisionWorker | None,
    history_service: HistoryAndSettingsService | None,
) -> UiOverviewResponse:
    snap = coordinator.snapshot()
    cal_state = calibration_service.get_state()
    cal_profile = snap.calibration_profile
    pkt = camera_worker.latest_packet if camera_worker is not None else None
    settings_rec = (
        history_service.load_settings() if history_service is not None else AppSettingsRecord()
    )
    entries = list(history_service.list_recent_history(limit=30)) if history_service else []

    history_items = [
        HistoryItemSchema(
            session_id=e.session.id,
            document_id=e.session.document_id,
            title=e.document.title if e.document else e.session.document_id,
            url=e.document.url if e.document else "",
            status=e.session.status.value,
            started_at=e.session.started_at,
            ended_at=e.session.ended_at,
            active_duration=e.session.active_duration,
            total_duration=e.session.total_duration,
            estimated_coverage=e.session.estimated_coverage,
            current_reading_speed=e.session.current_reading_speed,
            tracking_quality=e.session.tracking_quality.value,
        )
        for e in entries
    ]

    # Real chronological pace series from actual sessions (newest last)
    chronological = list(reversed(entries[:12]))
    pace_series = [
        PacePointSchema(
            label=(
                e.document.title[:14] + "…"
                if e.document and len(e.document.title) > 15
                else (e.document.title if e.document else e.session.started_at.strftime("%b %d"))
            ),
            reading_wpm=round(e.session.current_reading_speed, 1),
            baseline_wpm=round(settings_rec.preferred_reading_speed_wpm, 1),
            coverage_pct=round(e.session.estimated_coverage * 100.0, 1),
        )
        for e in chronological
    ]

    # Real 7-day x 6-slot activity heatmap computed strictly from persisted session timestamps
    days = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    slots = ("9am", "12pm", "3pm", "6pm", "9pm", "12am")
    minutes_grid: dict[tuple[str, str], float] = {(d, s): 0.0 for d in days for s in slots}
    for e in entries:
        local_dt = e.session.started_at.astimezone()
        day_name = days[local_dt.weekday()]
        hour = local_dt.hour
        if hour < 6:
            slot_name = "12am"
        elif hour < 11:
            slot_name = "9am"
        elif hour < 14:
            slot_name = "12pm"
        elif hour < 17:
            slot_name = "3pm"
        elif hour < 20:
            slot_name = "6pm"
        else:
            slot_name = "9pm"
        minutes_grid[(day_name, slot_name)] += max(0.2, e.session.active_duration / 60.0)

    max_mins = max(minutes_grid.values()) if minutes_grid else 0.0
    activity_heatmap: list[HeatmapCellSchema] = []
    for s in slots:
        for d in days:
            mins = round(minutes_grid[(d, s)], 1)
            if mins <= 0.0 or max_mins <= 0.0:
                level = 0
            else:
                ratio = mins / max_mins
                level = 4 if ratio >= 0.75 else 3 if ratio >= 0.50 else 2 if ratio >= 0.25 else 1
            activity_heatmap.append(HeatmapCellSchema(day=d, slot=s, minutes=mins, level=level))

    prog = snap.progress
    preview_words: list[PreviewWordSchema] = []
    if prog is not None and snap.document is not None and snap.document.words:
        active_p = prog.current_paragraph_index if prog.current_paragraph_index is not None else 0
        para_words = [w for w in snap.document.words if w.paragraph_index == active_p]
        if not para_words:
            para_words = snap.document.words[:60]
        preview_words = [
            PreviewWordSchema(
                word_index=w.word_index,
                paragraph_index=w.paragraph_index,
                text=w.text,
                covered=w.word_index in prog.covered_words,
                is_current=w.word_index == prog.current_word_index,
            )
            for w in para_words[:80]
        ]

    live_progress = (
        LiveProgressSchema(
            covered_words=len(prog.covered_words),
            total_words=prog.total_words,
            covered_lines=len(prog.covered_lines),
            total_lines=prog.total_lines,
            covered_paragraphs=len(prog.covered_paragraphs),
            total_paragraphs=prog.total_paragraphs,
            current_word_index=prog.current_word_index,
            current_paragraph_index=prog.current_paragraph_index,
            skipped_candidates=list(prog.skipped_candidates),
            revisit_count=len(prog.revisited_sections),
            away_duration_seconds=snap.session.away_duration if snap.session else 0.0,
            overall_coverage_ratio=prog.overall_coverage_ratio,
            paragraph_summaries=[
                ParagraphReportSchema(
                    paragraph_index=ps.paragraph_index,
                    status=ps.status.value,
                    coverage_percentage=round(ps.coverage_ratio * 100.0, 1),
                    revisit_count=ps.revisit_count,
                )
                for ps in sorted(prog.paragraph_states.values(), key=lambda p: p.paragraph_index)
            ],
            preview_words=preview_words,
        )
        if prog is not None
        else None
    )

    return UiOverviewResponse(
        api_base_url=f"http://{config.api_host}:{config.api_port}",
        pairing_code=auth_manager.pairing_code,
        extension_connected=snap.extension_connected,
        camera=_camera_status_response(coordinator, camera_worker),
        calibrated=snap.calibrated,
        calibration_active=cal_state.active,
        calibration_state=_calibration_state_response(calibration_service, coordinator),
        calibration_profile=(
            CalibrationSummarySchema(
                calibration_id=cal_profile.id,
                quality=cal_profile.metrics.quality.value,
                confidence=cal_profile.metrics.confidence,
                mean_error_px=cal_profile.metrics.mean_error_px,
                median_error_px=cal_profile.metrics.median_error_px,
                p90_error_px=cal_profile.metrics.p90_error_px,
                validation_sample_count=cal_profile.metrics.validation_sample_count,
                calibrated_at=cal_profile.calibrated_at,
            )
            if cal_profile is not None
            else None
        ),
        tracking_status=snap.tracking_status.value,
        viewport=(
            ViewportPayload(
                width=snap.viewport.width,
                height=snap.viewport.height,
                device_pixel_ratio=snap.viewport.device_pixel_ratio,
                zoom_level=snap.viewport.zoom_level,
                scroll_x=snap.viewport.scroll_x,
                scroll_y=snap.viewport.scroll_y,
                viewport_id=snap.viewport.viewport_id,
            )
            if snap.viewport is not None
            else None
        ),
        latest_gaze=(
            LiveGazeSchema(
                x=snap.latest_gaze.x,
                y=snap.latest_gaze.y,
                confidence=snap.latest_gaze.confidence,
                tracking_valid=snap.latest_gaze.tracking_valid,
                status=snap.latest_gaze.status.value,
            )
            if snap.latest_gaze is not None
            else None
        ),
        latest_features=(
            LiveFeaturesSchema(
                face_detected=pkt.features.face_detected,
                face_count=pkt.features.face_count,
                blink_detected=pkt.features.blink_detected,
                mean_ear=pkt.features.mean_ear,
                eye_visibility=pkt.features.eye_visibility,
                lighting_score=pkt.features.lighting_score,
            )
            if pkt is not None
            else None
        ),
        document=_to_document_response(snap.document) if snap.document is not None else None,
        session=(
            _to_session_response(
                snap.session,
                tracking_status=snap.tracking_status.value,
                calibrated=snap.calibrated,
            )
            if snap.session is not None
            else None
        ),
        progress=live_progress,
        settings=SettingsSchema(
            preferred_reading_speed_wpm=settings_rec.preferred_reading_speed_wpm,
            camera_index=settings_rec.camera_index,
            camera_fps=settings_rec.camera_fps,
            calibration_point_duration_sec=settings_rec.calibration_point_duration_sec,
            min_calibration_confidence=settings_rec.min_calibration_confidence,
            retain_article_text=settings_rec.retain_article_text,
            enable_debug_traces=settings_rec.enable_debug_traces,
            show_camera_preview=settings_rec.show_camera_preview,
        ),
        history=history_items,
        pace_series=pace_series,
        activity_heatmap=activity_heatmap,
    )


def _calibration_state_response(
    calibration_service: CalibrationService,
    coordinator: ReadingSessionCoordinator,
) -> CalibrationStateResponse:
    state = calibration_service.get_state()
    snap = coordinator.snapshot()
    profile = state.last_profile

    live_issue = state.live_issue
    if state.active:
        if snap.camera_state != CameraState.RUNNING:
            live_issue = (
                snap.camera_error
                or "Camera is not running — enable camera access to continue calibration."
            )
        elif state.last_feature_age_sec is None or state.last_feature_age_sec > 1.2:
            live_issue = "Waiting for camera frames — ensure your webcam is unobstructed."

    return CalibrationStateResponse(
        active=state.active,
        current_point_index=state.current_point_index,
        collected_valid_samples=state.collected_valid_samples,
        required_samples_per_point=state.required_samples_per_point,
        rejected_samples=state.rejected_samples,
        point_ready=state.point_ready,
        live_issue=live_issue,
        error_message=state.last_error,
        targets=[
            CalibrationTargetSchema(
                point_index=t.point_index,
                norm_x=t.norm_x,
                norm_y=t.norm_y,
                target_x=t.target_x,
                target_y=t.target_y,
                is_validation=t.is_validation,
            )
            for t in state.targets
        ],
        calibrated=snap.calibrated,
        calibration_quality=profile.metrics.quality.value if profile else None,
        calibration_confidence=profile.metrics.confidence if profile else None,
        mean_error_px=profile.metrics.mean_error_px if profile else None,
    )
