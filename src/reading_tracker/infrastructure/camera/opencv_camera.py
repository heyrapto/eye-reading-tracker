"""OpenCV implementation of the CameraSource protocol."""

from __future__ import annotations

import logging
import sys
import threading
import time
from typing import Any

import cv2

from reading_tracker.domain.enums import CameraState
from reading_tracker.domain.interfaces import CameraFrame
from reading_tracker.infrastructure.camera.permissions import (
    get_camera_authorization_status,
    request_camera_permission,
)
from reading_tracker.shared.exceptions import (
    CameraPermissionError,
    CameraUnavailableError,
)

logger = logging.getLogger(__name__)


class OpenCVCameraSource:
    """Webcam capture adapter backed by OpenCV VideoCapture."""

    def __init__(
        self,
        *,
        camera_index: int = 0,
        width: int = 1280,
        height: int = 720,
        fps: int = 15,
        max_consecutive_read_failures: int = 15,
    ) -> None:
        self._camera_index = camera_index
        self._width = width
        self._height = height
        self._fps = fps
        self._max_failures = max_consecutive_read_failures

        self._capture: Any = None
        self._lock = threading.Lock()
        self._state: CameraState = CameraState.STOPPED
        self._last_error: str | None = None
        self._frame_counter = 0
        self._consecutive_failures = 0

    @property
    def state(self) -> CameraState:
        with self._lock:
            return self._state

    @property
    def last_error(self) -> str | None:
        with self._lock:
            return self._last_error

    def start(self) -> None:
        """Open the configured webcam device with AVFoundation backend on macOS."""
        with self._lock:
            if self._state == CameraState.RUNNING and self._capture is not None:
                return
            self._state = CameraState.STARTING
            self._last_error = None
            self._consecutive_failures = 0

        if sys.platform == "darwin":
            auth = get_camera_authorization_status()
            if auth == "not_determined":
                auth = request_camera_permission()
            if auth in {"denied", "restricted"}:
                with self._lock:
                    self._state = CameraState.PERMISSION_DENIED
                    self._last_error = (
                        "macOS Camera permission is denied or restricted. Allow camera access in "
                        "System Settings > Privacy & Security > Camera, then click Retry."
                    )
                raise CameraPermissionError(self._last_error)

        backend = cv2.CAP_AVFOUNDATION if sys.platform == "darwin" else cv2.CAP_ANY
        cap = cv2.VideoCapture(self._camera_index, backend)
        if not cap.isOpened():
            cap.release()
            # Distinguish likely macOS permission denial or absent device cleanly
            with self._lock:
                self._state = (
                    CameraState.PERMISSION_DENIED if sys.platform == "darwin" else CameraState.ERROR
                )
                self._last_error = (
                    "Could not open webcam. Verify camera connection and macOS Camera "
                    "permissions in System Settings > Privacy & Security > Camera."
                )
            if sys.platform == "darwin":
                raise CameraPermissionError(self._last_error)
            raise CameraUnavailableError(self._last_error)

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, float(self._width))
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, float(self._height))
        cap.set(cv2.CAP_PROP_FPS, float(self._fps))

        with self._lock:
            self._capture = cap
            self._state = CameraState.RUNNING
            self._last_error = None
        logger.info(
            "Camera %d started (%dx%d @ %dfps)",
            self._camera_index,
            self._width,
            self._height,
            self._fps,
        )

    def read_frame(self) -> CameraFrame | None:
        """Capture one RGB frame, reporting disconnection if reads repeatedly fail."""
        with self._lock:
            cap = self._capture
            if cap is None or self._state != CameraState.RUNNING:
                return None

        ok, bgr_frame = cap.read()
        if not ok or bgr_frame is None:
            with self._lock:
                self._consecutive_failures += 1
                if self._consecutive_failures >= self._max_failures:
                    self._state = CameraState.DISCONNECTED
                    self._last_error = "Camera feed disconnected or stopped returning frames."
                    logger.error(self._last_error)
                    raise CameraUnavailableError(self._last_error)
            return None

        rgb_frame = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        height, width = rgb_frame.shape[:2]
        with self._lock:
            self._consecutive_failures = 0
            self._frame_counter += 1
            frame_id = self._frame_counter

        return CameraFrame(
            frame_id=frame_id,
            timestamp=time.monotonic(),
            width=int(width),
            height=int(height),
            data=rgb_frame,
        )

    def stop(self) -> None:
        """Stop capturing frames and transition state to STOPPED."""
        self.release()

    def release(self) -> None:
        """Release underlying VideoCapture resources safely."""
        with self._lock:
            cap = self._capture
            self._capture = None
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    logger.exception("Failed to release OpenCV VideoCapture")
            if self._state not in {CameraState.PERMISSION_DENIED, CameraState.DISCONNECTED}:
                self._state = CameraState.STOPPED
