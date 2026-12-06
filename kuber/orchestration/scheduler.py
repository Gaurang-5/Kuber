"""Sequential scheduler. A task runs only after its dependencies succeeded or were verified hits.

Parallel workers are not used. Sequential order is the tested behavior.
Failure policy: continue tasks that do not depend on the failure. Dependents are BLOCKED
and their functions are not called. Failed outputs are not stored and are not cached.

Publication happens before the success row. put_bytes is idempotent, so a crash after
the blob exists and before the cache row is written becomes a cache miss on the next
run, which writes the same bytes again and then records success.
"""

from __future__ import annotations

import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from kuber.ingestion.content_store import ContentStore, CorruptionError
from kuber.orchestration.cache import lookup
from kuber.orchestration.contracts import (
    ExecutionError,
    GraphError,
    PipelineDefinition,
    PipelineResult,
    TaskResult,
    TaskStatus,
)
from kuber.orchestration.fingerprint import task_fingerprint
from kuber.orchestration.graph import TaskGraph
from kuber.orchestration.history import History
from kuber.orchestration.planner import plan, resolve_pins


class TaskContext:
    def __init__(self, task, pins, upstream, store, project_root: Path, scratch: Path) -> None:
        self.task = task
        self.parameters = task.parameters
        self.seed = task.seed
        self.pins = pins
        self.upstream = upstream
        self.store = store
        self.project_root = project_root
        self.scratch = scratch

    def read_pin(self, name: str) -> bytes:
        for item in self.task.inputs:
            if item.name == name:
                pin = self.pins[item.dataset_id]
                return self.store.get(pin.normalized_hash)
        raise KeyError(name)

    def read_upstream(self, task_id: str, output: str) -> bytes:
        return self.store.get(self.upstream[task_id][output])


class Engine:
    def __init__(self, project_root: Path, platform_root: Path, registry=None) -> None:
        self.project_root = Path(project_root)
        self.platform_root = Path(platform_root)
        self.store = ContentStore(self.platform_root)
        self.history = History(self.platform_root / "orchestration.sqlite")
        if registry is None:
            from kuber.ingestion.registry import Registry
            registry = Registry(self.platform_root / "registry.sqlite")
        self.registry = registry

    def graph(self, pipeline: PipelineDefinition) -> TaskGraph:
        return TaskGraph.from_pipeline(pipeline)

    def validate(self, pipeline: PipelineDefinition) -> TaskGraph:
        return self.graph(pipeline)

    def make_plan(self, pipeline: PipelineDefinition, pins=None):
        graph = self.graph(pipeline)
        frozen = resolve_pins(pipeline, self.registry) if pins is None else pins
        return plan(pipeline, graph, frozen, self.history, self.store), graph

    def run(self, pipeline: PipelineDefinition, *, force: bool = False, dry_run: bool = False, pins=None) -> PipelineResult:
        started = time.perf_counter()
        started_at = _now()
        try:
            built, graph = self.make_plan(pipeline, pins)
        except GraphError as exc:
            raise ExecutionError(str(exc)) from exc
        if dry_run:
            return PipelineResult(
                run_id="",
                pipeline_id=pipeline.pipeline_id,
                status="dry_run",
                dry_run=True,
                plan=built,
                duration_seconds=time.perf_counter() - started,
            )
        frozen = built.pins
        run_id = self.history.start_run(
            pipeline.pipeline_id,
            {key: None if value is None else value.__dict__ for key, value in frozen.items()},
            started_at,
            force,
            False,
        )
        by_id = {task.task_id: task for task in pipeline.tasks}
        upstream: dict[str, dict[str, str]] = {}
        failed: set[str] = set()
        blocked: set[str] = set()
        results: list[TaskResult] = []

        for task_id in built.order:
            task = by_id[task_id]
            missing = [item.dataset_id for item in task.inputs if frozen.get(item.dataset_id) is None]
            if missing:
                result = TaskResult(
                    task_id=task_id,
                    status=TaskStatus.BLOCKED,
                    fingerprint=None,
                    cache_decision="miss",
                    cache_reason="missing source version: " + ", ".join(missing),
                    error="missing source version: " + ", ".join(missing),
                )
                blocked.add(task_id)
                self._persist_task(run_id, task, result)
                results.append(result)
                continue
            if any(dependency in failed or dependency in blocked for dependency in task.dependencies):
                result = TaskResult(
                    task_id=task_id,
                    status=TaskStatus.BLOCKED,
                    fingerprint=None,
                    cache_decision="miss",
                    cache_reason="dependency_failed",
                    error="dependency failed",
                )
                blocked.add(task_id)
                self._persist_task(run_id, task, result)
                results.append(result)
                continue
            result = self._execute_task(run_id, task, frozen, upstream, force)
            results.append(result)
            if result.status in {TaskStatus.SUCCESS, TaskStatus.CACHED}:
                upstream[task_id] = dict(result.outputs)
            else:
                failed.add(task_id)
        status = "success" if not failed and not blocked else "failed"
        self.history.finish_run(run_id, status, _now(), time.perf_counter() - started)
        return PipelineResult(run_id, pipeline.pipeline_id, status, False, built, results, time.perf_counter() - started)

    def _execute_task(self, run_id, task, pins, upstream, force: bool) -> TaskResult:
        timer = time.perf_counter()
        started_at = _now()
        fingerprint = task_fingerprint(task, pins, upstream)
        if not force:
            hit, reason, outputs = lookup(self.history, self.store, task, fingerprint)
            if hit:
                result = TaskResult(
                    task.task_id, TaskStatus.CACHED, fingerprint, "hit", reason, outputs,
                    duration_seconds=time.perf_counter() - timer, started_at=started_at, finished_at=_now(),
                )
                self._persist_task(run_id, task, result)
                return result
            cache_reason = "force" if False else reason
        else:
            cache_reason = "force"
        scratch = self.platform_root / "staging" / f"{run_id}-{task.task_id}"
        scratch.mkdir(parents=True, exist_ok=True)
        context = TaskContext(task, pins, upstream, self.store, self.project_root, scratch)
        attempt = 0
        error = None
        produced = None
        while attempt <= task.retry_limit:
            try:
                produced = task.function(context)
                error = None
                break
            except Exception as exc:
                error = str(exc)
                attempt += 1
        retries = max(0, attempt - (0 if produced is not None else 1)) if produced is None else max(0, attempt)
        if produced is None:
            shutil.rmtree(scratch, ignore_errors=True)
            result = TaskResult(
                task.task_id, TaskStatus.FAILED, fingerprint, "miss", cache_reason, {},
                error=error, retry_count=task.retry_limit if attempt > task.retry_limit else attempt,
                duration_seconds=time.perf_counter() - timer, started_at=started_at, finished_at=_now(),
            )
            self._persist_task(run_id, task, result)
            return result
        try:
            stored = self._publish(task, produced)
        except (CorruptionError, OSError, ValueError) as exc:
            shutil.rmtree(scratch, ignore_errors=True)
            result = TaskResult(
                task.task_id, TaskStatus.FAILED, fingerprint, "miss", "publish_failed", {},
                error=str(exc), retry_count=retries,
                duration_seconds=time.perf_counter() - timer, started_at=started_at, finished_at=_now(),
            )
            self._persist_task(run_id, task, result)
            return result
        finished = _now()
        if task.cache_enabled:
            self.history.write_cache(fingerprint, task.task_id, task.transformation_id, stored, finished)
        result = TaskResult(
            task.task_id, TaskStatus.SUCCESS, fingerprint, "miss", cache_reason, stored,
            retry_count=retries, duration_seconds=time.perf_counter() - timer,
            started_at=started_at, finished_at=finished,
        )
        self._persist_task(run_id, task, result)
        shutil.rmtree(scratch, ignore_errors=True)
        return result

    def _publish(self, task, produced: dict) -> dict[str, str]:
        expected = [item.name for item in task.outputs]
        if set(produced) != set(expected):
            raise ValueError(f"{task.task_id} outputs {sorted(produced)} != {expected}")
        stored = {}
        for name in expected:
            payload = produced[name]
            if not isinstance(payload, (bytes, bytearray)):
                raise ValueError(f"{task.task_id} output {name} is not bytes")
            digest = self.store.put_bytes(bytes(payload))
            self.store.verify_stored(digest)
            stored[name] = digest
        return stored

    def _persist_task(self, run_id: str, task, result: TaskResult) -> None:
        self.history.record_task(run_id, {
            "task_id": result.task_id,
            "fingerprint": result.fingerprint,
            "dependencies": list(task.dependencies),
            "started_at": result.started_at,
            "finished_at": result.finished_at,
            "duration_seconds": result.duration_seconds,
            "status": result.status.value,
            "cache_decision": result.cache_decision,
            "cache_reason": result.cache_reason,
            "outputs": result.outputs,
            "error": result.error,
            "retry_count": result.retry_count,
        })


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
