"""Chrome BrowserContentProvider adapter backed by ReadingSessionCoordinator."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from reading_tracker.application.services import ReadingSessionCoordinator
    from reading_tracker.domain.entities import ReadingDocument
    from reading_tracker.domain.value_objects import ViewportDimensions, WordGeometry


class ChromeBrowserContentProvider:
    """Implements BrowserContentProvider while isolating Chrome-specific metadata."""

    def __init__(self, coordinator: ReadingSessionCoordinator) -> None:
        self._coordinator = coordinator

    @property
    def source_type(self) -> str:
        return "browser"

    @property
    def browser_name(self) -> str:
        return "chrome"

    def is_connected(self) -> bool:
        return self._coordinator.is_extension_connected()

    def get_active_document(self) -> ReadingDocument | None:
        return self._coordinator.snapshot().document

    def get_visible_geometry(self) -> Sequence[WordGeometry]:
        with self._coordinator._lock:
            return list(self._coordinator._latest_geometries)

    def get_viewport(self) -> ViewportDimensions | None:
        return self._coordinator.snapshot().viewport
