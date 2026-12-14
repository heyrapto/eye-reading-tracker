"""Word and paragraph reading coverage statuses."""

from __future__ import annotations

from enum import StrEnum


class CoverageStatus(StrEnum):
    """Estimated visual attention coverage state for text units."""

    NOT_VISITED = "not_visited"
    PARTIALLY_COVERED = "partially_covered"
    APPEARS_COVERED = "appears_covered"
    TRACKING_UNCERTAIN = "tracking_uncertain"
