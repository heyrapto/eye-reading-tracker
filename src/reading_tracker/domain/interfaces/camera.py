"""Camera source protocol independent of OpenCV or OS webcam APIs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from reading_tracker.domain.enums import CameraState


@dataclass(frozen=True, slots=True)
class CameraFrame:
    """Single captured frame passed from camera acquisition to vision processing."""

    frame_id: int
    timestamp: float
    width: int
    height: int
    data: Any  # RGB ndarray-compatible buffer; kept untyped at domain boundary


class CameraSource(Protocol):
    """Protocol for camera frame acquisition adapters."""

    def start(self) -> None:
        """Open the camera device and prepare frame capture."""
        ...

    def stop(self) -> None:
        """Stop capture cleanly."""
        ...

    def read_frame(self) -> CameraFrame | None:
        """Read the next available frame, or None if temporarily unavailable."""
        ...

    @property
    def state(self) -> CameraState:
        """Current camera operational state."""
        ...

    @property
    def last_error(self) -> str | None:
        """Last camera error description, if any."""
        ...

    def release(self) -> None:
        """Release all underlying hardware resources safely."""
        ...
