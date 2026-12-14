"""Database engine creation and versioned schema migration runner."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import Engine, create_engine, event, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker

from reading_tracker.infrastructure.database.models import Base, SchemaMigrationRow
from reading_tracker.shared.types import utc_now

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class MigrationStep:
    """Single idempotent database schema migration step."""

    version: int
    name: str
    apply: Callable[[Engine], None]


def _migration_001_initial_schema(engine: Engine) -> None:
    Base.metadata.create_all(engine)


def _migration_002_ensure_indexes_and_columns(engine: Engine) -> None:
    inspector = inspect(engine)
    if inspector.has_table("documents"):
        cols = {c["name"] for c in inspector.get_columns("documents")}
        if "optional_structure_json" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE documents ADD COLUMN optional_structure_json TEXT"))


MIGRATIONS: tuple[MigrationStep, ...] = (
    MigrationStep(version=1, name="initial_schema", apply=_migration_001_initial_schema),
    MigrationStep(
        version=2,
        name="ensure_optional_structure_column",
        apply=_migration_002_ensure_indexes_and_columns,
    ),
)


def create_sqlite_engine(db_path: Path | str) -> Engine:
    """Create a SQLite SQLAlchemy engine with foreign keys and WAL mode enabled."""
    if str(db_path) != ":memory:":
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{path}"
    else:
        url = "sqlite:///:memory:"

    engine = create_engine(url, future=True, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_conn: object, _connection_record: object) -> None:
        cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON;")
        if str(db_path) != ":memory:":
            cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.close()

    return engine


def run_migrations(engine: Engine) -> list[int]:
    """Apply all pending schema migrations and return newly applied version numbers."""
    SchemaMigrationRow.__table__.create(engine, checkfirst=True)  # type: ignore[attr-defined]
    session_factory = sessionmaker(bind=engine, future=True)

    applied_now: list[int] = []
    with session_factory() as db:
        existing_versions = set(db.scalars(select(SchemaMigrationRow.version)).all())

    for step in MIGRATIONS:
        if step.version in existing_versions:
            continue
        logger.info("Applying database migration %03d (%s)", step.version, step.name)
        step.apply(engine)
        with Session(engine) as db:
            db.add(
                SchemaMigrationRow(
                    version=step.version,
                    name=step.name,
                    applied_at=utc_now(),
                )
            )
            db.commit()
        applied_now.append(step.version)

    return applied_now
