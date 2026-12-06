"""Execution history and cache metadata. Not a lineage warehouse."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id TEXT PRIMARY KEY,
    pipeline_id TEXT NOT NULL,
    pinned_json TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    force INTEGER NOT NULL,
    dry_run INTEGER NOT NULL,
    duration_seconds REAL
);
CREATE TABLE IF NOT EXISTS task_runs (
    task_run_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    fingerprint TEXT,
    dependency_json TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    duration_seconds REAL,
    status TEXT NOT NULL,
    cache_decision TEXT,
    cache_reason TEXT,
    output_json TEXT,
    error TEXT,
    retry_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS task_cache (
    fingerprint TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    transformation_id TEXT NOT NULL,
    output_json TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
"""


class History:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    def start_run(self, pipeline_id: str, pins: dict, started_at: str, force: bool, dry_run: bool) -> str:
        run_id = str(uuid.uuid4())
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO pipeline_runs (
                    run_id, pipeline_id, pinned_json, started_at, finished_at, status, force, dry_run, duration_seconds
                ) VALUES (?, ?, ?, ?, NULL, 'running', ?, ?, NULL)
                """,
                (run_id, pipeline_id, json.dumps(pins, sort_keys=True), started_at, int(force), int(dry_run)),
            )
        return run_id

    def finish_run(self, run_id: str, status: str, finished_at: str, duration_seconds: float) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE pipeline_runs SET status = ?, finished_at = ?, duration_seconds = ? WHERE run_id = ?",
                (status, finished_at, duration_seconds, run_id),
            )

    def record_task(self, run_id: str, row: dict) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO task_runs (
                    task_run_id, run_id, task_id, fingerprint, dependency_json, started_at, finished_at,
                    duration_seconds, status, cache_decision, cache_reason, output_json, error, retry_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()), run_id, row["task_id"], row.get("fingerprint"),
                    json.dumps(row.get("dependencies", []), sort_keys=True),
                    row.get("started_at"), row.get("finished_at"), row.get("duration_seconds"),
                    row["status"], row.get("cache_decision"), row.get("cache_reason"),
                    json.dumps(row.get("outputs") or {}, sort_keys=True),
                    row.get("error"), row.get("retry_count", 0),
                ),
            )

    def write_cache(self, fingerprint: str, task_id: str, transformation_id: str, outputs: dict[str, str], recorded_at: str) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO task_cache (fingerprint, task_id, transformation_id, output_json, recorded_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(fingerprint) DO UPDATE SET
                    output_json = excluded.output_json,
                    recorded_at = excluded.recorded_at
                """,
                (fingerprint, task_id, transformation_id, json.dumps(outputs, sort_keys=True), recorded_at),
            )

    def read_cache(self, fingerprint: str) -> dict | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM task_cache WHERE fingerprint = ?", (fingerprint,)).fetchone()
        if row is None:
            return None
        return {
            "fingerprint": row["fingerprint"],
            "task_id": row["task_id"],
            "transformation_id": row["transformation_id"],
            "outputs": json.loads(row["output_json"]),
            "recorded_at": row["recorded_at"],
        }

    def list_runs(self, pipeline_id: str | None = None) -> list[dict]:
        query = "SELECT * FROM pipeline_runs"
        arguments: tuple = ()
        if pipeline_id:
            query += " WHERE pipeline_id = ?"
            arguments = (pipeline_id,)
        query += " ORDER BY started_at"
        with self._connect() as connection:
            rows = connection.execute(query, arguments).fetchall()
        return [dict(row) for row in rows]

    def inspect(self, run_id: str) -> dict | None:
        with self._connect() as connection:
            run = connection.execute("SELECT * FROM pipeline_runs WHERE run_id = ?", (run_id,)).fetchone()
            if run is None:
                return None
            tasks = connection.execute(
                "SELECT * FROM task_runs WHERE run_id = ? ORDER BY started_at", (run_id,)
            ).fetchall()
        payload = dict(run)
        payload["pinned"] = json.loads(payload.pop("pinned_json"))
        payload["tasks"] = []
        for row in tasks:
            item = dict(row)
            item["dependencies"] = json.loads(item.pop("dependency_json"))
            item["outputs"] = json.loads(item.pop("output_json") or "{}")
            payload["tasks"].append(item)
        return payload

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
