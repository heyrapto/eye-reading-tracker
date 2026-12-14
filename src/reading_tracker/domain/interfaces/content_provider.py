"""Extensible content-provider protocols for browser, PDF, and screen sources."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence

    from reading_tracker.domain.entities import ReadingDocument
    from reading_tracker.domain.value_objects import ViewportDimensions, WordGeometry


class ContentProvider(Protocol):
    """Base protocol for any reading content source."""

    @property
    def source_type(self) -> str:
        """Identifier of the content source (e.g. 'chrome', 'pdf', 'screen')."""
        ...

    def get_active_document(self) -> ReadingDocument | None:
        """Return the active document, if one is loaded."""
        ...

    def get_visible_geometry(self) -> Sequence[WordGeometry]:
        """Return visible word bounding boxes in viewport coordinates."""
        ...

    def get_viewport(self) -> ViewportDimensions | None:
        """Return current viewport dimensions and scroll position."""
        ...


class BrowserContentProvider(ContentProvider, Protocol):
    """Protocol for browser-extension content providers (Chrome, Firefox, Safari, Edge)."""

    @property
    def browser_name(self) -> str:
        """Browser family identifier."""
        ...

    def is_connected(self) -> bool:
        """Return True if an extension client is actively paired and heartbeating."""
        ...


class PDFContentProvider(ContentProvider, Protocol):
    """Future extension protocol for local PDF document providers (e.g. PyMuPDF)."""

    @property
    def current_page(self) -> int:
        """1-based active page number."""
        ...

    @property
    def page_count(self) -> int:
        """Total pages in the PDF document."""
        ...


class ScreenContentProvider(ContentProvider, Protocol):
    """Future extension protocol for OS accessibility / OCR screen providers."""

    @property
    def target_application(self) -> str:
        """Name of the focused desktop application."""
        ...
