# Development Guide

## Running Checks

### Python

```bash
uv run ruff format --check src tests scripts
uv run ruff check src tests scripts
uv run mypy src tests scripts
uv run pytest
```

### Chrome Extension

```bash
cd browser-extension
npm run typecheck
npm run build
npm test
```

## Test Structure

- `tests/unit/` — Pure domain rules, article analyzer, calibration/gaze math, fixation detection, line mapping, MediaPipe feature extraction.
- `tests/integration/` — Camera worker lifecycle/disconnection, SQLite migrations & persistence, real MediaPipe `.task` loading, offscreen PySide6 UI instantiation.
- `tests/contract/` — FastAPI schema validation, pairing/auth/origin security, payload size limits, API versioning.
- `tests/simulation/` — Deterministic synthetic reading scenarios (ordered reading, skipping, revisiting, looking away, losing face, poor calibration, scrolling, pause/resume).
- `tests/performance/` — Latency budget verification for gaze inference and spatial word lookup.
- `tests/fixtures/pages/` — Reproducible HTML test pages (`semantic_article.html`, `main_container.html`, `dynamic_article.html`).

## Adding New Adapters

Implement the corresponding `Protocol` in `src/reading_tracker/domain/interfaces/` (such as `PDFContentProvider`, `ScreenContentProvider`, or `GazeProvider`) inside `infrastructure/` and wire it in `src/reading_tracker/bootstrap.py` without modifying `domain/` or `reading/`.
