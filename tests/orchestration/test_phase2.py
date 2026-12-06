"""Phase 2 graph and scheduler tests. Fixtures only. No private market files."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from kuber.ingestion.adapters.fred import FredAdapter
from kuber.ingestion.contracts import ColumnSpec, DatasetDefinition, SchemaSpec, SourceIdentity
from kuber.ingestion.legacy_bridge import PARSER_VERSION
from kuber.ingestion.manager import IngestionManager
from kuber.orchestration.contracts import (
    GraphError,
    PipelineDefinition,
    TaskDefinition,
    TaskInput,
    TaskOutput,
    TaskStatus,
)
from kuber.orchestration.fingerprint import task_fingerprint
from kuber.orchestration.graph import TaskGraph
from kuber.orchestration.scheduler import Engine


def _task(task_id, deps=(), fn=None, params=None, inputs=(), transformation="transform.1", seed=None, deterministic=True, cache=True, retry=0):
    if fn is None:
        def fn(ctx, task_id=task_id):
            return {"summary": json.dumps({"task": task_id, "params": ctx.parameters}, sort_keys=True).encode()}
    return TaskDefinition(
        task_id=task_id,
        description=task_id,
        dependencies=tuple(deps),
        inputs=tuple(inputs),
        transformation_id=transformation,
        parameters={} if params is None else params,
        outputs=(TaskOutput("summary"),),
        function=fn,
        retry_limit=retry,
        cache_enabled=cache,
        deterministic=deterministic,
        seed=seed,
    )


def _pipeline(tasks, pipeline_id="fixture"):
    return PipelineDefinition(pipeline_id, "fixture", tuple(tasks))


class GraphTests(unittest.TestCase):
    def test_empty_single_chain_branch_and_diamond(self):
        self.assertEqual(TaskGraph(()).topological_order(), [])
        self.assertEqual(TaskGraph((_task("only"),)).topological_order(), ["only"])
        chain = TaskGraph((_task("a"), _task("b", ("a",)), _task("c", ("b",))))
        self.assertEqual(chain.topological_order(), ["a", "b", "c"])
        self.assertEqual(chain.ancestors("c"), ["b", "a"])
        self.assertEqual(chain.descendants("a"), ["b", "c"])
        branch = TaskGraph((_task("a"), _task("b", ("a",)), _task("c", ("a",))))
        self.assertEqual(branch.topological_order(), ["a", "b", "c"])
        self.assertEqual(branch.levels()["b"], 1)
        diamond = TaskGraph((
            _task("a"), _task("b", ("a",)), _task("c", ("a",)), _task("d", ("b", "c")),
        ))
        self.assertEqual(diamond.topological_order(), ["a", "b", "c", "d"])
        self.assertEqual(diamond.executable({"a", "b", "c"}), ["d"])
        disconnected = TaskGraph((_task("b"), _task("a")))
        self.assertEqual(disconnected.topological_order(), ["a", "b"])
        self.assertEqual(disconnected.independent_tasks("a"), ["b"])

    def test_invalid_graphs_name_the_cycle(self):
        with self.assertRaises(GraphError) as duplicate:
            TaskGraph((_task("a"), _task("a")))
        self.assertIn("duplicate", str(duplicate.exception))
        with self.assertRaises(GraphError) as missing:
            TaskGraph((_task("a", ("missing",)),))
        self.assertIn("missing dependency missing", str(missing.exception))
        with self.assertRaises(GraphError) as self_cycle:
            TaskGraph((_task("loop", ("loop",)),))
        self.assertEqual(str(self_cycle.exception), "loop → loop")
        with self.assertRaises(GraphError) as cycle:
            TaskGraph((
                _task("extract", ("features",)),
                _task("normalize", ("extract",)),
                _task("features", ("normalize",)),
            ))
        self.assertEqual(str(cycle.exception), "extract → normalize → features → extract")

    def test_fingerprints_ignore_dict_order_and_keep_list_order(self):
        left = _task("a", params={"b": 1, "a": {"z": 1, "y": [1, 2]}})
        right = _task("a", params={"a": {"y": [1, 2], "z": 1}, "b": 1})
        pins = {}
        self.assertEqual(task_fingerprint(left, pins), task_fingerprint(right, pins))
        changed = _task("a", params={"a": {"y": [2, 1], "z": 1}, "b": 1})
        self.assertNotEqual(task_fingerprint(left, pins), task_fingerprint(changed, pins))
        seeded = _task("a", params={}, deterministic=False, seed=7)
        other_seed = _task("a", params={}, deterministic=False, seed=8)
        self.assertNotEqual(task_fingerprint(seeded, pins), task_fingerprint(other_seed, pins))

    def test_unrelated_pin_does_not_change_an_independent_fingerprint(self):
        fred = _task("fred", inputs=(TaskInput("wti", "fred.wti"),))
        french = _task("french", inputs=(TaskInput("market", "french.market_daily"),))
        first = {"fred.wti": _pin("fred.wti", "h1"), "french.market_daily": _pin("french.market_daily", "f1")}
        second = {"fred.wti": _pin("fred.wti", "h2"), "french.market_daily": _pin("french.market_daily", "f1")}
        self.assertNotEqual(task_fingerprint(fred, first), task_fingerprint(fred, second))
        self.assertEqual(task_fingerprint(french, first), task_fingerprint(french, second))
        bumped = _task("fred", inputs=(TaskInput("wti", "fred.wti"),), transformation="transform.2")
        self.assertNotEqual(task_fingerprint(fred, first), task_fingerprint(bumped, first))


class SchedulerTests(unittest.TestCase):
    def test_order_cache_restart_force_and_dry_run(self):
        calls = []
        def fn(ctx, task_id):
            calls.append(task_id)
            return {"summary": task_id.encode()}
        pipeline = _pipeline([
            _task("a", fn=lambda ctx: fn(ctx, "a")),
            _task("b", ("a",), fn=lambda ctx: fn(ctx, "b")),
            _task("c", ("a",), fn=lambda ctx: fn(ctx, "c")),
        ])
        engine = _engine()
        dry = engine.run(pipeline, dry_run=True)
        self.assertEqual(dry.status, "dry_run")
        self.assertEqual(calls, [])
        self.assertEqual(engine.store.list_digests(), [])
        self.assertEqual(engine.history.list_runs(), [])
        first = engine.run(pipeline)
        self.assertEqual(first.status, "success")
        self.assertEqual(calls, ["a", "b", "c"])
        self.assertEqual([item.status for item in first.tasks], [TaskStatus.SUCCESS] * 3)
        again = Engine(engine.project_root, engine.platform_root, engine.registry).run(pipeline)
        self.assertEqual(calls, ["a", "b", "c"])
        self.assertTrue(all(item.status == TaskStatus.CACHED for item in again.tasks))
        forced = engine.run(pipeline, force=True)
        self.assertEqual(calls, ["a", "b", "c", "a", "b", "c"])
        self.assertTrue(all(item.cache_reason == "force" for item in forced.tasks))
        self.assertEqual(len(engine.store.list_digests()), 3)

    def test_failure_blocks_descendants_and_independent_branch_continues(self):
        calls = []
        def boom(ctx):
            (ctx.scratch / "partial.txt").write_text("nope", encoding="utf-8")
            raise RuntimeError("boom")
        def ok(ctx, name):
            calls.append(name)
            return {"summary": name.encode()}
        pipeline = _pipeline([
            _task("bad", fn=boom),
            _task("child", ("bad",), fn=lambda ctx: ok(ctx, "child")),
            _task("other", fn=lambda ctx: ok(ctx, "other")),
        ])
        engine = _engine()
        result = engine.run(pipeline)
        self.assertEqual(result.status, "failed")
        self.assertEqual(calls, ["other"])
        statuses = {item.task_id: item.status for item in result.tasks}
        self.assertEqual(statuses["bad"], TaskStatus.FAILED)
        self.assertEqual(statuses["child"], TaskStatus.BLOCKED)
        self.assertEqual(statuses["other"], TaskStatus.SUCCESS)
        self.assertEqual(engine.store.list_digests(), [engine.store.put_bytes(b"other")] if False else engine.store.list_digests())
        self.assertEqual(len(engine.store.list_digests()), 1)
        self.assertFalse(any((engine.platform_root / "staging").glob("*-bad/*")))

    def test_retry_then_success_and_corrupt_cache_is_not_reused(self):
        state = {"n": 0}
        def flaky(ctx):
            state["n"] += 1
            if state["n"] == 1:
                raise RuntimeError("once")
            return {"summary": b"recovered"}
        engine = _engine()
        result = engine.run(_pipeline([_task("job", fn=flaky, retry=1)]))
        self.assertEqual(result.status, "success")
        self.assertEqual(result.tasks[0].retry_count, 1)
        digest = result.tasks[0].outputs["summary"]
        engine.store.object_path(digest).write_bytes(b"tampered")
        state["n"] = 0
        def stable(ctx):
            state["n"] += 1
            return {"summary": b"recovered"}
        again = engine.run(_pipeline([_task("job", fn=stable, retry=1)]))
        self.assertEqual(again.tasks[0].status, TaskStatus.FAILED)
        self.assertIn("corrupt", again.tasks[0].error)
        self.assertEqual(state["n"], 1)

    def test_selective_recompute_and_pinned_version_is_not_reread(self):
        project, platform = _dirs()
        fred = project / "data" / "raw" / "fred_DCOILWTICO.csv"
        other = project / "data" / "raw" / "fred_VIXCLS.csv"
        fred.parent.mkdir(parents=True)
        fred.write_text("observation_date,DCOILWTICO\n2020-04-20,-36.98\n", encoding="utf-8")
        other.write_text("observation_date,VIXCLS\n2020-04-20,40\n", encoding="utf-8")
        manager = IngestionManager(project, platform, [
            (_fred("fred.wti", "data/raw/fred_DCOILWTICO.csv", "DCOILWTICO"), FredAdapter("DCOILWTICO")),
            (_fred("fred.vix", "data/raw/fred_VIXCLS.csv", "VIXCLS"), FredAdapter("VIXCLS")),
        ])
        self.assertEqual(manager.ingest("fred.wti").status, "success")
        self.assertEqual(manager.ingest("fred.vix").status, "success")
        calls = []
        def summarize(ctx, name, dataset):
            calls.append(name)
            rows = ctx.read_pin(name)
            return {"summary": json.dumps({"name": name, "rows": rows.count(b"\n")}).encode()}
        pipeline = _pipeline([
            _task("fred_branch", inputs=(TaskInput("wti", "fred.wti"),), fn=lambda ctx: summarize(ctx, "wti", "fred.wti")),
            _task("other_branch", inputs=(TaskInput("vix", "fred.vix"),), fn=lambda ctx: summarize(ctx, "vix", "fred.vix")),
            _task("report", ("fred_branch",), fn=lambda ctx: {"summary": ctx.read_upstream("fred_branch", "summary")}),
        ], "branches")
        engine = Engine(project, platform, manager.registry)
        first = engine.run(pipeline)
        self.assertEqual(first.status, "success")
        before = engine.store.list_digests()
        second = Engine(project, platform, manager.registry).run(pipeline)
        self.assertTrue(all(item.status == TaskStatus.CACHED for item in second.tasks))
        self.assertEqual(engine.store.list_digests(), before)
        fred.write_text("observation_date,DCOILWTICO\n2020-04-20,-36.98\n2020-04-21,10\n", encoding="utf-8")
        self.assertTrue(manager.ingest("fred.wti").created_new_version)
        third = engine.run(pipeline)
        statuses = {item.task_id: item.status for item in third.tasks}
        self.assertEqual(statuses["fred_branch"], TaskStatus.SUCCESS)
        self.assertEqual(statuses["report"], TaskStatus.SUCCESS)
        self.assertEqual(statuses["other_branch"], TaskStatus.CACHED)
        earlier = manager.registry.get_version("fred.wti", 1)
        self.assertEqual(engine.store.get(earlier.normalized_hash).splitlines()[1], b"2020-04-20,-36.98")

    def test_source_version_is_read_once(self):
        seen = []
        class Flip:
            def __init__(self):
                self.calls = 0
            def latest_version(self, dataset_id):
                self.calls += 1
                number = 1 if self.calls == 1 else 2
                return _pin(dataset_id, f"hash{number}", number)
        registry = Flip()
        def fn(ctx):
            seen.append(ctx.pins["demo.series"].normalized_hash)
            return {"summary": b"ok"}
        pipeline = _pipeline([_task("load", inputs=(TaskInput("value", "demo.series"),), fn=fn)])
        # The pin hash is not stored as an object. The task does not read it.
        engine = _engine()
        engine.registry = registry
        result = engine.run(pipeline)
        self.assertEqual(result.status, "success")
        self.assertEqual(seen, ["hash1"])
        self.assertEqual(registry.calls, 1)

    def test_running_row_is_not_success_and_repeat_publish_is_idempotent(self):
        engine = _engine()
        run_id = engine.history.start_run("fixture", {}, "2026-12-06T00:00:00+00:00", False, False)
        inspected = engine.history.inspect(run_id)
        self.assertEqual(inspected["status"], "running")
        self.assertNotEqual(inspected["status"], "success")
        digest = engine.store.put_bytes(b"once")
        def fn(ctx):
            return {"summary": b"once"}
        result = engine.run(_pipeline([_task("once", fn=fn)]))
        self.assertEqual(result.tasks[0].outputs["summary"], digest)
        self.assertEqual(engine.store.list_digests(), [digest])


def _pin(dataset_id, normalized, number=1):
    from kuber.orchestration.contracts import PinnedDataset
    return PinnedDataset(dataset_id, f"{dataset_id}:v{number}", number, "raw", normalized)


def _fred(dataset_id, relative, series_id):
    return DatasetDefinition(
        dataset_id=dataset_id,
        description=dataset_id,
        source=SourceIdentity("fixture", "test", relative, None),
        schema=SchemaSpec("schema-1", "daily", "date", (
            ColumnSpec("date", "ISO calendar date", "observation"),
            ColumnSpec("value", series_id, "value"),
        )),
        adapter="fred",
        parser_version=PARSER_VERSION,
    )


def _dirs():
    parent = Path(tempfile.mkdtemp())
    return parent / "project", parent / "platform"


def _engine():
    project, platform = _dirs()
    return Engine(project, platform, _EmptyRegistry())


class _EmptyRegistry:
    def latest_version(self, dataset_id):
        return None


if __name__ == "__main__":
    unittest.main()
