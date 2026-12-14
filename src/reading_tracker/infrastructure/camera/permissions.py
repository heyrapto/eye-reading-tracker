"""macOS native camera authorization checks and interactive permission requests."""

from __future__ import annotations

import logging
import sys
import threading
import time
from typing import Literal

logger = logging.getLogger(__name__)

CameraAuthStatus = Literal["not_determined", "authorized", "denied", "restricted"]


def get_camera_authorization_status() -> CameraAuthStatus:
    """Return OS-level camera authorization status on macOS."""
    if sys.platform != "darwin":
        return "authorized"
    try:
        import AVFoundation

        status = int(
            AVFoundation.AVCaptureDevice.authorizationStatusForMediaType_(
                AVFoundation.AVMediaTypeVideo
            )
        )
        if status == int(AVFoundation.AVAuthorizationStatusAuthorized):
            return "authorized"
        if status == int(AVFoundation.AVAuthorizationStatusDenied):
            return "denied"
        if status == int(AVFoundation.AVAuthorizationStatusRestricted):
            return "restricted"
        return "not_determined"
    except Exception:
        logger.debug("Could not query AVFoundation camera authorization status", exc_info=True)
        return "not_determined"


def request_camera_permission(*, timeout_sec: float = 45.0) -> CameraAuthStatus:
    """Trigger macOS TCC camera permission dialog when undetermined and wait for result."""
    if sys.platform != "darwin":
        return "authorized"

    current = get_camera_authorization_status()
    if current != "not_determined":
        return current

    try:
        import AVFoundation

        done = threading.Event()
        granted_box = [False]

        def _completion(granted: bool) -> None:
            granted_box[0] = bool(granted)
            done.set()

        AVFoundation.AVCaptureDevice.requestAccessForMediaType_completionHandler_(
            AVFoundation.AVMediaTypeVideo,
            _completion,
        )

        # Wait while pumping Foundation runloop gently if on main thread
        deadline = time.monotonic() + timeout_sec
        if threading.current_thread() is threading.main_thread():
            from Foundation import NSDate, NSRunLoop

            run_loop = NSRunLoop.currentRunLoop()
            while not done.is_set() and time.monotonic() < deadline:
                run_loop.runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.05))
        else:
            done.wait(timeout=timeout_sec)

        if done.is_set():
            return "authorized" if granted_box[0] else get_camera_authorization_status()
        return get_camera_authorization_status()
    except Exception:
        logger.exception("AVFoundation camera permission request failed")
        return get_camera_authorization_status()


def open_macos_camera_privacy_settings() -> None:
    """Open macOS System Settings directly to the Camera privacy pane."""
    if sys.platform != "darwin":
        return
    import subprocess

    subprocess.Popen(
        [
            "open",
            "x-apple.systempreferences:com.apple.preference.security?Privacy_Camera",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
