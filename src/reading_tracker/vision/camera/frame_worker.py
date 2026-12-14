"""Bounded latest-frame queue and independent camera/vision worker thread."""

from __future__ import annotations

import contextlib
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING

from reading_tracker.domain.enums import CameraState
from reading_tracker.shared.exceptions import CameraError, VisionModelError

if TYPE_CHECKING:
    from collections.abc import Callable

    from reading_tracker.domain.interfaces import (
        CameraFrame,
        CameraSource,
        FaceLandmarkerProvider,
    )
    from reading_tracker.domain.value_objects import EyeFeatures

logger = logging.getLogger(__name__)


class LatestFrameBuffer:
    """Thread-safe bounded queue that drops stale frames in favor of the newest frame."""

    def __init__(self, max_size: int = 2) -> None:
        if max_size < 1:
            raise ValueError("max_size must be >= 1")
        self._buffer: deque[CameraFrame] = deque(maxlen=max_size)
        self._cond = threading.Condition()
        self._closed = False

    def put(self, frame: CameraFrame) -> None:
        with self._cond:
            if self._closed:
                return
            self._buffer.append(frame)
            self._cond.notify()

    def get_latest(self, timeout: float = 0.25) -> CameraFrame | None:
        with self._cond:
            if not self._buffer and not self._closed:
                self._cond.wait(timeout=timeout)
            if not self._buffer:
                return None
            # Keep only the newest frame so processing latency stays bounded.
            latest = self._buffer[-1]
            self._buffer.clear()
            return latest

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._buffer.clear()
            self._cond.notify_all()


@dataclass(frozen=True, slots=True)
class VisionFramePacket:
    """Processed eye features plus optional preview image metadata."""

    features: EyeFeatures
    frame_id: int
    width: int
    height: int
    rgb_preview: object | None = None


class CameraVisionWorker:
    """Runs camera acquisition and landmark inference off the UI thread."""

    def __init__(
        self,
        camera: CameraSource,
        landmarker: FaceLandmarkerProvider,
        *,
        target_fps: int = 15,
        queue_max_size: int = 2,
        on_features: Callable[[VisionFramePacket], None] | None = None,
        on_camera_state: Callable[[CameraState, str | None], None] | None = None,
    ) -> None:
        self._camera = camera
        self._landmarker = landmarker
        self._target_fps = max(1, target_fps)
        self._frame_buffer = LatestFrameBuffer(max_size=queue_max_size)
        self._on_features = on_features
        self._on_camera_state = on_camera_state

        self._stop_event = threading.Event()
        self._capture_thread: threading.Thread | None = None
        self._inference_thread: threading.Thread | None = None
        self._state_lock = threading.Lock()
        self._running = False
        self._include_preview = False
        self._latest_packet: VisionFramePacket | None = None
        self._last_state: CameraState = CameraState.STOPPED

    @property
    def is_running(self) -> bool:
        with self._state_lock:
            return self._running

    @property
    def camera_state(self) -> CameraState:
        return self._camera.state

    @property
    def latest_packet(self) -> VisionFramePacket | None:
        with self._state_lock:
            return self._latest_packet

    def set_preview_enabled(self, enabled: bool) -> None:
        """Enable or disable attaching RGB frame data for optional UI preview."""
        with self._state_lock:
            self._include_preview = enabled

    def start(self) -> None:
        """Initialize the landmarker, start camera capture, and spawn worker threads."""
        with self._state_lock:
            if self._running:
                return

        self._stop_event.clear()
        self._frame_buffer = LatestFrameBuffer(max_size=self._frame_buffer._buffer.maxlen or 2)
        try:
            self._landmarker.initialize()
            self._camera.start()
        except (CameraError, VisionModelError) as exc:
            self._emit_camera_state(self._camera.state, str(exc))
            self._safe_cleanup_on_start_failure()
            raise

        self._emit_camera_state(self._camera.state, self._camera.last_error)

        with self._state_lock:
            self._running = True
            self._capture_thread = threading.Thread(
                target=self._capture_loop,
                name="rt-camera-capture",
                daemon=True,
            )
            self._inference_thread = threading.Thread(
                target=self._inference_loop,
                name="rt-vision-inference",
                daemon=True,
            )
            self._capture_thread.start()
            self._inference_thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        """Signal worker threads to stop and cleanly release camera and model resources."""
        with self._state_lock:
            if (
                not self._running
                and self._capture_thread is None
                and self._inference_thread is None
            ):
                self._camera.stop()
                self._emit_camera_state(self._camera.state, None)
                return
            self._running = False

        self._stop_event.set()
        self._frame_buffer.close()

        for thread in (self._capture_thread, self._inference_thread):
            if thread is not None and thread.is_alive():
                thread.join(timeout=timeout)

        self._capture_thread = None
        self._inference_thread = None

        try:
            self._camera.stop()
            self._camera.release()
        except Exception:
            logger.exception("Error releasing camera during worker stop")

        try:
            self._landmarker.close()
        except Exception:
            logger.exception("Error closing landmarker during worker stop")

        self._emit_camera_state(CameraState.STOPPED, None)

    def _safe_cleanup_on_start_failure(self) -> None:
        try:
            self._camera.stop()
            self._camera.release()
        except Exception:
            pass
        with contextlib.suppress(Exception):
            self._landmarker.close()

    def _emit_camera_state(self, state: CameraState, message: str | None) -> None:
        if state != self._last_state or message is not None:
            self._last_state = state
            if self._on_camera_state is not None:
                try:
                    self._on_camera_state(state, message)
                except Exception:
                    logger.exception("Unhandled error in camera state callback")

    def _capture_loop(self) -> None:
        interval = 1.0 / float(self._target_fps)
        consecutive_failures = 0
        while not self._stop_event.is_set():
            tick_start = time.monotonic()
            try:
                frame = self._camera.read_frame()
            except CameraError as exc:
                self._emit_camera_state(self._camera.state, str(exc))
                break

            if frame is None:
                consecutive_failures += 1
                self._emit_camera_state(self._camera.state, self._camera.last_error)
                if self._camera.state in {
                    CameraState.DISCONNECTED,
                    CameraState.PERMISSION_DENIED,
                    CameraState.ERROR,
                }:
                    break
                time.sleep(min(0.05, interval))
                continue

            consecutive_failures = 0
            if self._camera.state != self._last_state:
                self._emit_camera_state(self._camera.state, None)
            self._frame_buffer.put(frame)

            elapsed = time.monotonic() - tick_start
            sleep_for = interval - elapsed
            if sleep_for > 0:
                self._stop_event.wait(timeout=sleep_for)

        if consecutive_failures > 0:
            logger.warning("Capture loop exited after %d frame failures", consecutive_failures)

    def _inference_loop(self) -> None:
        while not self._stop_event.is_set():
            frame = self._frame_buffer.get_latest(timeout=0.25)
            if frame is None:
                continue
            try:
                features = self._landmarker.process_frame(frame)
            except Exception as exc:
                logger.warning("Vision inference failed on frame %d: %s", frame.frame_id, exc)
                continue

            with self._state_lock:
                include_preview = self._include_preview
            packet = VisionFramePacket(
                features=features,
                frame_id=frame.frame_id,
                width=frame.width,
                height=frame.height,
                rgb_preview=frame.data if include_preview else None,
            )
            with self._state_lock:
                self._latest_packet = packet

            if self._on_features is not None:
                try:
                    self._on_features(packet)
                except Exception:
                    logger.exception("Unhandled error in vision features callback")
