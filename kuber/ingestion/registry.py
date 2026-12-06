"""SQLite registry of dataset definitions, versions, and ingestion runs.

This is not an analytical warehouse. It records identity, hashes, and provenance.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path

from kuber.ingestion.contracts import DatasetDefinition, VersionRecord


SCHEMA = """
CREATE TABLE IF NOT EXISTS definitions (
    dataset_id TEXT PRIMARY KEY,
    schema_version TEXT NOT NULL,
    frequency TEXT NOT NULL,
    description TEXT NOT NULL,
    source_json TEXT NOT NULL,
    columns_json TEXT NOT NULL,
    local_relative_path TEXT NOT NULL,
    adapter TEXT NOT NULL,
    parser_version TEXT NOT NULL,
    transformation_id TEXT NOT NULL,
    publication_time TEXT,
    retrieval_time TEXT
);
CREATE TABLE IF NOT EXISTS versions (
    version_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    version_number INTEGER NOT NULL,
    raw_hash TEXT NOT NULL,
    normalized_hash TEXT NOT NULL,
    transformation_id TEXT NOT NULL,
    parser_version TEXT NOT NULL,
    schema_version TEXT NOT NULL,
    frequency TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    coverage_start TEXT NOT NULL,
    coverage_end TEXT NOT NULL,
    publication_time TEXT,
    retrieval_time TEXT,
    ingested_at TEXT NOT NULL,
    UNIQUE (dataset_id, raw_hash, normalized_hash, transformation_id),
    UNIQUE (dataset_id, version_number)
);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    status TEXT NOT NULL,
    parsed INTEGER NOT NULL,
    raw_hash TEXT,
    normalized_hash TEXT,
    version_id TEXT,
    created_new_version INTEGER NOT NULL,
    error TEXT
);
"""


class Registry:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    def register_definition(self, definition: DatasetDefinition) -> None:
        source = {
            "source_name": definition.source.source_name,
            "distributor": definition.source.distributor,
            "local_relative_path": definition.source.local_relative_path,
            "documentation_url": definition.source.documentation_url,
        }
        columns = [
            {"name": column.name, "unit": column.unit, "description": column.description}
            for column in definition.schema.columns
        ]
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO definitions (
                    dataset_id, schema_version, frequency, description, source_json, columns_json,
                    local_relative_path, adapter, parser_version, transformation_id,
                    publication_time, retrieval_time
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
                ON CONFLICT(dataset_id) DO UPDATE SET
                    schema_version = excluded.schema_version,
                    frequency = excluded.frequency,
                    description = excluded.description,
                    source_json = excluded.source_json,
                    columns_json = excluded.columns_json,
                    local_relative_path = excluded.local_relative_path,
                    adapter = excluded.adapter,
                    parser_version = excluded.parser_version,
                    transformation_id = excluded.transformation_id
                """,
                (
                    definition.dataset_id,
                    definition.schema.schema_version,
                    definition.frequency,
                    definition.description,
                    json.dumps(source),
                    json.dumps(columns),
                    definition.source.local_relative_path,
                    definition.adapter,
                    definition.parser_version,
                    definition.transformation_id,
                ),
            )

    def list_datasets(self) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT dataset_id, frequency, schema_version, description, local_relative_path FROM definitions ORDER BY dataset_id"
            ).fetchall()
        return [dict(row) for row in rows]

    def describe(self, dataset_id: str) -> dict[str, object] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM definitions WHERE dataset_id = ?", (dataset_id,)).fetchone()
            if row is None:
                return None
            payload = dict(row)
            payload["source"] = json.loads(payload.pop("source_json"))
            payload["columns"] = json.loads(payload.pop("columns_json"))
            latest = self.latest_version(dataset_id)
            payload["latest_version"] = None if latest is None else _version_dict(latest)
            payload["version_count"] = connection.execute(
                "SELECT COUNT(*) FROM versions WHERE dataset_id = ?", (dataset_id,)
            ).fetchone()[0]
        return payload

    def versions(self, dataset_id: str) -> list[VersionRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM versions WHERE dataset_id = ? ORDER BY version_number", (dataset_id,)
            ).fetchall()
        return [_row_to_version(row) for row in rows]

    def latest_version(self, dataset_id: str) -> VersionRecord | None:
        found = self.versions(dataset_id)
        return found[-1] if found else None

    def get_version(self, dataset_id: str, version_number: int) -> VersionRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM versions WHERE dataset_id = ? AND version_number = ?",
                (dataset_id, version_number),
            ).fetchone()
        return None if row is None else _row_to_version(row)

    def publish(
        self,
        *,
        dataset_id: str,
        raw_hash: str,
        normalized_hash: str,
        transformation_id: str,
        parser_version: str,
        schema_version: str,
        frequency: str,
        row_count: int,
        coverage_start: str,
        coverage_end: str,
        ingested_at: str,
        started_at: str,
        parsed: bool,
    ) -> tuple[VersionRecord, bool]:
        """Insert a version only when content and transformation are new. Always record a run."""
        with self._connect() as connection:
            existing = connection.execute(
                """
                SELECT * FROM versions
                WHERE dataset_id = ? AND raw_hash = ? AND normalized_hash = ? AND transformation_id = ?
                """,
                (dataset_id, raw_hash, normalized_hash, transformation_id),
            ).fetchone()
            created = existing is None
            if created:
                number = connection.execute(
                    "SELECT COALESCE(MAX(version_number), 0) + 1 FROM versions WHERE dataset_id = ?",
                    (dataset_id,),
                ).fetchone()[0]
                version_id = f"{dataset_id}:v{number}"
                connection.execute(
                    """
                    INSERT INTO versions (
                        version_id, dataset_id, version_number, raw_hash, normalized_hash,
                        transformation_id, parser_version, schema_version, frequency, row_count,
                        coverage_start, coverage_end, publication_time, retrieval_time, ingested_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?)
                    """,
                    (
                        version_id, dataset_id, number, raw_hash, normalized_hash, transformation_id,
                        parser_version, schema_version, frequency, row_count, coverage_start,
                        coverage_end, ingested_at,
                    ),
                )
                stored = connection.execute("SELECT * FROM versions WHERE version_id = ?", (version_id,)).fetchone()
            else:
                stored = existing
                version_id = existing["version_id"]
            connection.execute(
                """
                INSERT INTO runs (
                    run_id, dataset_id, started_at, finished_at, status, parsed, raw_hash,
                    normalized_hash, version_id, created_new_version, error
                ) VALUES (?, ?, ?, ?, 'success', ?, ?, ?, ?, ?, NULL)
                """,
                (
                    str(uuid.uuid4()), dataset_id, started_at, ingested_at, int(parsed),
                    raw_hash, normalized_hash, version_id, int(created),
                ),
            )
        assert stored is not None
        return _row_to_version(stored), created

    def record_unsuccessful(
        self,
        *,
        dataset_id: str,
        status: str,
        started_at: str,
        finished_at: str,
        parsed: bool,
        raw_hash: str | None,
        error: str | None,
    ) -> None:
        if status not in {"unavailable", "failed"}:
            raise ValueError(status)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO runs (
                    run_id, dataset_id, started_at, finished_at, status, parsed, raw_hash,
                    normalized_hash, version_id, created_new_version, error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL, 0, ?)
                """,
                (str(uuid.uuid4()), dataset_id, started_at, finished_at, status, int(parsed), raw_hash, error),
            )

    def version_count(self, dataset_id: str | None = None) -> int:
        query = "SELECT COUNT(*) FROM versions"
        arguments: tuple[object, ...] = ()
        if dataset_id is not None:
            query += " WHERE dataset_id = ?"
            arguments = (dataset_id,)
        with self._connect() as connection:
            return int(connection.execute(query, arguments).fetchone()[0])

    def run_count(self, dataset_id: str | None = None) -> int:
        query = "SELECT COUNT(*) FROM runs"
        arguments: tuple[object, ...] = ()
        if dataset_id is not None:
            query += " WHERE dataset_id = ?"
            arguments = (dataset_id,)
        with self._connect() as connection:
            return int(connection.execute(query, arguments).fetchone()[0])

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()


def _row_to_version(row: sqlite3.Row) -> VersionRecord:
    return VersionRecord(
        version_id=row["version_id"],
        dataset_id=row["dataset_id"],
        version_number=row["version_number"],
        raw_hash=row["raw_hash"],
        normalized_hash=row["normalized_hash"],
        transformation_id=row["transformation_id"],
        parser_version=row["parser_version"],
        schema_version=row["schema_version"],
        frequency=row["frequency"],
        row_count=row["row_count"],
        coverage_start=row["coverage_start"],
        coverage_end=row["coverage_end"],
        publication_time=row["publication_time"],
        retrieval_time=row["retrieval_time"],
        ingested_at=row["ingested_at"],
    )


def _version_dict(record: VersionRecord) -> dict[str, object]:
    return {
        "version_id": record.version_id,
        "version_number": record.version_number,
        "raw_hash": record.raw_hash,
        "normalized_hash": record.normalized_hash,
        "transformation_id": record.transformation_id,
        "row_count": record.row_count,
        "coverage_start": record.coverage_start,
        "coverage_end": record.coverage_end,
        "frequency": record.frequency,
        "publication_time": record.publication_time,
        "retrieval_time": record.retrieval_time,
        "ingested_at": record.ingested_at,
    }
