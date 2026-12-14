"""Launch Reading Tracker in development mode."""

from __future__ import annotations

import os
import sys

from reading_tracker.__main__ import main as app_main


def main() -> int:
    os.environ.setdefault("READING_TRACKER_ENVIRONMENT", "development")
    os.environ.setdefault("READING_TRACKER_LOG_LEVEL", "DEBUG")
    return app_main()


if __name__ == "__main__":
    sys.exit(main())
