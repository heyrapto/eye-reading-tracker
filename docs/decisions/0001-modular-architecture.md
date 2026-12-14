# ADR 0001: Modular Hexagonal Architecture

## Status
Accepted

## Context
Reading Tracker combines webcam capture, MediaPipe landmark inference, polynomial gaze regression, browser DOM integration, SQLite persistence, and a PySide6 desktop GUI. Coupling business logic to any of these frameworks would prevent deterministic testing and block future adapters (PDFs, hardware eye trackers, other browsers).

## Decision
Separate the Python codebase into `domain/`, `application/`, `vision/`, `reading/`, `infrastructure/`, `presentation/`, and `shared/`. Keep `domain/` free of external framework imports and enforce boundaries via `Protocol` interfaces and unit tests.
