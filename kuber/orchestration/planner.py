"""Plan a run before any task function is called."""

from __future__ import annotations

from kuber.ingestion.content_store import ContentStore
from kuber.orchestration.cache import lookup
from kuber.orchestration.contracts import (
    ExecutionPlan,
    PinnedDataset,
    PipelineDefinition,
    PlannedTask,
    TaskDefinition,
)
from kuber.orchestration.fingerprint import task_fingerprint
from kuber.orchestration.graph import TaskGraph
from kuber.orchestration.history import History


def resolve_pins(pipeline: PipelineDefinition, registry) -> dict[str, PinnedDataset | None]:
    """Read each dataset version once. Later latest-version changes are ignored."""
    needed: list[str] = []
    for task in pipeline.tasks:
        for item in task.inputs:
            if item.dataset_id not in needed:
                needed.append(item.dataset_id)
    pins: dict[str, PinnedDataset | None] = {}
    for dataset_id in needed:
        version = registry.latest_version(dataset_id)
        if version is None:
            pins[dataset_id] = None
            continue
        pins[dataset_id] = PinnedDataset(
            dataset_id=version.dataset_id,
            version_id=version.version_id,
            version_number=version.version_number,
            raw_hash=version.raw_hash,
            normalized_hash=version.normalized_hash,
        )
    return pins


def plan(
    pipeline: PipelineDefinition,
    graph: TaskGraph,
    pins: dict[str, PinnedDataset | None],
    history: History | None = None,
    store: ContentStore | None = None,
) -> ExecutionPlan:
    levels = graph.levels()
    order = graph.topological_order()
    planned: list[PlannedTask] = []
    by_id = {task.task_id: task for task in pipeline.tasks}
    for task_id in order:
        task = by_id[task_id]
        task_pins = _task_pins(task, pins)
        missing = [item.dataset_id for item in task.inputs if pins.get(item.dataset_id) is None]
        if missing:
            decision, reason = "missing_input", "missing source version: " + ", ".join(missing)
        elif task.dependencies:
            decision = "potentially_stale"
            reason = "upstream output hashes are unknown until those tasks run"
        else:
            fingerprint = task_fingerprint(task, pins, {})
            if history is not None and store is not None and task.cache_enabled:
                hit, why, _outputs = lookup(history, store, task, fingerprint)
            else:
                hit, why = False, "no_cache"
            if hit:
                decision, reason = "reusable", why
            else:
                decision, reason = "must_run", why
        planned.append(PlannedTask(task_id, levels[task_id], decision, reason, task_pins))
    return ExecutionPlan(
        pipeline_id=pipeline.pipeline_id,
        order=order,
        edges=graph.edges(),
        tasks=planned,
        pins=pins,
        valid=True,
    )


def _task_pins(task: TaskDefinition, pins: dict[str, PinnedDataset | None]) -> tuple[PinnedDataset, ...]:
    found = []
    for item in task.inputs:
        pin = pins.get(item.dataset_id)
        if pin is not None:
            found.append(pin)
    return tuple(found)
