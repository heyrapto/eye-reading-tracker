"""Reading session lifecycle statuses."""

from __future__ import annotations

from enum import StrEnum


class SessionStatus(StrEnum):
    """Lifecycle states of a reading session."""

    CREATED = "created"
    CALIBRATING = "calibrating"
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    ABORTED = "aborted"
