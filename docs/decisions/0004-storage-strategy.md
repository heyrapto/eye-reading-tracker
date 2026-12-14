# ADR 0004: SQLite + SQLAlchemy Storage Strategy

## Status
Accepted

## Context
The MVP needs reliable local session history, calibration persistence, and user preferences across restarts without requiring external database servers.

## Decision
Use SQLite with WAL mode and foreign keys accessed exclusively through SQLAlchemy ORM models and repository interfaces (`DocumentRepository`, `SessionRepository`, `CalibrationRepository`, `SettingsRepository`), paired with an ordered versioned schema migration runner executed on startup.
