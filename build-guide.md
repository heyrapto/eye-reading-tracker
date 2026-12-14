# Reading Tracker
## Complete Engineering Build Guide & Agent Execution Specification

**Project type:** Local-first desktop application with browser integration  
**Primary language:** Python  
**Initial platform:** macOS + Google Chrome  
**Architecture:** Modular, event-driven, extensible  
**Processing:** 100% local  
**External APIs:** None required  
**Development objective:** Production-quality MVP with a foundation for future open-source distribution.

---

# 1. Project Overview

Build a desktop application that monitors a user's reading activity through webcam-based eye tracking.

The application should be able to identify an article, analyze its contents before the user starts reading, estimate the reading duration, track eye movement while the user reads, and produce a report showing how much content the user appears to have covered.

The application must not simply measure scrolling or time spent on a webpage.

Its primary purpose is to estimate reading progression using eye movements and the actual positions of words on the screen.

## Core user experience

1. The user opens an article in Chrome.
2. The user launches the Reading Tracker desktop application.
3. The application detects the active article through the Chrome extension.
4. It extracts and analyzes the article.
5. It calculates the estimated reading duration.
6. The user completes a short eye-tracking calibration.
7. The user starts reading.
8. The application tracks estimated gaze coordinates and maps them to article text.
9. It identifies words, lines and paragraphs that appear to have received sufficient visual attention.
10. When the session ends, it generates a reading report.

The experience should feel like a personal reading companion, not surveillance software.

## Product principles

- Local processing by default.
- Camera activation only after explicit user consent.
- No recording or saving webcam footage.
- No mandatory AI or LLM integration.
- No unnecessary network requests.
- Clear distinction between estimated reading progress and verified comprehension.
- Clean separation of business logic from infrastructure.
- No hardcoded assumptions that prevent future platform expansion.
- Every major subsystem must be independently testable.

---

# 2. MVP Scope

Do not attempt to support every application on the computer in the first release.

The initial release should focus on browser-based reading because browser pages expose their actual text, structure and layout.

## Must-have features

### A. Article detection

Detect the article currently open in Chrome.

Extract:

- Article title.
- Article URL.
- Word count.
- Paragraph count.
- Sentence count.
- Individual words.
- Word order.
- Paragraph boundaries.
- Visible word positions.
- Current viewport dimensions.
- Scroll position.

Support semantic article elements, main content containers and a user-selectable article area when automatic detection fails.

Ignore:

- Navigation menus.
- Advertisements.
- Hidden elements.
- Scripts.
- Buttons.
- Footers.
- Unrelated sidebars.

Avoid tracking the entire webpage indiscriminately.

### B. Article analysis

Before reading, calculate:

- Total word count.
- Number of paragraphs.
- Number of sentences.
- Average sentence length.
- Estimated reading duration.
- Estimated reading speed.
- Text complexity, where feasible.

Reading duration should be calculated using the user's learned reading speed.

Initial fallback:

`estimated_minutes = total_words / default_words_per_minute`

Use a configurable initial reading speed of 200 WPM.

Do not introduce LLMs to perform basic text analysis.

### C. Camera and eye tracking

The application must:

- Request webcam permission.
- Detect a face.
- Detect facial landmarks.
- Identify eye and iris landmarks.
- Estimate eye position.
- Estimate head orientation.
- Identify blinks and tracking interruptions.
- Calculate estimated gaze coordinates.
- Smooth noisy measurements.

The camera pipeline must run independently of the desktop UI.

### D. Calibration

Implement a nine-point calibration system.

The user looks at nine points displayed over the article viewport.

For every target:

1. Display a calibration marker.
2. Capture eye landmark features.
3. Collect a short sequence of measurements.
4. Reject invalid frames.
5. Calculate representative features.
6. Associate those features with the target coordinates.

Train a mapping from eye features to browser viewport coordinates.

Provide calibration quality feedback.

Allow recalibration whenever:

- Browser viewport dimensions change.
- Screen configuration changes.
- Tracking accuracy deteriorates.
- The user explicitly requests it.

Never pretend that an uncalibrated gaze estimate is accurate.

### E. Reading progression

Track:

- Current estimated reading position.
- Words receiving estimated fixation.
- Lines covered.
- Paragraphs covered.
- Sections that appear skipped.
- Revisited sections.
- Reading duration.
- Active reading duration.
- Time spent away from the reading area.

The system must distinguish between:

- Looking at the article.
- Looking outside the article.
- Eyes not detected.
- Camera unavailable.
- Tracking confidence too low.
- Reading paused.

### F. Reading report

Generate a report containing:

- Article information.
- Estimated reading time.
- Actual session duration.
- Active reading duration.
- Estimated reading speed.
- Estimated word coverage.
- Line coverage.
- Paragraph coverage.
- Potentially skipped sections.
- Revisited sections.
- Tracking quality.
- Calibration quality.

Never describe estimated visual attention as proof of comprehension.

---

# 3. Technology Stack

Use the following technologies unless an implementation issue provides a strong reason to replace one.

## Python application

| Technology | Purpose |
|---|---|
| Python 3.11+ | Main application language |
| OpenCV | Webcam access and image processing |
| MediaPipe Tasks | Facial and eye landmarks |
| NumPy | Numerical operations |
| SciPy | Filtering and signal processing |
| PySide6 | Desktop application interface |
| FastAPI | Local browser communication |
| Pydantic | Data validation |
| SQLAlchemy | Database access |
| SQLite | Local persistence |
| pytest | Automated testing |
| Ruff | Formatting and linting |
| mypy | Static type checking |

Use compatible, tested dependency versions. Maintain a lockfile and document the supported Python and operating-system versions.

## Browser extension

Use:

- Chrome Manifest V3.
- TypeScript.
- Chrome Extension APIs.
- DOM TreeWalker.
- Range API.
- Intl.Segmenter where available.

The extension should be a lightweight integration layer, not another application containing the core business logic.

## Computer vision

Use MediaPipe Face Landmarker through its Tasks API.

The Face Landmarker provides 3D facial landmarks and optional blendshape and facial transformation outputs.

The application should use those landmarks as input to its own gaze estimation pipeline.

Do not assume that iris detection alone gives accurate screen coordinates.

## Important implementation decision

Do not make PyTorch mandatory for the first MVP.

Start with conventional numerical methods for gaze estimation and calibration.

A polynomial regression model or regularized least-squares mapping should be sufficient for the initial prototype.

Keep the gaze estimation interface replaceable so that a more advanced machine-learning model can be introduced later.

---

# 4. System Architecture

Use a modular architecture with clear separation between:

1. Domain logic.
2. Application services.
3. Infrastructure adapters.
4. External integrations.
5. Presentation interfaces.

The domain must not depend directly on OpenCV, MediaPipe, FastAPI, SQLite or PySide6.

## High-level architecture

```text
                 CHROME BROWSER
                       |
                       |
              CHROME EXTENSION
                       |
              Local authenticated API
                       |
                       v
              APPLICATION SERVICES
                       |
          +------------+-------------+
          |            |             |
          v            v             v
      CONTENT       READING       SESSION
      ANALYSIS      ENGINE        MANAGER
          |            ^             |
          |            |             |
          |       GAZE ENGINE        |
          |            ^             |
          |            |             |
          |       CALIBRATION        |
          |            ^             |
          |            |             |
          |       COMPUTER VISION    |
          |            ^             |
          |            |             |
          |       WEBCAM              |
          |                          |
          +------------+-------------+
                       |
                 PERSISTENCE
                       |
                    SQLITE
                       |
                       v
                DESKTOP INTERFACE
                    PYSIDE6
```

The desktop application manages the overall session.

The browser extension supplies article information and visible text geometry.

The camera subsystem supplies gaze estimates.

The reading engine combines these inputs to estimate reading progression.

## Architectural requirements

- Use dependency injection where it improves replaceability and testing.
- Use interfaces or Python Protocols for major external dependencies.
- Avoid circular imports.
- Keep modules focused on one responsibility.
- Avoid giant service classes.
- Avoid global mutable application state.
- Keep camera processing independent of GUI rendering.
- Make errors explicit and recoverable.
- Use typed data models at subsystem boundaries.
- Keep browser-specific code outside the domain layer.

---

# 5. Recommended Project Structure

Create a clean repository with this structure.

```text
reading-tracker/
│
├── AGENTS.md
├── README.md
├── LICENSE
├── NOTICE
├── CHANGELOG.md
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── SECURITY.md
├── pyproject.toml
├── uv.lock
├── .gitignore
├── .editorconfig
│
├── docs/
│   ├── architecture.md
│   ├── development.md
│   ├── installation.md
│   ├── privacy.md
│   ├── calibration.md
│   ├── troubleshooting.md
│   │
│   └── decisions/
│       ├── 0001-modular-architecture.md
│       ├── 0002-browser-extension.md
│       ├── 0003-local-processing.md
│       └── 0004-storage-strategy.md
│
├── src/
│   └── reading_tracker/
│       ├── __init__.py
│       ├── __main__.py
│       ├── bootstrap.py
│       │
│       ├── domain/
│       │   ├── entities/
│       │   ├── value_objects/
│       │   ├── enums/
│       │   ├── events/
│       │   └── interfaces/
│       │
│       ├── application/
│       │   ├── services/
│       │   ├── use_cases/
│       │   ├── commands/
│       │   └── queries/
│       │
│       ├── vision/
│       │   ├── camera/
│       │   ├── landmarks/
│       │   ├── gaze/
│       │   ├── calibration/
│       │   ├── filtering/
│       │   └── models/
│       │
│       ├── reading/
│       │   ├── extraction/
│       │   ├── segmentation/
│       │   ├── analysis/
│       │   ├── progression/
│       │   ├── coverage/
│       │   └── reporting/
│       │
│       ├── infrastructure/
│       │   ├── api/
│       │   ├── database/
│       │   ├── camera/
│       │   ├── browser/
│       │   ├── config/
│       │   └── logging/
│       │
│       ├── presentation/
│       │   ├── desktop/
│       │   ├── components/
│       │   ├── viewmodels/
│       │   └── resources/
│       │
│       └── shared/
│           ├── types.py
│           ├── exceptions.py
│           └── constants.py
│
├── browser-extension/
│   ├── manifest.json
│   ├── package.json
│   ├── tsconfig.json
│   ├── src/
│   │   ├── background/
│   │   ├── content/
│   │   ├── extraction/
│   │   ├── geometry/
│   │   ├── calibration/
│   │   ├── messaging/
│   │   ├── popup/
│   │   └── shared/
│   └── tests/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── contract/
│   ├── fixtures/
│   └── performance/
│
├── scripts/
│   ├── download_models.py
│   ├── setup_dev.py
│   └── run_dev.py
│
├── models/
│   └── README.md
│
└── .github/
    └── workflows/
        ├── python-ci.yml
        └── extension-ci.yml
```

You may adjust the exact folder structure when implementation requires it, but preserve the separation of responsibilities.

Do not create empty modules just to make the structure appear complete.

---

# 6. Core Domain Models

Define strong domain models before implementing the integrations.

At minimum, implement the following concepts.

## ReadingDocument

Represents the article being read.

Fields:

- id
- title
- url
- word_count
- paragraph_count
- sentence_count
- estimated_reading_seconds
- reading_speed_wpm
- extracted_at

## ReadingParagraph

Fields:

- id
- document_id
- paragraph_index
- text
- starting_word_index
- ending_word_index

## ReadingWord

Fields:

- id
- document_id
- paragraph_index
- word_index
- text
- start_offset
- end_offset

The word index must remain stable throughout a reading session.

## WordGeometry

Represents the visual position of a word in the browser.

Fields:

- word_index
- x
- y
- width
- height
- viewport_id
- timestamp

Use browser CSS coordinates consistently.

## GazeSample

Fields:

- timestamp
- x
- y
- confidence
- face_detected
- blink_detected
- tracking_valid

Coordinates should use the calibrated viewport coordinate system.

## Fixation

Fields:

- id
- start_timestamp
- end_timestamp
- duration
- center_x
- center_y
- dispersion
- confidence

## ReadingSession

Fields:

- id
- document_id
- started_at
- ended_at
- active_duration
- total_duration
- current_reading_speed
- estimated_coverage
- tracking_quality
- status

## ReadingProgress

Fields:

- document_id
- covered_words
- covered_lines
- covered_paragraphs
- skipped_candidates
- revisited_sections
- last_estimated_word_index

Use appropriate enums for session status, tracking status and coverage status.

All timestamps should use a consistent timezone-aware representation for persisted records. Use monotonic clocks for elapsed-time calculations.

---

# 7. Camera and Computer Vision Implementation

This subsystem should be independent of the rest of the application.

## CameraSource interface

Create an interface responsible for obtaining frames.

It should support:

- Starting the camera.
- Stopping the camera.
- Reading frames.
- Reporting camera state.
- Reporting camera errors.
- Releasing resources safely.

Implement an OpenCV adapter.

Do not make the entire application depend directly on `cv2.VideoCapture`.

## Frame processing

Use a dedicated worker thread for camera acquisition and inference.

Recommended initial processing target:

10–15 frames per second.

Do not queue an unlimited number of frames.

Use a bounded queue, preferably with the latest frame taking priority, so that slow processing does not cause tracking latency to grow continuously.

Handle:

- Camera disconnection.
- Permission denial.
- No face detected.
- Multiple faces.
- Poor lighting.
- User leaving the frame.

## MediaPipe adapter

Create a `FaceLandmarkerProvider`.

Its responsibility is to:

1. Load the configured model.
2. Initialize MediaPipe.
3. Receive image frames.
4. Run landmark detection.
5. Extract required eye landmarks.
6. Extract relevant facial pose information.
7. Return normalized feature data.

Keep MediaPipe landmark indexing and implementation-specific assumptions inside this adapter.

Do not spread landmark indexes across unrelated modules.

The application should depend on a normalized `EyeFeatures` object, not raw MediaPipe results.

## Gaze feature extraction

Implement features from:

- Iris center positions.
- Eye corner positions.
- Eye aspect ratios.
- Relative iris positions inside each eye.
- Head position.
- Head orientation.
- Eye visibility.
- Face confidence.

Normalize these features so that reasonable head-position variation does not immediately invalidate calibration.

Do not assume that a fixed iris position corresponds to the same screen position for every user.

## Gaze estimation

Build an independent `GazeEstimator` interface.

Initial implementation:

- Extract normalized eye features.
- Load the user's calibration mapping.
- Apply the mapping.
- Estimate viewport x/y coordinates.
- Return a confidence value.
- Mark unusable predictions as invalid.

Use regularized least squares or polynomial regression as the initial model.

Make the model configurable and versioned.

Never silently use an outdated calibration profile after substantial viewport changes.

## Filtering

Implement a filtering layer to reduce webcam noise.

Start with:

- Exponential moving average or equivalent smoothing.
- Velocity estimation.
- Dispersion-based fixation detection.
- Blink and tracking-loss rejection.

Avoid excessive smoothing because it can shift gaze positions and make the estimated reading position lag behind actual eye movement.

Make filtering parameters configurable.

---

# 8. Calibration System

Calibration is a fundamental part of the project, not an optional enhancement.

## Nine-point calibration

The browser extension should display calibration markers over the actual article viewport.

Use nine positions distributed across the usable viewport.

For each marker:

1. Instruct the user to look at the marker.
2. Collect valid eye-feature samples.
3. Use a configurable sampling duration.
4. Reject blinks and low-confidence samples.
5. Calculate representative feature values.
6. Save the relationship between features and target coordinates.

Train a mapping for horizontal and vertical viewport coordinates.

## Calibration validation

Do not evaluate calibration using only the same points used to train it.

Add a validation stage using separate samples or a holdout set.

Calculate:

- Mean prediction error.
- Median prediction error.
- Error distribution.
- Percentage of valid predictions.
- Calibration confidence.

Report quality to the user.

Use configurable quality thresholds based on testing rather than assuming one universal webcam accuracy threshold.

Allow recalibration.

## Calibration persistence

Store calibration information locally.

A calibration profile should include:

- Model version.
- Feature extraction version.
- Viewport dimensions.
- Calibration date.
- Regression parameters.
- Validation error.
- Camera configuration.

A profile must be invalidated or re-evaluated when the underlying feature mapping becomes incompatible.

---

# 9. Browser Extension

The browser extension is responsible for understanding the article and its layout.

It is not responsible for computer vision.

## Manifest V3

Implement a Chrome Manifest V3 extension.

Use a background service worker and content scripts.

Keep permissions minimal.

Avoid requesting broad permissions that are not needed.

Provide a popup with:

- Connection status.
- Detected article title.
- Word count.
- Start reading button.
- Pause reading button.
- Stop session button.
- Article extraction status.
- Application connection status.

## Article extraction

Implement an extraction module.

Preferred extraction order:

1. Semantic `<article>` element.
2. Suitable `<main>` element.
3. User-selected content region.
4. A scored content container based on text density.

Ignore unwanted elements.

Do not rely exclusively on page titles or metadata.

Allow manual selection when automatic extraction is inaccurate.

## Word segmentation

Build a stable article representation.

For each article:

- Identify paragraphs.
- Extract visible text nodes.
- Segment words.
- Assign stable word indexes.
- Track paragraph boundaries.
- Preserve the relationship between text and source DOM nodes.

Use Unicode-aware word segmentation.

Avoid a simplistic ASCII-only regex that breaks words with accents, apostrophes or non-English characters.

## Word position mapping

This is an especially important requirement.

Use the browser Range API to identify the bounding rectangle for each word.

The extension should generate geometry containing:

- Word index.
- Paragraph index.
- Line index.
- x coordinate.
- y coordinate.
- Width.
- Height.

Coordinates must use CSS pixels relative to the browser viewport.

Recalculate visible word geometry when:

- The page scrolls.
- The viewport resizes.
- The browser zoom changes.
- The article layout changes.
- Content is dynamically loaded.

Throttle expensive layout calculations.

Do not measure every word on every animation frame.

## Dynamic content

Support common dynamic article layouts where feasible.

Observe relevant mutations without continuously rescanning the entire webpage.

Avoid performance degradation on pages with frequent DOM changes.

Provide a fallback when extraction becomes unreliable.

## Extension-to-Python communication

For the MVP, use a local authenticated HTTP integration.

The Python application should expose a FastAPI server bound exclusively to:

`127.0.0.1`

Use a fixed development port initially, such as `8765`, with configurable production port handling.

The Chrome service worker should communicate with this API.

Do not perform local application API requests directly from untrusted page code.

Use extension messaging between content scripts and the background service worker.

Implement:

- Explicit pairing or token provisioning.
- Bearer-token authentication.
- Strict extension-origin validation.
- Payload schema validation.
- Request size limits.
- Rate limits.
- Error handling.
- API versioning.

CORS must permit the authorized extension origin only.

Never bind the service to `0.0.0.0`.

Do not expose article content or camera data through unauthenticated endpoints.

For a future packaged release, evaluate Chrome Native Messaging as an alternative transport.

---

# 10. Local Application API

Create versioned API routes.

Initial route suggestions:

```text
GET    /health

POST   /api/v1/connection/pair

POST   /api/v1/documents
GET    /api/v1/documents/{document_id}

POST   /api/v1/sessions
GET    /api/v1/sessions/{session_id}
PATCH  /api/v1/sessions/{session_id}

POST   /api/v1/sessions/{session_id}/layout

POST   /api/v1/sessions/{session_id}/events

GET    /api/v1/sessions/{session_id}/report
```

Define every request and response using Pydantic schemas.

Keep the HTTP controllers thin.

Controllers should validate incoming data and delegate work to application services.

Do not implement reading progression logic inside API route functions.

Use request IDs for debugging and structured error responses.

Maintain API versioning so future extensions can evolve without breaking existing integrations.

---

# 11. Reading Analysis Engine

Implement this as a standalone subsystem.

## Reading-time estimation

Initial formula:

```python
estimated_seconds = (
    total_words / reading_speed_wpm
) * 60
```

The default speed is 200 WPM.

Allow personal reading speed profiles.

Potential future profiles:

- General articles.
- Technical documentation.
- Research papers.
- News.
- Books.

Do not make assumptions about complexity that cannot be measured reliably.

Start by recording estimated reading speed from completed sessions with sufficient tracking quality.

Only update a user's reading profile from eligible sessions.

## Fixation detection

A fixation is a period during which gaze remains within a relatively small area.

Implement a dispersion-based fixation detector.

Requirements:

- Configurable minimum duration.
- Configurable dispersion threshold.
- Invalid sample rejection.
- Blink handling.
- Timestamp continuity.
- Exit conditions.
- Regression and rereading support.

Design the algorithm to work with noisy webcam input.

Do not assume every fixation represents intentional reading.

## Line mapping

Map estimated gaze coordinates to visible line geometry.

For each fixation:

1. Identify candidate visible words.
2. Find the nearest plausible line.
3. Determine whether the fixation intersects a word or line region.
4. Record confidence.
5. Update relevant progress statistics.

Use spatial indexing or efficient candidate filtering when necessary.

Avoid comparing every gaze point against every word in a large article.

## Word coverage

Create an estimated word coverage mechanism.

A word may be considered visually covered when:

- Its geometry is available.
- A valid fixation occurs within or near its bounds.
- The fixation lasts sufficiently long.
- Tracking confidence is acceptable.

Keep all thresholds configurable.

Store coverage confidence rather than treating every word as a guaranteed yes/no result.

## Paragraph coverage

A paragraph becomes covered based on its word and line coverage.

Implement a configurable coverage threshold.

Provide clear states:

- Not visited.
- Partially covered.
- Appears covered.
- Tracking uncertain.

## Skipped sections

Detect potential skips by comparing reading progression with word order.

Example:

The user appears to have covered paragraph 1, then paragraph 4, without sufficient evidence of reading paragraphs 2 and 3.

Mark those paragraphs as potential skips.

Do not automatically label them as unread when tracking quality is poor.

## Revisited sections

Detect when the user returns to previously covered lines or paragraphs.

Record revisit events separately from newly covered content.

Do not double-count revisited words as newly covered words.

---

# 12. Reading Completion Logic

Never use scrolling as the primary completion metric.

Never assume that simply spending a specific number of seconds on a paragraph means the paragraph was read.

Use a combination of:

- Gaze location.
- Fixation duration.
- Word position.
- Reading order.
- Line coverage.
- Paragraph coverage.
- Tracking confidence.

The application should display an estimated coverage percentage.

For example:

```text
Article coverage: 86%

Words estimated covered: 2,074 / 2,410
Lines covered: 118 / 142
Paragraphs covered: 34 / 38

Potentially skipped:
- Paragraph 12
- Paragraph 21
- Paragraph 29

Tracking quality: Good
```

These values are illustrative.

If the camera loses the user or calibration quality deteriorates, the application must reduce confidence and stop counting unreliable samples.

The user should be able to finish the session even when some content could not be tracked.

Never force the user to stare at every individual word to satisfy an artificial completion rule.

---

# 13. Desktop Application Interface

Use PySide6.

The UI must be responsive and must not block the camera or API workers.

## Required screens

### A. Dashboard

Show:

- Welcome state.
- Application connection status.
- Camera availability.
- Current reading activity.
- Recent sessions.
- Reading statistics.

### B. Article detected

Show:

- Article title.
- Website.
- Word count.
- Estimated duration.
- Reading speed used.
- Start reading action.

### C. Calibration

Show:

- Calibration instructions.
- Nine-point calibration sequence.
- Camera preview.
- Face detection state.
- Calibration quality.
- Retry action.

The camera preview should be optional and should not be displayed unnecessarily.

### D. Active reading session

Show:

- Article title.
- Estimated completion.
- Elapsed time.
- Active reading time.
- Current paragraph.
- Estimated reading speed.
- Tracking quality.
- Pause and resume controls.
- Stop session action.

Keep the interface relatively small and unobtrusive.

Do not require the user to constantly look at the desktop application instead of the article.

### E. Session report

Show:

- Estimated coverage.
- Reading duration.
- Estimated WPM.
- Covered paragraphs.
- Potential skips.
- Revisited areas.
- Tracking reliability.
- Session history.

## UI engineering rules

- Separate views from business logic.
- Use Qt signals and slots.
- Do not run inference on the UI thread.
- Handle background worker shutdown.
- Use reusable UI components.
- Avoid duplicating state between views.
- Provide meaningful loading, error and empty states.

Do not build a static mock interface and claim the feature is implemented.

All displayed statistics must be connected to real application state.

---

# 14. Storage and Persistence

Use SQLite for the first release.

Use SQLAlchemy for database access.

Do not access SQLite directly throughout the application.

Create repository interfaces and concrete database implementations.

## Suggested tables

### documents

Store:

- ID.
- URL.
- Title.
- Word count.
- Created timestamp.
- Content hash.

### sessions

Store:

- ID.
- Document ID.
- Start time.
- End time.
- Active duration.
- Total duration.
- Estimated coverage.
- Tracking quality.
- Status.

### paragraph_progress

Store:

- Session ID.
- Paragraph index.
- Coverage status.
- Coverage percentage.
- First visited time.
- Last visited time.
- Revisit count.

### calibrations

Store:

- ID.
- Model version.
- Viewport dimensions.
- Regression parameters.
- Validation metrics.
- Created timestamp.

### settings

Store:

- Preferred reading speed.
- Camera configuration.
- Calibration preferences.
- Privacy settings.
- Application preferences.

Use database migrations when the schema evolves.

Do not store raw camera frames.

Do not persist the complete article text by default.

Store article metadata, content hashes and aggregated reading statistics.

If optional debug traces are introduced, make them explicitly opt-in with clear retention controls.

---

# 15. Privacy and Security

Privacy is a core product requirement.

Implement the following safeguards:

1. Webcam access requires explicit user action.
2. Camera processing stays on the local machine.
3. No webcam footage is saved.
4. No external AI APIs.
5. No automatic transmission of article content.
6. Article text is not retained by default.
7. The local API is bound to loopback only.
8. API communication requires authentication.
9. The extension receives minimum necessary permissions.
10. Users can pause or terminate tracking immediately.
11. Users can delete reading history.
12. Application logs must not contain webcam data, authentication tokens or private article contents.

Provide a visible camera-active state.

Implement safe shutdown when the application closes.

The privacy documentation must explain exactly what information is processed and what information is persisted.

---

# 16. Maintainability and Code Quality Standards

These requirements apply to every module.

## Python standards

- Use type hints for public functions and interfaces.
- Use dataclasses or Pydantic models where appropriate.
- Follow PEP 8.
- Use Ruff for formatting and linting.
- Use mypy for static checking.
- Use meaningful variable and function names.
- Prefer small, focused functions.
- Avoid unnecessarily complex inheritance.
- Avoid wildcard imports.
- Avoid duplicated business logic.
- Avoid unnecessary dependencies.
- Handle errors explicitly.
- Use dependency injection for external systems.

## TypeScript standards

- Enable strict TypeScript mode.
- Avoid `any` unless explicitly justified.
- Validate messages crossing process boundaries.
- Separate content scripts from background communication.
- Avoid modifying unrelated website behavior.
- Document DOM extraction assumptions.
- Avoid repeated expensive DOM traversal.

## Configuration

Do not scatter constants throughout the project.

Create centralized configuration for:

- Camera FPS.
- Calibration parameters.
- Fixation thresholds.
- Gaze filtering.
- API port.
- API authentication.
- Reading-speed defaults.
- Storage locations.

Support development and production configurations.

Do not commit secrets or user-specific local paths.

## Logging

Use Python's standard logging infrastructure with structured, readable logs.

Support:

- DEBUG.
- INFO.
- WARNING.
- ERROR.

Never log raw webcam frames or sensitive session content.

---

# 17. Testing Strategy

Testing is mandatory.

Do not rely exclusively on manually testing the application with a webcam.

## Unit tests

Test:

- Article word counting.
- Sentence segmentation.
- Paragraph identification.
- Reading-time calculations.
- Calibration transformations.
- Gaze smoothing.
- Fixation detection.
- Word geometry matching.
- Progress calculations.
- Coverage aggregation.
- Reading-speed updates.

## Integration tests

Test:

- Webcam adapter initialization with a mocked camera.
- MediaPipe adapter output conversion.
- Browser API authentication.
- Article extraction payload validation.
- Database persistence.
- Session lifecycle.
- Report generation.
- Graceful camera shutdown.

## Contract tests

Validate that the browser extension and Python API use compatible schemas.

Include tests for:

- Missing fields.
- Incorrect types.
- Out-of-range coordinates.
- Invalid session IDs.
- Oversized payloads.
- Authentication failures.
- Unsupported API versions.

## Simulation tests

Create a synthetic reading test environment.

Generate simulated gaze points that move through a known sequence of article lines.

Test scenarios including:

1. Reading every line in order.
2. Skipping a paragraph.
3. Returning to a previous paragraph.
4. Looking away from the screen.
5. Losing face detection.
6. Calibration errors.
7. Scrolling while reading.
8. Pausing and resuming.

These tests should make it possible to improve the progression algorithm without repeatedly using a real webcam.

## Manual testing

Document manual testing procedures for:

- Good lighting.
- Low lighting.
- Different camera positions.
- Different screen sizes.
- Different browser zoom levels.
- Long articles.
- Short articles.
- Dynamic webpages.
- Browser viewport resizing.

Create a small collection of reproducible test pages.

Do not test exclusively against one website.

---

# 18. Performance Requirements

The application should remain responsive during continuous reading.

Initial engineering targets:

| Metric | Target |
|---|---|
| Gaze processing | 10–15 FPS |
| UI responsiveness | No blocking inference |
| API | Local only |
| Camera processing | Background worker |
| Article geometry | Visible content prioritized |
| Storage | Asynchronous where needed |
| Frame backlog | Bounded |
| Shutdown | Graceful resource cleanup |

Measure actual performance on the target MacBook before optimizing.

Avoid premature optimization.

Profile:

- Camera acquisition.
- MediaPipe inference.
- Feature extraction.
- Gaze mapping.
- Geometry lookup.
- Database writes.
- UI updates.

Do not process or transmit unnecessary information.

---

# 19. Future Extensibility

The initial implementation must make future additions possible without major architectural changes.

Do not implement all of these features in the MVP.

Create the appropriate interfaces so they can be introduced later.

## A. Multiple browser support

Potential future integrations:

- Firefox.
- Safari.
- Edge.

Introduce a generic `BrowserContentProvider` abstraction.

Chrome-specific code must remain inside the Chrome adapter.

## B. PDF reading

Introduce a `PDFContentProvider`.

Potential implementation:

- PyMuPDF for text extraction.
- Page and line segmentation.
- Word bounding boxes.
- Page transitions.
- PDF reading progression.

The same Reading Engine should be reusable.

## C. Entire-screen tracking

Later support:

- Notion.
- VS Code.
- Desktop PDF readers.
- Local documents.
- Other desktop applications.

Introduce a `ScreenContentProvider` abstraction.

Potential technologies include:

- MSS for screenshot acquisition.
- OCR adapters.
- Operating-system accessibility APIs.

Do not make OCR the primary text extraction method for the browser MVP.

## D. Hardware eye trackers

Introduce a generic `GazeProvider` interface.

Potential providers:

- Webcam gaze estimation.
- External infrared eye trackers.
- Other compatible gaze hardware.

The Reading Engine should not care which gaze provider produced the coordinates.

## E. Reading intelligence

Future features could include:

- Reading habits.
- Reading streaks.
- Personal speed trends.
- Long-term reading analytics.
- Comprehension checkpoints.
- Reading recommendations.
- Focus-session analytics.

Keep these separate from the core gaze engine.

## F. Plugin system

Do not implement a plugin framework prematurely.

However, future browser providers, screen providers, gaze providers and report exporters should be replaceable through stable interfaces.

---

# 20. Open-Source Preparation

This project should be designed so that it can eventually be released publicly.

Do not wait until the project is complete to introduce maintainability practices.

## Repository documentation

Create:

- README.md.
- CONTRIBUTING.md.
- CODE_OF_CONDUCT.md.
- SECURITY.md.
- CHANGELOG.md.
- LICENSE.
- NOTICE.
- docs/architecture.md.
- docs/development.md.
- docs/installation.md.
- docs/privacy.md.

## Dependency licensing

Before selecting a project license:

1. Inventory every direct dependency.
2. Record its license.
3. Check transitive dependencies.
4. Check MediaPipe model licensing and redistribution requirements.
5. Check PySide6 LGPL/GPL obligations.
6. Include required notices.
7. Document model downloads and their provenance.

Do not assume every open-source dependency uses an MIT license.

In particular, PySide6 has LGPLv3/GPLv3 and commercial licensing options. Review the applicable obligations before distributing a packaged application.

Use an SPDX identifier for the project's chosen license.

Do not decide or insert a license blindly.

If the maintainer has not selected one, leave a clearly documented licensing decision rather than inventing ownership or permission.

## Contribution readiness

Contributors should be able to:

1. Clone the repository.
2. Install dependencies.
3. Start the desktop app.
4. Load the browser extension.
5. Run tests.
6. Understand the architecture.
7. Introduce a new adapter without modifying unrelated modules.

Document the expected development workflow.

## Versioning

Use Semantic Versioning.

Suggested release progression:

- 0.1.0: Functional local MVP.
- 0.2.0: Improved calibration and tracking.
- 0.3.0: Reliable session history and reporting.
- 0.4.0: PDF support.
- 1.0.0: Stable supported release.

These are planning milestones, not deadlines.

---

# 21. Development Workflow and Execution Phases

Build incrementally.

Each phase must produce working, testable software.

Do not implement the entire application in one enormous pass.

## Phase 1: Foundation

Tasks:

- Initialize repository.
- Create Python package.
- Configure `pyproject.toml`.
- Configure environment and dependency locking.
- Configure Ruff and mypy.
- Configure pytest.
- Create architecture documentation.
- Implement shared configuration and error handling.
- Create initial domain models.
- Create application bootstrap.

Deliverable:

A clean application that launches and passes its initial test suite.

## Phase 2: Camera and face landmarks

Tasks:

- Implement camera interface.
- Implement OpenCV camera adapter.
- Implement MediaPipe Face Landmarker adapter.
- Extract normalized eye features.
- Implement tracking-state reporting.
- Add camera preview for development.
- Implement clean camera shutdown.

Deliverable:

A working webcam system that continuously detects and reports eye features.

Do not proceed on the assumption that face detection alone constitutes gaze tracking.

## Phase 3: Gaze estimation and calibration

Tasks:

- Implement `GazeEstimator`.
- Implement calibration data collection.
- Implement nine-point calibration.
- Implement regression mapping.
- Implement smoothing.
- Implement validation metrics.
- Implement calibration persistence.
- Build a visual gaze-debugging tool.

Deliverable:

A calibrated system that estimates gaze coordinates inside a browser viewport.

Test against synthetic and real calibration samples.

## Phase 4: Chrome extension and article extraction

Tasks:

- Create Manifest V3 extension.
- Implement article detection.
- Implement paragraph extraction.
- Implement word segmentation.
- Assign stable word identifiers.
- Implement word bounding boxes.
- Implement visible layout snapshots.
- Implement scroll and resize listeners.
- Implement communication with the local API.
- Add extension connection indicators.

Deliverable:

The Python application can receive structured article information and word geometry from Chrome.

## Phase 5: Reading progression engine

Tasks:

- Implement fixation detection.
- Map fixation coordinates to visible words.
- Implement line coverage.
- Implement word coverage.
- Implement paragraph coverage.
- Implement skipped-content candidates.
- Implement regressions and revisits.
- Implement tracking confidence.
- Build simulation tests.

Deliverable:

The application can estimate reading progression using real article geometry and gaze data.

## Phase 6: Desktop application

Tasks:

- Build dashboard.
- Build article detection screen.
- Build calibration interface.
- Build active reading screen.
- Build session controls.
- Build report interface.
- Connect UI to application services.
- Add proper loading and error states.

Deliverable:

A functional desktop reading companion.

## Phase 7: Persistence and reporting

Tasks:

- Implement database models.
- Implement repositories.
- Implement migrations.
- Persist sessions.
- Persist aggregate reading statistics.
- Implement reading history.
- Implement report generation.
- Implement data deletion.

Deliverable:

Reading history survives application restarts and produces accurate session reports.

## Phase 8: Stabilization

Tasks:

- Run complete automated tests.
- Test different lighting conditions.
- Test different article layouts.
- Test browser resizing and scrolling.
- Test loss of camera connection.
- Test API authentication.
- Test application shutdown.
- Profile performance.
- Fix outstanding defects.
- Complete documentation.

Deliverable:

A reproducible and maintainable MVP that can be used locally.

---

# 22. Definition of Done

The MVP should not be declared complete until the following conditions are satisfied.

## Application

- [ ] Desktop application launches.
- [ ] Camera permissions are handled.
- [ ] Camera can start and stop cleanly.
- [ ] Face and eye landmarks are detected.
- [ ] Gaze coordinates can be calibrated.
- [ ] Calibration quality is reported.
- [ ] Tracking works without blocking the UI.

## Browser

- [ ] Chrome extension installs.
- [ ] Article detection works.
- [ ] Word count is correct for supported test pages.
- [ ] Paragraph boundaries are preserved.
- [ ] Word positions are mapped correctly.
- [ ] Scrolling updates geometry.
- [ ] Browser resizing is handled.
- [ ] Extension communicates securely with Python.

## Reading engine

- [ ] Reading time is calculated.
- [ ] Fixations are detected.
- [ ] Gaze can be mapped to article lines.
- [ ] Word coverage is estimated.
- [ ] Paragraph coverage is calculated.
- [ ] Potential skipped sections are identified.
- [ ] Revisits are detected.
- [ ] Unreliable tracking is not counted as reading.

## Reports

- [ ] Reading session duration is calculated.
- [ ] Active reading duration is calculated.
- [ ] Estimated reading speed is displayed.
- [ ] Reading coverage is displayed.
- [ ] Tracking quality is displayed.
- [ ] Session history is saved.

## Engineering

- [ ] Unit tests pass.
- [ ] Integration tests pass.
- [ ] Type checking passes.
- [ ] Linting passes.
- [ ] No raw webcam footage is persisted.
- [ ] No secrets are committed.
- [ ] Architecture documentation exists.
- [ ] Installation instructions work on a clean environment.

Do not mark an item complete merely because its interface exists.

It must be implemented and tested.

---

# 23. Mandatory Instructions to the Coding Agent

Treat this document as the engineering specification for the project.

Your responsibility is to implement the actual application, not just produce an architecture proposal.

Follow these instructions throughout development.

### Repository discipline

1. Inspect the existing repository before making changes.
2. Preserve existing working code where possible.
3. Do not overwrite useful existing functionality without a reason.
4. Keep dependencies minimal.
5. Follow the defined architecture.
6. Create documentation alongside implementation.
7. Keep configuration separate from business logic.

### Implementation discipline

1. Work in the defined phases.
2. Complete a functional vertical slice before adding unnecessary abstractions.
3. Implement real functionality, not placeholder responses.
4. Do not leave important components as TODOs while claiming completion.
5. Add automated tests with each subsystem.
6. Handle errors and resource cleanup.
7. Keep the application runnable throughout development.
8. Validate integrations between Python and TypeScript.
9. Do not introduce artificial complexity.
10. Do not add cloud services or paid APIs.

### Code quality

1. Use strict type checking.
2. Follow consistent naming conventions.
3. Avoid duplicated logic.
4. Keep modules focused.
5. Use dependency injection for replaceable infrastructure.
6. Avoid global state.
7. Use explicit interfaces.
8. Document non-obvious algorithms.
9. Keep business rules independent of frameworks.
10. Do not introduce unnecessary design patterns simply to make the code appear sophisticated.

### UI quality

Build a real application interface.

Do not create a generic AI-generated dashboard filled with meaningless cards and placeholder statistics.

Every component should have a clear purpose.

Keep the reading experience focused on the article, with unobtrusive tracking indicators.

Every displayed number must come from real application state or be explicitly marked as an estimate.

### Execution discipline

At the end of each phase:

- Run relevant tests.
- Run linting and type checks.
- Fix discovered errors.
- Verify the integration manually where appropriate.
- Update documentation.
- Record remaining limitations.
- Move to the next phase only when the phase's deliverables work.

If a technical approach fails, investigate the failure and implement a reasonable alternative.

Do not silently remove a requirement because it is difficult.

If an external dependency is incompatible, find a suitable alternative and document the decision.

Do not stop after scaffolding the folders or generating boilerplate.

**The final deliverable must be a working application with real webcam processing, calibrated gaze estimation, browser article extraction, reading progression analysis and session reports.**

---

# 24. Final Product Vision

The long-term goal is to create a personal reading intelligence tool.

It should eventually help users understand:

- How long they spend reading.
- How quickly they read.
- How much content they appear to cover.
- Which sections they tend to revisit.
- Where they frequently lose focus.
- How their reading speed changes over time.
- Whether their reading sessions are becoming more consistent.

However, keep the first release focused.

The first milestone is simple:

**Open an article, analyze it, calibrate your eyes, read naturally, and receive a meaningful report about your reading session.**

Build that exceptionally well before expanding into PDFs, other browsers or entire-screen tracking.