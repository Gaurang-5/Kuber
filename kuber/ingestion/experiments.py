"""Run the Phase 1 measurements against local files. This is not a scheduler."""

from __future__ import annotations

import json
import time
from pathlib import Path

from kuber.ingestion.adapters.fred import FredAdapter
from kuber.ingestion.content_store import ContentStore, CorruptionError
from kuber.ingestion.contracts import ColumnSpec, DatasetDefinition, SchemaSpec, SourceIdentity
from kuber.ingestion.legacy_bridge import PARSER_VERSION
from kuber.ingestion.manager import IngestionManager
from kuber.ingestion.content_store import sha256_file
from kuber.ingestion.versions import legacy_integrity


GUARDED = (
    "data/processed/baseline_model.json",
    "data/processed/release_model.json",
    "data/processed/scenario_response_daily.csv",
    "data/processed/fred_DCOILWTICO.csv",
    "data/raw/fred_DCOILWTICO.csv",
    "data/raw/shiller_ie_data.xls",
)


def _hashes(root: Path) -> dict[str, str | None]:
    found = {}
    for relative in GUARDED:
        path = root / relative
        found[relative] = sha256_file(path) if path.is_file() else None
    return found


def _summary(results) -> dict[str, object]:
    return {
        "success": sum(item.status == "success" for item in results),
        "unavailable": sum(item.status == "unavailable" for item in results),
        "failed": sum(item.status == "failed" for item in results),
        "new_versions": sum(item.created_new_version for item in results),
        "parsed": sum(item.parsed for item in results),
        "rows": sum(item.row_count or 0 for item in results),
    }


def run(project_root: Path, artifact_dir: Path) -> dict[str, object]:
    root = Path(project_root)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    platform = root / "data" / "platform"
    before = _hashes(root)
    manager = IngestionManager(root, platform)
    started = time.perf_counter()
    first = manager.ingest_all()
    first_seconds = time.perf_counter() - started
    objects_after_first = len(manager.store.list_digests())
    versions_after_first = manager.registry.version_count()
    repeated_at = time.perf_counter()
    second = manager.ingest_all()
    second_seconds = time.perf_counter() - repeated_at
    objects_after_second = len(manager.store.list_digests())
    versions_after_second = manager.registry.version_count()
    inventory = []
    for item in first:
        inventory.append({
            "dataset_id": item.dataset_id,
            "status": item.status,
            "frequency": item.frequency,
            "row_count": item.row_count,
            "coverage_start": item.coverage_start,
            "coverage_end": item.coverage_end,
            "raw_hash": item.raw_hash,
            "normalized_hash": item.normalized_hash,
            "version_id": item.version_id,
            "created_new_version": item.created_new_version,
            "parsed": item.parsed,
            "publication_time": item.publication_time,
            "retrieval_time": item.retrieval_time,
            "elapsed_seconds": item.elapsed_seconds,
            "error": item.error,
        })
    scenario_c = _changed_fixture()
    scenario_d = _invalid_and_corrupt()
    integrity = legacy_integrity(root)
    after = _hashes(root)
    if before != after:
        raise RuntimeError("legacy files changed during ingestion")
    ingestion_summary = {
        "experiment": "A",
        "discovered": len(first),
        "ingested": _summary(first)["success"],
        "unavailable": _summary(first)["unavailable"],
        "failed": _summary(first)["failed"],
        "raw_objects_among_successes": sum(item.raw_hash is not None for item in first),
        "normalized_objects_among_successes": sum(item.normalized_hash is not None for item in first),
        "bytes_stored": sum(manager.store.object_path(digest).stat().st_size for digest in manager.store.list_digests()),
        "object_count": objects_after_first,
        "version_count": versions_after_first,
        "elapsed_seconds": first_seconds,
        "parsing_ran": all(item.parsed for item in first if item.status == "success"),
        "datasets": inventory,
    }
    benchmark = {
        "A_initial_seconds": first_seconds,
        "A_object_count": objects_after_first,
        "A_version_count": versions_after_first,
        "B_repeat_seconds": second_seconds,
        "B_new_objects": objects_after_second - objects_after_first,
        "B_new_versions": versions_after_second - versions_after_first,
        "B_parsed_again": all(item.parsed for item in second if item.status == "success"),
        "B_duplicate_storage_avoided": objects_after_second == objects_after_first,
        "C": scenario_c,
        "D": scenario_d,
        "legacy_files_unchanged": True,
    }
    _write(artifact_dir / "ingestion_summary.json", ingestion_summary)
    _write(artifact_dir / "dataset_inventory.json", {"datasets": inventory})
    _write(artifact_dir / "integrity_report.json", integrity)
    _write(artifact_dir / "benchmark_results.json", benchmark)
    return benchmark


def _changed_fixture() -> dict[str, object]:
    import tempfile
    parent = Path(tempfile.mkdtemp())
    project, platform = parent / "project", parent / "platform"
    relative = "data/raw/fred_DCOILWTICO.csv"
    path = project / relative
    path.parent.mkdir(parents=True)
    original = "observation_date,DCOILWTICO\n2020-04-20,-36.98\n"
    path.write_text(original, encoding="utf-8")
    definition = DatasetDefinition(
        dataset_id="fixture.wti",
        description="temporary copy, not the repository file",
        source=SourceIdentity("fixture", "test", relative, None),
        schema=SchemaSpec("schema-1", "daily", "date", (
            ColumnSpec("date", "ISO calendar date", "observation"),
            ColumnSpec("value", "USD per barrel", "price"),
        )),
        adapter="fred",
        parser_version=PARSER_VERSION,
    )
    manager = IngestionManager(project, platform, [(definition, FredAdapter("DCOILWTICO"))])
    first = manager.ingest("fixture.wti")
    first_bytes = manager.store.get(first.raw_hash)
    path.write_text(original + "2020-04-21,10\n", encoding="utf-8")
    second = manager.ingest("fixture.wti")
    return {
        "first_version": first.version_number,
        "second_version": second.version_number,
        "first_hash_unchanged": manager.store.get(first.raw_hash) == first_bytes,
        "hashes_differ": first.raw_hash != second.raw_hash,
        "uses_repository_file": False,
    }


def _invalid_and_corrupt() -> dict[str, object]:
    import tempfile
    parent = Path(tempfile.mkdtemp())
    project, platform = parent / "project", parent / "platform"
    path = project / "data" / "raw" / "fred_DCOILWTICO.csv"
    path.parent.mkdir(parents=True)
    path.write_text("observation_date,OTHER\n2020-04-20,1\n", encoding="utf-8")
    definition = DatasetDefinition(
        dataset_id="fixture.bad",
        description="invalid schema fixture",
        source=SourceIdentity("fixture", "test", "data/raw/fred_DCOILWTICO.csv", None),
        schema=SchemaSpec("schema-1", "daily", "date", (
            ColumnSpec("date", "ISO calendar date", "observation"),
            ColumnSpec("value", "USD per barrel", "price"),
        )),
        adapter="fred",
        parser_version=PARSER_VERSION,
    )
    manager = IngestionManager(project, platform, [(definition, FredAdapter("DCOILWTICO"))])
    failed = manager.ingest("fixture.bad")
    store = ContentStore(platform)
    digest = store.put_bytes(b"known")
    store.object_path(digest).write_bytes(b"changed")
    detected = False
    message = ""
    try:
        store.get(digest)
    except CorruptionError as exc:
        detected = True
        message = str(exc)
    return {
        "invalid_status": failed.status,
        "invalid_published_version": failed.version_id,
        "raw_retained": failed.raw_retained,
        "corruption_detected": detected,
        "corruption_message": message,
    }


def _write(path: Path, payload: dict[str, object]) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    repo = Path(__file__).resolve().parents[2]
    result = run(repo, repo / "artifacts" / "phase1")
    print(json.dumps({key: result[key] for key in result if key != "C" and key != "D"}, indent=2))
