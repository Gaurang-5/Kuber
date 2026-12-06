"""Ingest one local dataset: store the original bytes, then publish a normalized version."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

from kuber.ingestion.adapters.base import ParseFailure, SourceAdapter
from kuber.ingestion.catalog import default_bindings
from kuber.ingestion.content_store import ContentStore, CorruptionError, UnsafePath, resolve_inside
from kuber.ingestion.contracts import ContractError, DatasetDefinition, IngestionResult
from kuber.ingestion.normalize import canonical_csv, coverage
from kuber.ingestion.registry import Registry


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class IngestionManager:
    def __init__(
        self,
        project_root: Path,
        platform_root: Path,
        bindings: list[tuple[DatasetDefinition, SourceAdapter]] | None = None,
        clock=utc_now,
    ) -> None:
        self.project_root = Path(project_root)
        self.platform_root = Path(platform_root)
        self.clock = clock
        paired = default_bindings() if bindings is None else bindings
        self.adapters = {definition.dataset_id: adapter for definition, adapter in paired}
        self.definitions = {definition.dataset_id: definition for definition, _adapter in paired}
        self.store = ContentStore(self.platform_root)
        self.registry = Registry(self.platform_root / "registry.sqlite")
        for definition in self.definitions.values():
            self.registry.register_definition(definition)
        self.store.cleanup_incomplete()

    def ingest_all(self) -> list[IngestionResult]:
        return [self.ingest(dataset_id) for dataset_id in self.definitions]

    def ingest(self, dataset_id: str) -> IngestionResult:
        definition = self.definitions.get(dataset_id)
        if definition is None:
            raise KeyError(dataset_id)
        started = self.clock()
        timer = time.perf_counter()
        try:
            path = self._discover(definition)
        except UnsafePath as exc:
            return self._finish_failure(definition, started, timer, "failed", False, None, str(exc))
        if path is None:
            return self._finish_failure(
                definition, started, timer, "unavailable", False, None,
                f"no local file at {definition.source.local_relative_path}",
            )
        try:
            raw_hash = self.store.put_file(path)
        except (OSError, CorruptionError) as exc:
            return self._finish_failure(definition, started, timer, "failed", False, None, str(exc))
        try:
            rows = self.adapters[dataset_id].parse(path)
            payload = canonical_csv(rows, definition.schema.columns)
            start, end = coverage(rows, definition.schema.observation_field)
        except (ParseFailure, ContractError, OSError, UnicodeError, ValueError) as exc:
            return self._finish_failure(definition, started, timer, "failed", False, raw_hash, str(exc), raw_retained=True)
        try:
            normalized_hash = self.store.put_bytes(payload)
        except (OSError, CorruptionError) as exc:
            return self._finish_failure(definition, started, timer, "failed", True, raw_hash, str(exc), raw_retained=True)
        finished = self.clock()
        version, created = self.registry.publish(
            dataset_id=definition.dataset_id,
            raw_hash=raw_hash,
            normalized_hash=normalized_hash,
            transformation_id=definition.transformation_id,
            parser_version=definition.parser_version,
            schema_version=definition.schema.schema_version,
            frequency=definition.frequency,
            row_count=len(rows),
            coverage_start=start,
            coverage_end=end,
            ingested_at=finished.isoformat(),
            started_at=started.isoformat(),
            parsed=True,
        )
        return IngestionResult(
            dataset_id=definition.dataset_id,
            status="success",
            parsed=True,
            created_new_version=created,
            raw_retained=True,
            raw_hash=raw_hash,
            normalized_hash=normalized_hash,
            version_id=version.version_id,
            version_number=version.version_number,
            row_count=version.row_count,
            coverage_start=version.coverage_start,
            coverage_end=version.coverage_end,
            frequency=version.frequency,
            publication_time=version.publication_time,
            retrieval_time=version.retrieval_time,
            ingested_at=version.ingested_at,
            elapsed_seconds=time.perf_counter() - timer,
            notes=("Publication time and retrieval time are unknown.",),
        )

    def _discover(self, definition: DatasetDefinition) -> Path | None:
        path = resolve_inside(self.project_root, definition.source.local_relative_path)
        if not path.is_file():
            return None
        return path

    def _finish_failure(
        self,
        definition: DatasetDefinition,
        started: datetime,
        timer: float,
        status: str,
        parsed: bool,
        raw_hash: str | None,
        error: str,
        raw_retained: bool = False,
    ) -> IngestionResult:
        finished = self.clock()
        self.registry.record_unsuccessful(
            dataset_id=definition.dataset_id,
            status=status,
            started_at=started.isoformat(),
            finished_at=finished.isoformat(),
            parsed=parsed,
            raw_hash=raw_hash,
            error=error,
        )
        return IngestionResult(
            dataset_id=definition.dataset_id,
            status=status,
            parsed=parsed,
            created_new_version=False,
            raw_retained=raw_retained,
            raw_hash=raw_hash,
            frequency=definition.frequency,
            publication_time=None,
            retrieval_time=None,
            ingested_at=finished.isoformat(),
            error=error,
            elapsed_seconds=time.perf_counter() - timer,
        )
