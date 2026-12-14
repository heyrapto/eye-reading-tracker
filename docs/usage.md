# Usage Instructions

This guide walks through using **Reading Tracker** from initial launch to reviewing a reading session report.

## 1. Prerequisites

1. Complete installation in [Installation Guide](installation.md), including:
   - Python environment synced (`uv sync --python 3.12 --all-groups`)
   - MediaPipe Face Landmarker model downloaded (`uv run python scripts/download_models.py`)
   - Chrome extension built (`cd browser-extension && npm install && npm run build`)
2. Load the Chrome extension:
   - Open `chrome://extensions` in Google Chrome.
   - Enable **Developer mode** (top right).
   - Click **Load unpacked** and select the `browser-extension/` directory.

## 2. Launch the Desktop Application

Start the Reading Tracker desktop application:

```bash
uv run reading-tracker
```

On startup:
- The local authenticated API starts on `http://127.0.0.1:8765`.
- The desktop window opens with the **Dashboard**, top-bar **Extension Pairing** button (showing your 6-character pairing code, e.g. `AB12CD`), and a **Camera** status pill.
- The webcam remains **OFF** until you explicitly allow camera access.

## 3. Pair the Chrome Extension (First Time)

1. Click the **Reading Tracker Companion** icon in Chrome's toolbar.
2. Confirm the **Desktop API URL** is `http://127.0.0.1:8765`.
3. Click the link icon in the top-right of the desktop app to view the 6-character **Pairing Code**, enter it in the Chrome popup, and click **Connect Extension**.
4. Once paired, the extension stores its Bearer token locally in `chrome.storage.local` and shows **Connected**.

## 4. Camera Permission & Startup Consent

Reading Tracker asks for camera consent before calibrating or tracking an article:
- **In Chrome while reading an article:** Clicking **9-Point Calibration** or **Start Reading** when the camera is off opens an inline **Enable Local Camera Tracking?** prompt inside the Chrome popup with **Allow Camera & Continue**.
- **In the Desktop App:** Detecting a new article or clicking **Enable Camera** / **Start Reading** opens the **Enable Local Camera Tracking?** consent modal.
- Confirming consent triggers the native macOS **Camera Permission** prompt (`AVFoundation`) if not yet authorized. If macOS previously blocked access, click **Open Privacy Settings** to allow camera access under **System Settings → Privacy & Security → Camera**, then click **Retry Camera**.
- No camera frames are ever recorded or saved to disk, and you can stop the camera immediately at any time.

## 5. Open and Detect an Article in Chrome

1. Navigate to an article in Google Chrome (or open one of the bundled test pages in `tests/fixtures/pages/semantic_article.html`).
2. Click the **Reading Tracker** extension icon in Chrome.
3. The extension automatically extracts the article container (`<article>`, `<main>`, or scored text block), counts words using Unicode segmentation, and syncs the metadata to the desktop app.
4. Check the **Article Detected** tab in the desktop app to review:
   - Title and website
   - Word, paragraph, and sentence counts
   - Estimated reading duration at your current WPM profile
5. If automatic detection misses the right block on an unusual webpage, click **Select Area** in the extension popup and click the article container on the page.

## 5. Pre-Reading Camera Test & Nine-Point Calibration

> Always calibrate after changing browser window size, zoom level, or sitting position.

1. Keep Chrome visible on screen with your article tab active.
2. Open the **Reading Tracker** extension popup and click **Start Reading** (if uncalibrated) or **9-Point Calibration**.
3. If the camera is off, confirm **Allow Camera & Continue** in the popup.
4. A **Pre-Reading Camera Check** overlay appears over the article and checks in real time:
   - Camera feed active
   - Single face lock centered
   - Eye landmarks clear (not blinking / obstructed)
   - Adequate lighting
5. Once locked, it advances automatically into the **9-point calibration + 4 validation targets**, showing a live sample counter (`0..8`) inside each dot as it tracks your eyes in real time (`Esc` cancels at any time).
6. When complete, inspect your **Quality**, **Mean Error (px)**, and **Confidence**, then click **Start Reading Now** (or **Recalibrate**).

## 6. Read Naturally with Live Word Highlighting

1. During an active session, Reading Tracker highlights the **word you are currently reading** directly over the Chrome webpage (without altering the website's layout) and displays a subtle corner status pill (`Tracking • 34% • 215 WPM`).
2. If you look away from the article, blink, or pause, the word highlight hides automatically until your gaze returns.
3. In the desktop app's **Session** tab, you can also view the **Live Article Preview** showing covered vs. current words in real time.
4. Use **Pause** / **Resume** in either the extension popup or the desktop app whenever you take a break.

## 8. Review & Export Your Session Report

1. Click **Stop Session** in the Chrome extension popup or **Stop Session & Generate Report** in the desktop app.
2. The **Session Report** tab opens automatically with:
   - Estimated word, line, and paragraph coverage
   - Total duration vs. active reading duration
   - Observed reading speed (WPM)
   - Potentially skipped paragraphs
   - Revisited paragraphs and revisit count
   - Tracking reliability & calibration quality
   - Per-paragraph coverage table
3. Click **Export JSON** to save a copy of the report, or revisit past sessions anytime from the **Dashboard** table.

> **Important:** Estimated coverage reflects visual attention derived from calibrated gaze samples and is **not** a verified measure of reading comprehension.

## 9. Manage Privacy & Data

- Open **Settings & Privacy** in the desktop app to adjust default WPM, camera device/FPS, or opt-in article text retention (disabled by default).
- Use **Delete Selected** on the Dashboard or **Delete All Reading History** in Settings to erase stored sessions and document metadata at any time.
