"""Reusable PySide6 UI helper widgets."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


class MetricTile(QFrame):
    """Compact labeled metric card connected strictly to live application state."""

    def __init__(self, title: str, initial_value: str = "—", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            "MetricTile { background: #1e293b; border: 1px solid #334155; border-radius: 8px; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)

        self._title_lbl = QLabel(title)
        self._title_lbl.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: 600;")
        self._value_lbl = QLabel(initial_value)
        self._value_lbl.setStyleSheet("color: #f8fafc; font-size: 16px; font-weight: 700;")
        self._value_lbl.setWordWrap(True)

        layout.addWidget(self._title_lbl)
        layout.addWidget(self._value_lbl)

    def set_value(self, value: str, *, color: str | None = None) -> None:
        self._value_lbl.setText(value)
        if color is not None:
            self._value_lbl.setStyleSheet(f"color: {color}; font-size: 16px; font-weight: 700;")


class StatusPill(QLabel):
    """Colored status indicator badge."""

    def __init__(self, text: str = "Unknown", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_state(text, tone="muted")

    def set_state(self, text: str, *, tone: str = "muted") -> None:
        palette = {
            "ok": ("#14532d", "#86efac"),
            "warn": ("#78350f", "#fde68a"),
            "danger": ("#7f1d1d", "#fca5a5"),
            "info": ("#0c4a6e", "#7dd3fc"),
            "muted": ("#334155", "#cbd5e1"),
        }
        bg, fg = palette.get(tone, palette["muted"])
        self.setText(text)
        self.setStyleSheet(
            f"background: {bg}; color: {fg}; border-radius: 10px; "
            "padding: 3px 10px; font-size: 11px; font-weight: 600;"
        )


def format_duration(seconds: float) -> str:
    """Format seconds as M:SS or H:MM:SS."""
    total = max(0, round(seconds))
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"
