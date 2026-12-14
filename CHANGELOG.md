# Changelog

## 0.1.0 - 2026-12-14

### Added
- Pure domain layer (`ReadingDocument`, `ReadingParagraph`, `ReadingWord`, `WordGeometry`, `EyeFeatures`, `GazeSample`, `Fixation`, `ReadingSession`, `ReadingProgress`, `ReadingReport`, and protocol interfaces).
- OpenCV camera source with bounded latest-frame worker thread and explicit consent lifecycle.
- MediaPipe Tasks `FaceLandmarker` adapter extracting normalized eye, iris, blink, and head-pose features.
- Polynomial ridge-regression gaze estimator, EMA/velocity signal filter, and 9-point calibration with holdout validation.
- Loopback-only (`127.0.0.1`) authenticated FastAPI API (`/api/v1/*`) with pairing codes, Bearer auth, origin checks, rate limiting, and size limits.
- Chrome Manifest V3 TypeScript extension with article extraction, manual selection fallback, `Intl.Segmenter` word segmentation, `Range` API word geometry, and 9-point calibration overlay.
- Dispersion-based fixation detector, spatial line/word mapper, skip/revisit detection, and reading speed learning.
- SQLite + SQLAlchemy persistence with ordered schema migrations and privacy-safe defaults.
- PySide6 desktop application (`Dashboard`, `Article Detected`, `Calibration` + visual gaze debugger, `Active Session`, `Session Report`, `Settings & Privacy`).
- Unit, integration, contract, simulation, and performance test suites plus documentation in `docs/`.
