"""Word bounding-box geometry in browser CSS viewport coordinates."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class WordGeometry:
    """Visual bounding box of a word inside the active browser viewport."""

    word_index: int
    x: float
    y: float
    width: float
    height: float
    viewport_id: str
    timestamp: float
    paragraph_index: int = 0
    line_index: int = 0

    @property
    def center_x(self) -> float:
        """Horizontal center of the word box."""
        return self.x + 0.5 * self.width

    @property
    def center_y(self) -> float:
        """Vertical center of the word box."""
        return self.y + 0.5 * self.height

    @property
    def right(self) -> float:
        """Right edge in CSS pixels."""
        return self.x + self.width

    @property
    def bottom(self) -> float:
        """Bottom edge in CSS pixels."""
        return self.y + self.height

    def distance_to(self, px: float, py: float) -> float:
        """Euclidean distance from (px, py) to the nearest point inside this bounding box."""
        dx = max(self.x - px, 0.0, px - self.right)
        dy = max(self.y - py, 0.0, py - self.bottom)
        return float((dx * dx + dy * dy) ** 0.5)
