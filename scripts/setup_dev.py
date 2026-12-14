"""Development environment setup helper."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    print("1. Downloading MediaPipe Face Landmarker model...")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "download_models.py")], check=True)

    npm = shutil.which("npm")
    web_dir = ROOT / "src" / "reading_tracker" / "presentation" / "web"
    if npm is not None and web_dir.exists():
        print("2. Building Desktop Web UI...")
        subprocess.run([npm, "install"], cwd=web_dir, check=True)
        subprocess.run([npm, "run", "build"], cwd=web_dir, check=True)

    ext_dir = ROOT / "browser-extension"
    if npm is not None and ext_dir.exists():
        print("3. Building Chrome extension...")
        subprocess.run([npm, "install"], cwd=ext_dir, check=True)
        subprocess.run([npm, "run", "build"], cwd=ext_dir, check=True)
    else:
        print("Skipping Chrome extension build (npm not found on PATH).")

    print("Setup complete. Run the app with: uv run reading-tracker")
    return 0


if __name__ == "__main__":
    sys.exit(main())
