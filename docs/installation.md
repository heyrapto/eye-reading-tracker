# Installation Guide

## Supported Platforms

- **OS:** macOS (Apple Silicon / Intel)
- **Python:** 3.12 or 3.13 (`>=3.12,<3.14`)
- **Browser:** Google Chrome (Manifest V3)
- **Node.js:** 20+ (tested on Node 24 LTS) for building the Chrome extension

## 1. Install Dependencies

Using `uv` (recommended):

```bash
uv sync --python 3.12 --all-groups
```

## 2. Download the MediaPipe Face Landmarker Model

```bash
uv run python scripts/download_models.py
```

This downloads Google MediaPipe's `face_landmarker.task` (~3.7 MB) into `models/face_landmarker.task`. See `models/README.md` for model provenance and licensing.

## 3. Build the Desktop Web UI & Chrome Extension

```bash
cd src/reading_tracker/presentation/web
npm install
npm run build
cd ../../../..

cd browser-extension
npm install
npm run typecheck
npm run build
cd ..
```

Then load `browser-extension/` in Chrome via `chrome://extensions` with **Developer mode** enabled.

## 4. Launch Reading Tracker

```bash
uv run reading-tracker
```

For headless API-only mode (useful for extension development):

```bash
uv run reading-tracker --headless
```
