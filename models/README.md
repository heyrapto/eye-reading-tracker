# Vision Models

Reading Tracker uses the official **MediaPipe Face Landmarker** (`face_landmarker.task`) model from Google MediaPipe Tasks for local facial and iris landmark inference.

## Provenance & Licensing

- **Model:** `face_landmarker.task` (float16 bundle)
- **Source:** Google MediaPipe Solutions (`https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task`)
- **License:** Apache License 2.0 (see Google MediaPipe model card and Apache-2.0 terms)
- **Local storage:** Downloaded on demand by `scripts/download_models.py` into `models/face_landmarker.task` (git-ignored to keep binary blobs out of source control).

## Setup

```bash
uv run python scripts/download_models.py
```
