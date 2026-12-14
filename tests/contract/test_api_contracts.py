"""API schema contract, security, and validation tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi.testclient import TestClient

from reading_tracker.application.services import (
    CalibrationService,
    EventBus,
    ReadingSessionCoordinator,
)
from reading_tracker.domain.value_objects import ViewportDimensions
from reading_tracker.infrastructure.api import TokenAndPairingManager, create_api_app
from reading_tracker.infrastructure.config import AppConfig
from reading_tracker.infrastructure.database import (
    SqlAlchemyCalibrationRepository,
    SqlAlchemyDocumentRepository,
    SqlAlchemySessionRepository,
    SqlAlchemySettingsRepository,
    create_sqlite_engine,
    run_migrations,
)
from reading_tracker.vision.calibration import NinePointCalibrator
from reading_tracker.vision.gaze import PolynomialGazeEstimator

if TYPE_CHECKING:
    from pathlib import Path

    pass


def _build_test_client(
    tmp_path: Path, *, max_payload_bytes: int = 2_000_000
) -> tuple[TestClient, str, str]:
    db_path = tmp_path / "contract.db"
    token_path = tmp_path / "token"
    engine = create_sqlite_engine(db_path)
    run_migrations(engine)

    doc_repo = SqlAlchemyDocumentRepository(engine)
    sess_repo = SqlAlchemySessionRepository(engine)
    cal_repo = SqlAlchemyCalibrationRepository(engine)
    settings_repo = SqlAlchemySettingsRepository(engine)

    event_bus = EventBus()
    estimator = PolynomialGazeEstimator()
    calibrator = NinePointCalibrator()
    cal_service = CalibrationService(
        calibrator=calibrator,
        gaze_estimator=estimator,
        calibration_repo=cal_repo,
        event_bus=event_bus,
    )
    coordinator = ReadingSessionCoordinator(
        document_repo=doc_repo,
        session_repo=sess_repo,
        settings_repo=settings_repo,
        gaze_estimator=estimator,
        calibration_service=cal_service,
        event_bus=event_bus,
    )

    cfg = AppConfig(
        environment="test",
        data_dir=tmp_path,
        database_path=db_path,
        token_file_path=token_path,
        max_payload_bytes=max_payload_bytes,
    )
    auth = TokenAndPairingManager(
        token_path=token_path,
        initial_pairing_code="PAIR99",
    )
    app = create_api_app(
        config=cfg,
        coordinator=coordinator,
        calibration_service=cal_service,
        auth_manager=auth,
    )
    return TestClient(app), auth.token, "PAIR99"


def test_health_is_minimal_and_unauthenticated(tmp_path: Path) -> None:
    client, _token, _code = _build_test_client(tmp_path)
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["api_version"] == "v1"
    assert "X-Request-ID" in res.headers


def test_pairing_and_origin_validation(tmp_path: Path) -> None:
    client, _token, pairing_code = _build_test_client(tmp_path)
    ext_id = "a" * 32

    # Untrusted web origin rejected
    evil_res = client.post(
        "/api/v1/connection/pair",
        headers={"Origin": "https://evil.example.com"},
        json={"extension_id": ext_id, "pairing_code": pairing_code},
    )
    assert evil_res.status_code == 403

    # Wrong pairing code rejected
    bad_code_res = client.post(
        "/api/v1/connection/pair",
        headers={"Origin": f"chrome-extension://{ext_id}"},
        json={"extension_id": ext_id, "pairing_code": "WRONG1"},
    )
    assert bad_code_res.status_code == 401

    # Valid pairing succeeds
    ok_res = client.post(
        "/api/v1/connection/pair",
        headers={"Origin": f"chrome-extension://{ext_id}"},
        json={"extension_id": ext_id, "pairing_code": pairing_code},
    )
    assert ok_res.status_code == 200
    assert len(ok_res.json()["access_token"]) >= 32


def test_authentication_failures_and_unsupported_version(tmp_path: Path) -> None:
    client, token, _ = _build_test_client(tmp_path)

    # Unauthenticated request rejected
    unauth = client.get("/api/v1/session/active")
    assert unauth.status_code == 401

    # Wrong bearer token rejected
    wrong = client.get("/api/v1/session/active", headers={"Authorization": "Bearer invalid"})
    assert wrong.status_code == 401

    # Unsupported API version returns 404
    v2 = client.get("/api/v2/session/active", headers={"Authorization": f"Bearer {token}"})
    assert v2.status_code == 404


def test_contract_validation_missing_extra_and_out_of_range(tmp_path: Path) -> None:
    client, token, _ = _build_test_client(tmp_path)
    headers = {"Authorization": f"Bearer {token}"}

    # Missing required fields
    missing = client.post("/api/v1/documents", headers=headers, json={"title": "Only title"})
    assert missing.status_code == 422

    # Unsupported URL scheme rejected
    bad_scheme = client.post(
        "/api/v1/documents",
        headers=headers,
        json={
            "title": "Bad URL",
            "url": "javascript:alert(1)",
            "paragraphs": [
                {
                    "paragraph_index": 0,
                    "text": "Hello world",
                    "starting_word_index": 0,
                    "ending_word_index": 1,
                }
            ],
        },
    )
    assert bad_scheme.status_code == 422

    # Valid document + session creation
    doc_res = client.post(
        "/api/v1/documents",
        headers=headers,
        json={
            "title": "Contract Test Article",
            "url": "https://example.com/post",
            "paragraphs": [
                {
                    "paragraph_index": 0,
                    "text": "Hello world",
                    "starting_word_index": 0,
                    "ending_word_index": 1,
                }
            ],
            "words": [
                {
                    "word_index": 0,
                    "paragraph_index": 0,
                    "text": "Hello",
                    "start_offset": 0,
                    "end_offset": 5,
                },
                {
                    "word_index": 1,
                    "paragraph_index": 0,
                    "text": "world",
                    "start_offset": 6,
                    "end_offset": 11,
                },
            ],
            "viewport": {"width": 1280, "height": 800},
        },
    )
    assert doc_res.status_code == 201
    doc_id = doc_res.json()["document_id"]

    sess_res = client.post("/api/v1/sessions", headers=headers, json={"document_id": doc_id})
    assert sess_res.status_code == 201
    session_id = sess_res.json()["session_id"]

    # Out-of-range word coordinates rejected
    bad_layout = client.post(
        f"/api/v1/sessions/{session_id}/layout",
        headers=headers,
        json={
            "viewport": {"width": 1280, "height": 800},
            "words": [
                {
                    "word_index": 0,
                    "paragraph_index": 0,
                    "line_index": 0,
                    "x": 999999.0,
                    "y": 100.0,
                    "width": 50.0,
                    "height": 20.0,
                    "timestamp": 1.0,
                }
            ],
        },
    )
    assert bad_layout.status_code == 422

    # Invalid session ID returns 404
    bad_sess = client.get("/api/v1/sessions/sess_nonexistent", headers=headers)
    assert bad_sess.status_code == 404

    # Valid layout + stop + report
    ok_layout = client.post(
        f"/api/v1/sessions/{session_id}/layout",
        headers=headers,
        json={
            "viewport": {"width": 1280, "height": 800},
            "words": [
                {
                    "word_index": 0,
                    "paragraph_index": 0,
                    "line_index": 0,
                    "x": 100.0,
                    "y": 100.0,
                    "width": 50.0,
                    "height": 20.0,
                    "timestamp": 1.0,
                }
            ],
        },
    )
    assert ok_layout.status_code == 200
    assert ok_layout.json()["accepted_words"] == 1

    live_res = client.get(f"/api/v1/sessions/{session_id}/live", headers=headers)
    assert live_res.status_code == 200
    assert live_res.json()["session_id"] == session_id

    stop_res = client.patch(
        f"/api/v1/sessions/{session_id}",
        headers=headers,
        json={"action": "stop"},
    )
    assert stop_res.status_code == 200
    assert stop_res.json()["status"] == "completed"

    rep_res = client.get(f"/api/v1/sessions/{session_id}/report", headers=headers)
    assert rep_res.status_code == 200
    assert rep_res.json()["article_title"] == "Contract Test Article"


def test_oversized_payload_rejected(tmp_path: Path) -> None:
    client, token, _ = _build_test_client(tmp_path, max_payload_bytes=512)
    res = client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}", "Content-Length": "4096"},
        json={"title": "Big", "url": "https://example.com", "paragraphs": []},
    )
    assert res.status_code == 413
    assert res.json()["error"]["code"] == "payload_too_large"
    _ = ViewportDimensions(width=100, height=100)


def test_ui_overview_and_camera_endpoints_require_auth(tmp_path: Path) -> None:
    client, token, _ = _build_test_client(tmp_path)

    # Static shell serves cleanly without exposing private data
    root_res = client.get("/")
    assert root_res.status_code in {200, 404}

    # Protected UI & camera endpoints require Bearer auth
    assert client.get("/api/v1/ui/overview").status_code == 401
    assert client.get("/api/v1/camera/status").status_code == 401
    assert client.post("/api/v1/camera/start").status_code == 401

    headers = {"Authorization": f"Bearer {token}"}
    # Register a document with viewport so ui/overview exercises ViewportPayload serialization
    client.post(
        "/api/v1/documents",
        headers=headers,
        json={
            "title": "UI Overview Article",
            "url": "https://example.com/ui",
            "paragraphs": [
                {
                    "paragraph_index": 0,
                    "text": "Hello world",
                    "starting_word_index": 0,
                    "ending_word_index": 1,
                }
            ],
            "viewport": {"width": 1280, "height": 800},
        },
    )
    ov_res = client.get("/api/v1/ui/overview", headers=headers)
    assert ov_res.status_code == 200
    body = ov_res.json()
    assert "pairing_code" in body
    assert body["viewport"]["width"] == 1280
    assert body["camera"]["running"] is False
    assert len(body["activity_heatmap"]) == 42
    assert isinstance(body["pace_series"], list)

    cam_res = client.get("/api/v1/camera/status", headers=headers)
    assert cam_res.status_code == 200
    assert cam_res.json()["os_permission_status"] in {
        "not_determined",
        "authorized",
        "denied",
        "restricted",
    }
