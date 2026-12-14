# System Architecture

Reading Tracker uses a modular, event-driven architecture separating pure domain rules from application coordination, computer vision adapters, browser integration, persistence, and PySide6 presentation.

## Layer Overview

```text
Chrome Tab (DOM + Range API)
   │  Extension internal messaging
   ▼
Chrome Service Worker (MV3)
   │  Authenticated Loopback HTTP (127.0.0.1:8765, Bearer token)
   ▼
FastAPI Local API (infrastructure/api)
   │
   ▼
Application Services (application/services)
   ├── ReadingSessionCoordinator ◄─── CameraVisionWorker (OpenCV + MediaPipe)
   ├── CalibrationService        ◄─── NinePointCalibrator + PolynomialGazeEstimator
   └── HistoryAndSettingsService ◄─── SQLAlchemy Repositories (SQLite)
   │
   ▼
PySide6 Desktop UI (presentation/viewmodels + presentation/desktop)
```

## Key Architectural Guarantees

- **Pure Domain Layer (`domain/`):** Contains entities, value objects, enums, domain events, and `Protocol` interfaces with zero imports from OpenCV, MediaPipe, FastAPI, SQLite, SQLAlchemy, or PySide6.
- **Off-UI-Thread Vision (`vision/camera/`):** `CameraVisionWorker` runs capture and inference on dedicated background threads using a bounded `LatestFrameBuffer` (`maxlen=2`) so UI rendering never blocks and stale frames do not accumulate latency.
- **Replaceable Adapters (`domain/interfaces/`):** `CameraSource`, `FaceLandmarkerProvider`, `GazeEstimator`, `GazeProvider`, `BrowserContentProvider`, `PDFContentProvider`, `ScreenContentProvider`, and repository interfaces allow adding PDFs, other browsers, or hardware eye trackers without rewriting core reading progression logic.
- **Consistent Coordinate & Clock Conventions:** All browser word geometry and calibrated gaze samples use CSS viewport pixels; elapsed durations use `time.monotonic()`, while persisted timestamps use timezone-aware UTC `datetime`.
