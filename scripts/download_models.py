"""Download the official MediaPipe Face Landmarker task model locally."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import urllib.request
from pathlib import Path

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "face_landmarker/face_landmarker/float16/latest/face_landmarker.task"
)
MODEL_FILENAME = "face_landmarker.task"
MIN_EXPECTED_BYTES = 1_000_000  # ~3.7 MB expected


def default_models_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "models"


def download_face_landmarker(*, models_dir: Path, force: bool = False) -> Path:
    """Download face_landmarker.task into models_dir safely using an atomic temp file."""
    models_dir.mkdir(parents=True, exist_ok=True)
    target = models_dir / MODEL_FILENAME

    if target.exists() and not force and target.stat().st_size >= MIN_EXPECTED_BYTES:
        print(f"Model already present at {target} ({target.stat().st_size:,} bytes)")
        return target

    tmp_path = models_dir / f"{MODEL_FILENAME}.downloading"
    print(f"Downloading MediaPipe Face Landmarker from {MODEL_URL}...")
    req = urllib.request.Request(MODEL_URL, headers={"User-Agent": "ReadingTracker/0.1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp, tmp_path.open("wb") as out:
        shutil.copyfileobj(resp, out)

    size = tmp_path.stat().st_size
    if size < MIN_EXPECTED_BYTES:
        tmp_path.unlink(missing_ok=True)
        raise RuntimeError(f"Downloaded model appears incomplete ({size} bytes).")

    digest = hashlib.sha256(tmp_path.read_bytes()).hexdigest()
    tmp_path.replace(target)
    print(f"Saved {target} ({size:,} bytes, sha256={digest[:16]}...)")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Download local vision models for Reading Tracker."
    )
    parser.add_argument("--models-dir", type=Path, default=default_models_dir())
    parser.add_argument("--force", action="store_true", help="Re-download even if present.")
    args = parser.parse_args(argv)
    download_face_landmarker(models_dir=args.models_dir, force=args.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
