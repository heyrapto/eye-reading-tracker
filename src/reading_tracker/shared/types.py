"""Shared type aliases and time utilities."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import NewType
from uuid import uuid4

DocumentId = NewType("DocumentId", str)
SessionId = NewType("SessionId", str)
CalibrationId = NewType("CalibrationId", str)
FixationId = NewType("FixationId", str)
ViewportId = NewType("ViewportId", str)


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(tz=UTC)


def new_id(prefix: str = "") -> str:
    """Generate a collision-resistant identifier."""
    token = uuid4().hex
    return f"{prefix}_{token}" if prefix else token
