"""Command line for local ingestion and integrity checks. No server and no dashboard."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from kuber.ingestion.content_store import CorruptionError
from kuber.ingestion.manager import IngestionManager
from kuber.ingestion.registry import Registry
from kuber.ingestion.versions import legacy_integrity


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _print(payload: dict[str, object], as_json: bool) -> None:
    if as_json:
        json.dump(payload, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return
    summary = payload.get("summary")
    if isinstance(summary, str):
        print(summary)
    for line in payload.get("lines", []):
        print(line)
    if "report" in payload and not summary:
        print(json.dumps(payload["report"], indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kuber")
    parser.add_argument("--json", action="store_true", help="Print a JSON document")
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--platform", type=Path, default=None)
    commands = parser.add_subparsers(dest="command", required=True)

    ingest = commands.add_parser("ingest")
    ingest.add_argument("--local", action="store_true", required=True)
    ingest.add_argument("--all", action="store_true")
    ingest.add_argument("--dataset", default=None)

    datasets = commands.add_parser("datasets")
    dataset_commands = datasets.add_subparsers(dest="datasets_command", required=True)
    dataset_commands.add_parser("list")
    describe = dataset_commands.add_parser("describe")
    describe.add_argument("dataset_id")
    versions = dataset_commands.add_parser("versions")
    versions.add_argument("dataset_id")

    commands.add_parser("verify")
    commands.add_parser("legacy-integrity")
    commands.add_parser("pipelines")
    pipeline = commands.add_parser("pipeline")
    pipeline_commands = pipeline.add_subparsers(dest="pipeline_command", required=True)
    for name in ("describe", "validate", "plan", "run"):
        sub = pipeline_commands.add_parser(name)
        sub.add_argument("pipeline_id")
        if name == "run":
            sub.add_argument("--force", action="store_true")
    pipeline_commands.add_parser("runs")
    inspect = pipeline_commands.add_parser("inspect")
    inspect.add_argument("run_id")
    args = parser.parse_args(argv)
    root = args.root or project_root()
    platform = args.platform or (root / "data" / "platform")

    if args.command in {"pipelines", "pipeline"}:
        return _pipelines(args, root, platform)

    if args.command == "legacy-integrity":
        report = legacy_integrity(root)
        lines = [
            f"response table match: {report['output_matches_record']}",
        ]
        for item in report["dependencies"]:
            lines.append(f"{item['name']}: {item['status']}")
        _print({"summary": "Legacy integrity (read only).", "lines": lines, "report": report}, args.json)
        return 0

    if args.command == "verify":
        from kuber.ingestion.content_store import ContentStore
        store = ContentStore(platform)
        registry = Registry(platform / "registry.sqlite")
        corrupt = []
        missing = []
        for digest in store.list_digests():
            try:
                store.verify_stored(digest)
            except CorruptionError as exc:
                corrupt.append(str(exc))
            except OSError as exc:
                missing.append(str(exc))
        report = {"corrupt": corrupt, "unreadable": missing, "objects": len(store.list_digests()), "versions": registry.version_count()}
        _print({"summary": f"objects={report['objects']} corrupt={len(corrupt)}", "lines": corrupt, "report": report}, args.json)
        return 1 if corrupt or missing else 0

    if args.command == "datasets":
        registry = Registry(platform / "registry.sqlite")
        if args.datasets_command == "list":
            rows = registry.list_datasets()
            lines = [f"{row['dataset_id']}  {row['frequency']}  {row['schema_version']}" for row in rows]
            _print({"summary": f"{len(rows)} datasets", "lines": lines, "report": {"datasets": rows}}, args.json)
            return 0
        if args.datasets_command == "describe":
            described = registry.describe(args.dataset_id)
            if described is None:
                print(f"unknown dataset {args.dataset_id}", file=sys.stderr)
                return 2
            latest = described.get("latest_version")
            line = "no version" if not latest else f"v{latest['version_number']} rows={latest['row_count']} {latest['coverage_start']}..{latest['coverage_end']}"
            _print({"summary": f"{args.dataset_id}: {line}", "lines": [], "report": described}, args.json)
            return 0
        found = registry.versions(args.dataset_id)
        lines = [
            f"v{item.version_number} raw={item.raw_hash[:12]} norm={item.normalized_hash[:12]} rows={item.row_count}"
            for item in found
        ]
        _print({
            "summary": f"{len(found)} versions",
            "lines": lines,
            "report": {"versions": [item.__dict__ for item in found]},
        }, args.json)
        return 0

    if not args.all and not args.dataset:
        parser.error("ingest requires --all or --dataset")
    manager = IngestionManager(root, platform)
    targets = list(manager.definitions) if args.all else [args.dataset]
    results = [manager.ingest(dataset_id) for dataset_id in targets]
    counts = {status: sum(item.status == status for item in results) for status in ("success", "unavailable", "failed")}
    lines = [
        f"{item.dataset_id}: {item.status}"
        + (f" v{item.version_number} rows={item.row_count} {item.coverage_start}..{item.coverage_end}" if item.status == "success" else "")
        + (f" error={item.error}" if item.error else "")
        for item in results
    ]
    report = {"counts": counts, "results": [item.to_dict() for item in results]}
    _print({"summary": " ".join(f"{key}={value}" for key, value in counts.items()), "lines": lines, "report": report}, args.json)
    return 1 if counts["failed"] else 0


def _pipelines(args, root: Path, platform: Path) -> int:
    from kuber.orchestration.contracts import ExecutionError, GraphError
    from kuber.orchestration.export import dot, mermaid
    from kuber.orchestration.scheduler import Engine
    from pipelines.financial_demo import PIPELINES

    if args.command == "pipelines" or args.pipeline_command == "runs":
        if args.command == "pipelines":
            lines = sorted(PIPELINES)
            _print({"summary": f"{len(lines)} pipelines", "lines": lines, "report": {"pipelines": lines}}, args.json)
            return 0
        engine = Engine(root, platform)
        runs = engine.history.list_runs()
        lines = [f"{row['run_id']} {row['pipeline_id']} {row['status']}" for row in runs]
        _print({"summary": f"{len(runs)} runs", "lines": lines, "report": {"runs": runs}}, args.json)
        return 0
    if args.pipeline_command == "inspect":
        engine = Engine(root, platform)
        found = engine.history.inspect(args.run_id)
        if found is None:
            print(f"unknown run {args.run_id}", file=sys.stderr)
            return 2
        _print({"summary": f"{found['pipeline_id']} {found['status']}", "lines": [], "report": found}, args.json)
        return 0
    builder = PIPELINES.get(args.pipeline_id)
    if builder is None:
        print(f"unknown pipeline {args.pipeline_id}", file=sys.stderr)
        return 2
    pipeline = builder()
    engine = Engine(root, platform)
    if args.pipeline_command == "describe":
        report = {"pipeline_id": pipeline.pipeline_id, "mermaid": mermaid(pipeline), "dot": dot(pipeline)}
        _print({"summary": pipeline.description, "lines": [report["mermaid"]], "report": report}, args.json)
        return 0
    if args.pipeline_command == "validate":
        try:
            graph = engine.validate(pipeline)
        except GraphError as exc:
            _print({"summary": str(exc), "lines": [str(exc)], "report": {"valid": False, "error": str(exc)}}, args.json)
            return 1
        _print({"summary": f"valid {len(graph.nodes)} tasks", "lines": graph.topological_order(), "report": {"valid": True, "order": graph.topological_order()}}, args.json)
        return 0
    if args.pipeline_command == "plan":
        try:
            built, _graph = engine.make_plan(pipeline)
        except GraphError as exc:
            _print({"summary": str(exc), "lines": [str(exc)], "report": {"valid": False, "error": str(exc)}}, args.json)
            return 1
        lines = [f"{item.task_id}: {item.decision} ({item.reason})" for item in built.tasks]
        _print({"summary": "plan", "lines": lines, "report": built.to_dict()}, args.json)
        return 0
    try:
        result = engine.run(pipeline, force=args.force)
    except ExecutionError as exc:
        _print({"summary": str(exc), "lines": [str(exc)], "report": {"status": "rejected", "error": str(exc)}}, args.json)
        return 1
    lines = [f"{item.task_id}: {item.status.value} {item.cache_reason}" for item in result.tasks]
    _print({"summary": f"{result.status} in {result.duration_seconds:.3f}s", "lines": lines, "report": result.to_dict()}, args.json)
    return 0 if result.status == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
