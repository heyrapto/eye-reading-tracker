# Reading Tracker

A local-first desktop reading companion that uses webcam-based eye tracking and a Chrome Manifest V3 extension to estimate reading progression across real word and line geometry on the page.

> **Disclaimer:** Estimated reading coverage reflects visual attention derived from calibrated gaze samples and is **not** a verified measure of reading comprehension.

## Key Features

- **100% Local Processing:** All webcam capture (OpenCV), facial/iris landmark inference (MediaPipe Face Landmarker), polynomial ridge-regression gaze mapping, and reading progression run locally.
- **Privacy First:** Explicit camera consent, zero saved webcam footage, loopback-only (`127.0.0.1`) authenticated API, and article text omitted from SQLite persistence by default.
- **Browser Word-Level Geometry:** Chrome MV3 TypeScript extension extracts articles, segments words using Unicode-aware `Intl.Segmenter`, and maps visible word bounding boxes via the `Range` API.
- **Nine-Point Calibration + Holdout Validation:** Evaluates calibration accuracy on separate holdout points and automatically invalidates profiles when viewport dimensions or zoom change substantially.
- **Reading Progression & Reports:** Dispersion-based fixation detection, spatial line/word lookup, paragraph coverage, skip candidates, revisit/regression detection, active vs. away timing, and JSON report export.

## Documentation

- [Usage Instructions](docs/usage.md)
- [Installation Guide](docs/installation.md)
- [System Architecture](docs/architecture.md)
- [Calibration & Gaze Estimation](docs/calibration.md)
- [Privacy & Security](docs/privacy.md)
- [Development Guide](docs/development.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Manual Testing Checklist](docs/manual-testing.md)

## Quick Start

```bash
# 1. Sync Python 3.12 environment
uv sync --python 3.12 --all-groups

# 2. Download MediaPipe Face Landmarker model
uv run python scripts/download_models.py

# 3. Build the Chrome extension
cd browser-extension && npm install && npm run build && cd ..

# 4. Launch Reading Tracker desktop app
uv run reading-tracker
```
