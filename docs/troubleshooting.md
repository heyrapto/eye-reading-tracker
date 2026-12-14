# Troubleshooting

## Camera Permission Denied on macOS

- Open **System Settings > Privacy & Security > Camera** and ensure your terminal / Python app (or bundled app) is allowed to access the camera.
- Click **Retry Camera** in the desktop **Dashboard** after granting permission.

## MediaPipe Model Missing Error

If you see `MediaPipe Face Landmarker model missing`:

```bash
uv run python scripts/download_models.py
```

## Extension Shows "App Offline" or Pairing Fails

1. Ensure the Reading Tracker desktop app is running (`uv run reading-tracker`).
2. Confirm the API URL in the extension popup matches `http://127.0.0.1:8765`.
3. Copy the current 6-character **Pairing Code** from the desktop **Dashboard** (click **New Pairing Code** to refresh it if needed).
4. Remember Chrome extensions cannot run content scripts on restricted pages like `chrome://extensions` or Chrome Web Store pages — open a normal `http://`, `https://`, or local `file://` article page.

## Article Not Detected Automatically

- Some custom web apps do not use `<article>` or `<main>` markup.
- Click **Select Area** in the Chrome extension popup, then click the main text block directly on the webpage.

## Poor Calibration Quality or Drifting Gaze

- Sit with even front-facing lighting (avoid strong backlighting behind you).
- Ensure only one face is visible in the webcam frame.
- Avoid moving your chair or resizing/zooming Chrome after calibration; if you resize Chrome, run **9-Point Calibration** again.
