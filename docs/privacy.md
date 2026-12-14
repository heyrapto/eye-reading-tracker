# Privacy & Security

Reading Tracker is built as a local-first personal companion rather than surveillance software.

## Data Processed vs. Persisted

| Data Category | Processed in Memory | Persisted Locally | Sent Externally |
|---|---|---|---|
| Raw webcam frames | Yes (in worker RAM, optionally previewed in UI) | **Never** | **Never** |
| Facial / iris landmarks | Yes (converted to `EyeFeatures`) | **Never** | **Never** |
| Calibration regression weights & metrics | Yes | Yes (`calibrations` table) | **Never** |
| Article metadata (title, URL, word count, SHA-256 hash) | Yes | Yes (`documents` table) | **Never** |
| Full article text | Yes (during active session only) | **Off by default** (opt-in in Settings) | **Never** |
| Reading session stats & paragraph coverage % | Yes | Yes (`sessions`, `paragraph_progress`) | **Never** |

## Security Controls

- **Explicit Webcam Consent:** Camera capture never starts automatically on launch; it starts only when you click **Enable Camera**.
- **Loopback-Only Local API:** The FastAPI server binds strictly to `127.0.0.1` and refuses non-loopback hosts like `0.0.0.0`.
- **Pairing + Bearer Authentication:** The Chrome extension must pair using a local pairing code displayed in the desktop app (`POST /api/v1/connection/pair`) and present a `Bearer` token stored in `chrome.storage.local`.
- **Origin & CORS Restriction:** Requests from untrusted `http://` or `https://` web pages are rejected (`403 Forbidden`); CORS allows `chrome-extension://<id>` origins only.
- **Log Redaction:** Authentication tokens are redacted in logs; raw frames and article contents are never logged.
- **History Deletion:** Individual sessions or all reading history and calibrations can be deleted from the Dashboard and Settings screens.
