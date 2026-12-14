"""Noise reduction (One-Euro & EMA), velocity estimation, and blink rejection for gaze streams."""

from __future__ import annotations

import math
from dataclasses import dataclass

from reading_tracker.domain.enums import TrackingStatus
from reading_tracker.domain.value_objects import GazeSample


class OneEuroFilter1D:
    """Adaptive One-Euro low-pass filter: suppresses fixation jitter with low saccade lag."""

    def __init__(
        self,
        *,
        min_cutoff: float = 1.2,
        beta: float = 0.015,
        d_cutoff: float = 1.0,
    ) -> None:
        self._min_cutoff = min_cutoff
        self._beta = beta
        self._d_cutoff = d_cutoff
        self._x_prev: float | None = None
        self._dx_prev: float = 0.0
        self._t_prev: float | None = None

    def reset(self) -> None:
        self._x_prev = None
        self._dx_prev = 0.0
        self._t_prev = None

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * max(1e-4, cutoff))
        return 1.0 / (1.0 + tau / max(1e-4, dt))

    def filter(self, timestamp: float, value: float) -> float:
        if self._x_prev is None or self._t_prev is None:
            self._x_prev = value
            self._dx_prev = 0.0
            self._t_prev = timestamp
            return value

        dt = max(1e-3, timestamp - self._t_prev)
        dx = (value - self._x_prev) / dt
        a_d = self._alpha(self._d_cutoff, dt)
        dx_hat = a_d * dx + (1.0 - a_d) * self._dx_prev

        cutoff = self._min_cutoff + self._beta * abs(dx_hat)
        a = self._alpha(cutoff, dt)
        x_hat = a * value + (1.0 - a) * self._x_prev

        self._x_prev = x_hat
        self._dx_prev = dx_hat
        self._t_prev = timestamp
        return x_hat


@dataclass(slots=True)
class GazeFilterConfig:
    """Configurable parameters for gaze smoothing and outlier rejection."""

    use_one_euro: bool = True
    one_euro_min_cutoff: float = 1.2
    one_euro_beta: float = 0.015
    one_euro_d_cutoff: float = 1.0
    ema_alpha: float = 0.35
    max_velocity_px_per_sec: float = 2600.0
    outlier_jump_px: float = 450.0
    min_confidence: float = 0.35
    blink_hold_last_sec: float = 0.25
    gap_reset_sec: float = 0.75


class GazeSignalFilter:
    """Applies One-Euro/EMA smoothing, velocity clamping, and blink/tracking-loss rejection."""

    def __init__(self, config: GazeFilterConfig | None = None) -> None:
        self._cfg = config or GazeFilterConfig()
        self._last_valid_x: float | None = None
        self._last_valid_y: float | None = None
        self._last_valid_ts: float | None = None
        self._last_velocity_px_per_sec: float = 0.0
        self._euro_x = OneEuroFilter1D(
            min_cutoff=self._cfg.one_euro_min_cutoff,
            beta=self._cfg.one_euro_beta,
            d_cutoff=self._cfg.one_euro_d_cutoff,
        )
        self._euro_y = OneEuroFilter1D(
            min_cutoff=self._cfg.one_euro_min_cutoff,
            beta=self._cfg.one_euro_beta,
            d_cutoff=self._cfg.one_euro_d_cutoff,
        )

    @property
    def last_velocity_px_per_sec(self) -> float:
        """Most recent estimated gaze velocity in CSS pixels per second."""
        return self._last_velocity_px_per_sec

    def reset(self) -> None:
        """Clear filter state (e.g., on pause/resume or recalibration)."""
        self._last_valid_x = None
        self._last_valid_y = None
        self._last_valid_ts = None
        self._last_velocity_px_per_sec = 0.0
        self._euro_x.reset()
        self._euro_y.reset()

    def filter_sample(self, sample: GazeSample) -> GazeSample:
        """Filter a raw GazeSample without mutating the input."""
        if not sample.face_detected:
            self._last_velocity_px_per_sec = 0.0
            return GazeSample(
                timestamp=sample.timestamp,
                x=sample.x,
                y=sample.y,
                confidence=0.0,
                face_detected=False,
                blink_detected=sample.blink_detected,
                tracking_valid=False,
                raw_x=sample.raw_x if sample.raw_x is not None else sample.x,
                raw_y=sample.raw_y if sample.raw_y is not None else sample.y,
                status=TrackingStatus.EYES_NOT_DETECTED,
            )

        if (
            sample.blink_detected
            or not sample.tracking_valid
            or sample.confidence < self._cfg.min_confidence
        ):
            status = (
                TrackingStatus.LOW_CONFIDENCE
                if sample.face_detected and not sample.blink_detected
                else sample.status
            )
            return GazeSample(
                timestamp=sample.timestamp,
                x=self._last_valid_x if self._last_valid_x is not None else sample.x,
                y=self._last_valid_y if self._last_valid_y is not None else sample.y,
                confidence=sample.confidence if not sample.blink_detected else 0.0,
                face_detected=sample.face_detected,
                blink_detected=sample.blink_detected,
                tracking_valid=False,
                raw_x=sample.raw_x if sample.raw_x is not None else sample.x,
                raw_y=sample.raw_y if sample.raw_y is not None else sample.y,
                status=status,
            )

        raw_x = sample.x
        raw_y = sample.y

        if (
            self._last_valid_ts is not None
            and (sample.timestamp - self._last_valid_ts) > self._cfg.gap_reset_sec
        ):
            self.reset()

        if self._last_valid_x is None or self._last_valid_y is None or self._last_valid_ts is None:
            self._last_valid_x = raw_x
            self._last_valid_y = raw_y
            self._last_valid_ts = sample.timestamp
            self._last_velocity_px_per_sec = 0.0
            if self._cfg.use_one_euro:
                self._euro_x.filter(sample.timestamp, raw_x)
                self._euro_y.filter(sample.timestamp, raw_y)
            return GazeSample(
                timestamp=sample.timestamp,
                x=raw_x,
                y=raw_y,
                confidence=sample.confidence,
                face_detected=True,
                blink_detected=False,
                tracking_valid=True,
                raw_x=raw_x,
                raw_y=raw_y,
                status=sample.status,
            )

        dt = max(1e-3, sample.timestamp - self._last_valid_ts)
        dx = raw_x - self._last_valid_x
        dy = raw_y - self._last_valid_y
        distance = math.hypot(dx, dy)
        velocity = distance / dt
        self._last_velocity_px_per_sec = velocity

        # Reject extreme single-frame webcam noise spikes
        if distance > self._cfg.outlier_jump_px and velocity > self._cfg.max_velocity_px_per_sec:
            return GazeSample(
                timestamp=sample.timestamp,
                x=self._last_valid_x,
                y=self._last_valid_y,
                confidence=sample.confidence * 0.4,
                face_detected=True,
                blink_detected=False,
                tracking_valid=False,
                raw_x=raw_x,
                raw_y=raw_y,
                status=TrackingStatus.LOW_CONFIDENCE,
            )

        if self._cfg.use_one_euro:
            smooth_x = self._euro_x.filter(sample.timestamp, raw_x)
            smooth_y = self._euro_y.filter(sample.timestamp, raw_y)
        else:
            alpha = min(1.0, max(0.05, self._cfg.ema_alpha))
            smooth_x = alpha * raw_x + (1.0 - alpha) * self._last_valid_x
            smooth_y = alpha * raw_y + (1.0 - alpha) * self._last_valid_y

        self._last_valid_x = smooth_x
        self._last_valid_y = smooth_y
        self._last_valid_ts = sample.timestamp

        return GazeSample(
            timestamp=sample.timestamp,
            x=smooth_x,
            y=smooth_y,
            confidence=sample.confidence,
            face_detected=True,
            blink_detected=False,
            tracking_valid=True,
            raw_x=raw_x,
            raw_y=raw_y,
            status=sample.status,
        )
