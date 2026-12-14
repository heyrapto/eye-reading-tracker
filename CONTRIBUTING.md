# Contributing to Reading Tracker

Thank you for your interest in improving Reading Tracker!

## Development Workflow

1. Clone the repository and sync Python dependencies:
   ```bash
   uv sync --python 3.12 --all-groups
   uv run python scripts/download_models.py
   ```
2. Build and test the Chrome extension:
   ```bash
   cd browser-extension && npm install && npm run typecheck && npm run build && npm test
   ```
3. Run Python checks before opening a pull request:
   ```bash
   uv run ruff format --check src tests scripts
   uv run ruff check src tests scripts
   uv run mypy src tests scripts
   uv run pytest
   ```

## Architectural Rules

- Keep `src/reading_tracker/domain/` free of OpenCV, MediaPipe, FastAPI, SQLite, SQLAlchemy, and PySide6 imports.
- Add tests alongside every behavioral change.
- Never log raw webcam frames, bearer tokens, or private article content.
