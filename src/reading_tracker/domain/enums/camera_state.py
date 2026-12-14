"""Camera hardware lifecycle states."""

from __future__ import annotations

from enum import StrEnum


class CameraState(StrEnum):
    """Operational state of a camera source."""

    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    ERROR = "error"
    PERMISSION_DENIED = "permission_denied"
    DISCONNECTED = "disconnected"
