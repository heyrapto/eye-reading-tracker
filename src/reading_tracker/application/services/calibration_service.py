"""Application service coordinating nine-point calibration and validation."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING

from reading_tracker.domain.events import CalibrationCompletedEvent
from reading_tracker.shared.exceptions import CalibrationError
from reading_tracker.vision.calibration import (
    NinePointCalibrator,
    PointSampleAccumulator,
    generate_calibration_targets,
)

if TYPE_CHECKING:
    from reading_tracker.application.services.event_bus import EventBus
    from reading_tracker.domain.interfaces import CalibrationRepository, GazeEstimator
    from reading_tracker.domain.value_objects import (
        CalibrationProfile,
        CalibrationTarget,
        CameraConfigSnapshot,
        EyeFeatures,
        ViewportDimensions,
    )


@dataclass(frozen=True, slots=True)
class CalibrationSessionState:
    """Snapshot of an active calibration workflow."""

    active: bool
    viewport: ViewportDimensions | None
    targets: tuple[CalibrationTarget, ...]
    current_point_index: int
    collected_valid_samples: int
    rejected_samples: int
    last_profile: CalibrationProfile | None
    last_error: str | None


class CalibrationService:
    """Orchestrates viewport target generation, eye-feature capture, fitting, and persistence."""

    def __init__(
        self,
        *,
        calibrator: NinePointCalibrator,
        gaze_estimator: GazeEstimator,
        calibration_repo: CalibrationRepository,
        event_bus: EventBus,
        settle_sec: float = 0.30,
        min_samples_per_point: int = 5,
    ) -> None:
        self._calibrator = calibrator
        self._gaze_estimator = gaze_estimator
        self._repo = calibration_repo
        self._event_bus = event_bus
        self._settle_sec = settle_sec
        self._min_samples_per_point = min_samples_per_point

        self._lock = threading.RLock()
        self._active = False
        self._viewport: ViewportDimensions | None = None
        self._targets: list[CalibrationTarget] = []
        self._accumulators: dict[int, PointSampleAccumulator] = {}
        self._current_point_index: int = -1
        self._camera_config: CameraConfigSnapshot | None = None
        self._last_profile: CalibrationProfile | None = self._repo.get_latest()
        self._last_error: str | None = None

        if self._last_profile is not None:
            self._gaze_estimator.set_calibration(self._last_profile)

    def load_compatible_profile(self, viewport: ViewportDimensions) -> CalibrationProfile | None:
        """Attach the latest persisted calibration profile if compatible with viewport."""
        with self._lock:
            profile = self._last_profile or self._repo.get_latest()
            self._last_profile = profile
            self._gaze_estimator.set_calibration(profile, viewport)
            return profile if self._gaze_estimator.is_calibrated else None

    def start_calibration(
        self,
        viewport: ViewportDimensions,
        *,
        camera_config: CameraConfigSnapshot | None = None,
        include_validation_points: bool = True,
    ) -> CalibrationSessionState:
        """Initialize a new 9-point (+ optional holdout) calibration sequence."""
        targets = generate_calibration_targets(
            viewport, include_validation_points=include_validation_points
        )
        with self._lock:
            self._active = True
            self._viewport = viewport
            self._targets = targets
            self._accumulators = {
                t.point_index: PointSampleAccumulator(
                    target=t,
                    settle_sec=self._settle_sec,
                    min_valid_samples=self._min_samples_per_point,
                )
                for t in targets
            }
            self._current_point_index = 0
            self._camera_config = camera_config
            self._last_error = None
            return self.get_state()

    def select_point(self, point_index: int) -> CalibrationSessionState:
        """Advance or set the currently displayed calibration target index."""
        with self._lock:
            if not self._active:
                raise CalibrationError("No active calibration session.")
            if point_index not in self._accumulators:
                raise CalibrationError(f"Unknown calibration point index: {point_index}")
            self._current_point_index = point_index
            # Reset accumulator for re-sampling this target cleanly
            target = self._accumulators[point_index].target
            self._accumulators[point_index] = PointSampleAccumulator(
                target=target,
                settle_sec=self._settle_sec,
                min_valid_samples=self._min_samples_per_point,
            )
            return self.get_state()

    def ingest_features(self, features: EyeFeatures) -> bool:
        """Record EyeFeatures for the currently active calibration marker."""
        with self._lock:
            if not self._active or self._current_point_index not in self._accumulators:
                return False
            acc = self._accumulators[self._current_point_index]
            return acc.add_features(features)

    def finish_calibration(self) -> CalibrationProfile:
        """Fit, holdout-validate, persist, and activate the new CalibrationProfile."""
        with self._lock:
            if not self._active or self._viewport is None:
                raise CalibrationError("No active calibration session to finish.")
            accumulators = [self._accumulators[idx] for idx in sorted(self._accumulators)]
            viewport = self._viewport
            cam_cfg = self._camera_config
            self._active = False
            self._current_point_index = -1

        try:
            profile = self._calibrator.fit_from_accumulators(
                accumulators=accumulators,
                viewport=viewport,
                camera_config=cam_cfg,
            )
        except CalibrationError as exc:
            with self._lock:
                self._last_error = str(exc)
            raise

        self._repo.save(profile)
        self._gaze_estimator.set_calibration(profile, viewport)
        with self._lock:
            self._last_profile = profile
            self._last_error = None

        self._event_bus.publish(
            CalibrationCompletedEvent(
                calibration_id=profile.id,
                confidence=profile.metrics.confidence,
                mean_error_px=profile.metrics.mean_error_px,
            )
        )
        return profile

    def cancel_calibration(self) -> None:
        """Abort an in-progress calibration without overwriting the previous profile."""
        with self._lock:
            self._active = False
            self._current_point_index = -1

    def get_state(self) -> CalibrationSessionState:
        """Return a thread-safe snapshot of calibration progress."""
        with self._lock:
            acc = self._accumulators.get(self._current_point_index)
            return CalibrationSessionState(
                active=self._active,
                viewport=self._viewport,
                targets=tuple(self._targets),
                current_point_index=self._current_point_index,
                collected_valid_samples=len(acc.valid_features) if acc is not None else 0,
                rejected_samples=acc.rejected_count if acc is not None else 0,
                last_profile=self._last_profile,
                last_error=self._last_error,
            )
