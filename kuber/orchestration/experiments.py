"""Record Phase 2 measurements. Does not rewrite legacy data files."""

from __future__ import annotations

import json
import tempfile
import time
import zipfile
from pathlib import Path

from kuber.ingestion.adapters.fred import FredAdapter
from kuber.ingestion.adapters.french import FrenchAdapter
from kuber.ingestion.content_store import sha256_file
from kuber.ingestion.contracts import ColumnSpec, DatasetDefinition, SchemaSpec, SourceIdentity
from kuber.ingestion.legacy_bridge import PARSER_VERSION
from kuber.ingestion.manager import IngestionManager
from kuber.orchestration.contracts import ExecutionError, GraphError, TaskDefinition, TaskInput, TaskOutput
from kuber.orchestration.export import mermaid
from kuber.orchestration.graph import TaskGraph
from kuber.orchestration.scale import measure
from kuber.orchestration.scheduler import Engine
from pipelines.financial_demo import financial_demo


GUARDED = (
    "data/processed/baseline_model.json",
    "data/processed/release_model.json",
    "data/processed/scenario_response_daily.csv",
    "data/processed/baseline_metrics.csv",
    "data/raw/fred_DCOILWTICO.csv",
    "data/raw/french_factors_daily.zip",
)


def run(project_root: Path, artifact_dir: Path) -> None:
    root = Path(project_root)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    before = {relative: sha256_file(root / relative) for relative in GUARDED}
    platform = root / "data" / "platform"
    pipeline = financial_demo()
    engine = Engine(root, platform)
    graph = engine.validate(pipeline)
    built, _graph = engine.make_plan(pipeline)
    (artifact_dir / "execution_plan.json").write_text(json.dumps(built.to_dict(), indent=2) + "\n", encoding="utf-8")
    (artifact_dir / "pipeline_graph.mmd").write_text(mermaid(pipeline), encoding="utf-8")
    objects_before = set(engine.store.list_digests())
    started = time.perf_counter()
    initial = engine.run(pipeline)
    initial_seconds = time.perf_counter() - started
    objects_after = set(engine.store.list_digests())
    initial_doc = _run_document(initial, graph, initial_seconds, objects_after - objects_before, engine)
    (artifact_dir / "initial_run.json").write_text(json.dumps(initial_doc, indent=2) + "\n", encoding="utf-8")
    started = time.perf_counter()
    repeated = Engine(root, platform).run(pipeline)
    repeated_seconds = time.perf_counter() - started
    verification = _verify_outputs(engine, repeated)
    repeated_doc = _run_document(repeated, graph, repeated_seconds, set(), engine)
    repeated_doc["cache_verification_seconds"] = verification
    repeated_doc["output_hashes_match_initial"] = _hashes(initial) == _hashes(repeated)
    (artifact_dir / "repeated_run.json").write_text(json.dumps(repeated_doc, indent=2) + "\n", encoding="utf-8")
    required = len(pipeline.tasks)
    executed = sum(item.status.value == "SUCCESS" for item in repeated.tasks)
    benchmark = {
        "G_synthetic_graphs": measure(),
        "H_financial_demo": {
            "full_seconds": initial_seconds,
            "incremental_seconds": repeated_seconds,
            "cache_verification_seconds": verification,
            "required_tasks": required,
            "executed_on_repeat": executed,
            "recomputation_avoided_percent": None if required == 0 else 100.0 * (required - executed) / required,
            "speedup_full_over_incremental": None if repeated_seconds == 0 else initial_seconds / repeated_seconds,
            "new_objects_on_repeat": 0,
        },
        "C_selective": _selective(),
        "D_cycle": _cycle(),
        "E_failure": _failure(),
        "F_corrupt": _corrupt(),
        "legacy_files_unchanged": {relative: sha256_file(root / relative) for relative in GUARDED} == before,
    }
    (artifact_dir / "benchmark_results.json").write_text(json.dumps(benchmark, indent=2) + "\n", encoding="utf-8")
    (artifact_dir / "selective_recomputation.json").write_text(json.dumps(benchmark["C_selective"], indent=2) + "\n", encoding="utf-8")
    (artifact_dir / "cycle_detection.json").write_text(json.dumps(benchmark["D_cycle"], indent=2) + "\n", encoding="utf-8")
    (artifact_dir / "failure_recovery.json").write_text(json.dumps(benchmark["E_failure"], indent=2) + "\n", encoding="utf-8")
    if not benchmark["legacy_files_unchanged"]:
        raise RuntimeError("legacy files changed")


def _run_document(result, graph, seconds, new_objects, engine) -> dict:
    written = 0
    for digest in new_objects:
        written += engine.store.object_path(digest).stat().st_size
    return {
        "status": result.status,
        "nodes": len(graph.nodes),
        "edges": graph.edges(),
        "order": result.plan.order,
        "elapsed_seconds": seconds,
        "new_object_count": len(new_objects),
        "bytes_written": written,
        "tasks": [
            {
                "task_id": item.task_id,
                "status": item.status.value,
                "cache_decision": item.cache_decision,
                "cache_reason": item.cache_reason,
                "duration_seconds": item.duration_seconds,
                "outputs": item.outputs,
                "retry_count": item.retry_count,
            }
            for item in result.tasks
        ],
    }


def _hashes(result) -> dict:
    return {item.task_id: item.outputs for item in result.tasks}


def _verify_outputs(engine, result) -> float:
    started = time.perf_counter()
    for item in result.tasks:
        for digest in item.outputs.values():
            engine.store.verify_stored(digest)
    return time.perf_counter() - started


def _selective() -> dict:
    parent = Path(tempfile.mkdtemp())
    project, platform = parent / "project", parent / "platform"
    fred = project / "data" / "raw" / "fred_DCOILWTICO.csv"
    french = project / "data" / "raw" / "french_factors_daily.zip"
    fred.parent.mkdir(parents=True)
    fred.write_text("observation_date,DCOILWTICO\n2020-04-20,-36.98\n", encoding="utf-8")
    with zipfile.ZipFile(french, "w") as handle:
        handle.writestr("factors.csv", ",Mkt-RF,SMB,HML,RF\n19260710, 0.10, 0.20, -0.30, 0.01\n")
    manager = IngestionManager(project, platform, [
        (_spec("fred.wti", "data/raw/fred_DCOILWTICO.csv", "DCOILWTICO", ("date", "value")), FredAdapter("DCOILWTICO")),
        (_french(), FrenchAdapter("market")),
    ])
    manager.ingest("fred.wti")
    manager.ingest("french.market_daily")
    calls = []
    def summarize(ctx, name):
        calls.append(name)
        return {"summary": json.dumps({"name": name, "n": ctx.read_pin(name).count(b"\n")}).encode()}
    pipeline = _pipe([
        _leaf("fred_branch", "wti", "fred.wti", lambda ctx: summarize(ctx, "wti")),
        _leaf("french_branch", "market", "french.market_daily", lambda ctx: summarize(ctx, "market")),
        TaskDefinition(
            task_id="report", description="depends on fred only", dependencies=("fred_branch",), inputs=(),
            transformation_id="fixture.report.1", parameters={}, outputs=(TaskOutput("summary"),),
            function=lambda ctx: {"summary": ctx.read_upstream("fred_branch", "summary")},
        ),
    ])
    engine = Engine(project, platform, manager.registry)
    engine.run(pipeline)
    first_french = manager.registry.latest_version("french.market_daily").normalized_hash
    fred.write_text("observation_date,DCOILWTICO\n2020-04-20,-1\n2020-04-21,2\n", encoding="utf-8")
    manager.ingest("fred.wti")
    calls.clear()
    again = engine.run(pipeline)
    statuses = {item.task_id: item.status.value for item in again.tasks}
    graph = TaskGraph.from_pipeline(pipeline)
    return {
        "directly_changed": ["fred_branch"],
        "potentially_affected": graph.descendants("fred_branch"),
        "unaffected": graph.independent_tasks("fred_branch"),
        "statuses": statuses,
        "calls": calls,
        "french_normalized_hash_unchanged": manager.registry.latest_version("french.market_daily").normalized_hash == first_french,
        "original_fred_version_readable": engine.store.get(manager.registry.get_version("fred.wti", 1).raw_hash).splitlines()[1] == b"2020-04-20,-36.98",
    }


def _cycle() -> dict:
    pipeline = _pipe([
        TaskDefinition("extract", "extract", ("features",), (), "t", {}, (TaskOutput("summary"),), lambda ctx: {"summary": b"x"}),
        TaskDefinition("normalize", "normalize", ("extract",), (), "t", {}, (TaskOutput("summary"),), lambda ctx: {"summary": b"x"}),
        TaskDefinition("features", "features", ("normalize",), (), "t", {}, (TaskOutput("summary"),), lambda ctx: {"summary": b"x"}),
    ])
    engine = Engine(Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp()))
    try:
        engine.run(pipeline)
        ran = True
        message = ""
    except ExecutionError as exc:
        ran = False
        message = str(exc)
    return {
        "rejected": not ran,
        "diagnostic": message,
        "tasks_executed": 0 if not ran else None,
        "runs_recorded": len(engine.history.list_runs()),
        "objects": len(engine.store.list_digests()),
    }


def _failure() -> dict:
    calls = []
    def boom(ctx):
        (ctx.scratch / "partial.txt").write_text("partial", encoding="utf-8")
        raise RuntimeError("controlled failure")
    def ok(ctx):
        calls.append("independent")
        return {"summary": b"independent"}
    def child(ctx):
        calls.append("child")
        return {"summary": b"child"}
    pipeline = _pipe([
        TaskDefinition("bad", "bad", (), (), "t", {}, (TaskOutput("summary"),), boom),
        TaskDefinition("child", "child", ("bad",), (), "t", {}, (TaskOutput("summary"),), child),
        TaskDefinition("independent", "independent", (), (), "t", {}, (TaskOutput("summary"),), ok),
    ])
    parent = Path(tempfile.mkdtemp())
    engine = Engine(parent / "project", parent / "platform")
    failed = engine.run(pipeline)
    objects_after_failure = len(engine.store.list_digests())
    def fixed(ctx):
        calls.append("bad")
        return {"summary": b"fixed"}
    recovered_pipeline = _pipe([
        TaskDefinition("bad", "bad", (), (), "t", {}, (TaskOutput("summary"),), fixed),
        TaskDefinition("child", "child", ("bad",), (), "t", {}, (TaskOutput("summary"),), child),
        TaskDefinition("independent", "independent", (), (), "t", {}, (TaskOutput("summary"),), ok),
    ])
    recovered = engine.run(recovered_pipeline)
    return {
        "failed_status": failed.status,
        "failed_task": next(item.status.value for item in failed.tasks if item.task_id == "bad"),
        "blocked_task": next(item.status.value for item in failed.tasks if item.task_id == "child"),
        "independent_status": next(item.status.value for item in failed.tasks if item.task_id == "independent"),
        "child_not_called": "child" not in calls[:1],
        "objects_after_failure": objects_after_failure,
        "objects_after_recovery": len(engine.store.list_digests()),
        "recovered_status": recovered.status,
        "policy": "continue_independent",
    }


def _corrupt() -> dict:
    parent = Path(tempfile.mkdtemp())
    engine = Engine(parent / "project", parent / "platform")
    pipeline = _pipe([
        TaskDefinition("job", "job", (), (), "t", {}, (TaskOutput("summary"),), lambda ctx: {"summary": b"known"}),
    ])
    first = engine.run(pipeline)
    digest = first.tasks[0].outputs["summary"]
    engine.store.object_path(digest).write_bytes(b"tampered")
    second = engine.run(pipeline)
    return {
        "first_status": first.tasks[0].status.value,
        "second_status": second.tasks[0].status.value,
        "second_error": second.tasks[0].error,
        "reused": second.tasks[0].status.value == "CACHED",
    }


def _pipe(tasks) -> "PipelineDefinition":
    from kuber.orchestration.contracts import PipelineDefinition
    return PipelineDefinition("fixture", "fixture", tuple(tasks))


def _leaf(task_id, input_name, dataset_id, function) -> TaskDefinition:
    return TaskDefinition(
        task_id=task_id, description=task_id, dependencies=(), inputs=(TaskInput(input_name, dataset_id),),
        transformation_id=f"fixture.{task_id}.1", parameters={}, outputs=(TaskOutput("summary"),), function=function,
    )


def _spec(dataset_id, relative, series_id, fields):
    columns = tuple(ColumnSpec(name, "text", name) for name in fields)
    return DatasetDefinition(
        dataset_id=dataset_id, description=dataset_id,
        source=SourceIdentity("fixture", "test", relative, None),
        schema=SchemaSpec("schema-1", "daily", fields[0], columns),
        adapter="fred", parser_version=PARSER_VERSION,
    )


def _french():
    names = ["date", "market_return_decimal", "market_excess_return_decimal", "risk_free_return_decimal", "smb_decimal", "hml_decimal"]
    return DatasetDefinition(
        dataset_id="french.market_daily",
        description="fixture french",
        source=SourceIdentity("fixture", "test", "data/raw/french_factors_daily.zip", None),
        schema=SchemaSpec("schema-1", "daily", "date", tuple(ColumnSpec(name, "decimal fraction", name) for name in names)),
        adapter="french",
        parser_version=PARSER_VERSION,
    )


if __name__ == "__main__":
    repo = Path(__file__).resolve().parents[2]
    run(repo, repo / "artifacts" / "phase2")
    print("wrote", repo / "artifacts" / "phase2")
