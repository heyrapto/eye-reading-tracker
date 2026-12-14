"""Browser viewport geometry value objects."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ViewportDimensions:
    """Browser viewport size, zoom, and scroll state in CSS pixels."""

    width: float
    height: float
    device_pixel_ratio: float = 1.0
    zoom_level: float = 1.0
    scroll_x: float = 0.0
    scroll_y: float = 0.0
    viewport_id: str = "default"

    def substantially_differs_from(
        self,
        other: ViewportDimensions,
        *,
        size_tolerance_ratio: float = 0.05,
        zoom_tolerance: float = 0.02,
    ) -> bool:
        """Return True if viewport size, DPR, or zoom changed enough to invalidate calibration."""
        if self.width <= 0 or self.height <= 0 or other.width <= 0 or other.height <= 0:
            return True
        width_ratio = abs(self.width - other.width) / max(self.width, other.width)
        height_ratio = abs(self.height - other.height) / max(self.height, other.height)
        if width_ratio > size_tolerance_ratio or height_ratio > size_tolerance_ratio:
            return True
        if abs(self.device_pixel_ratio - other.device_pixel_ratio) > 0.05:
            return True
        return abs(self.zoom_level - other.zoom_level) > zoom_tolerance
