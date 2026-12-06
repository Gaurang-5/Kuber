"""Time graph construction and traversal. Tasks are not executed."""

from __future__ import annotations

import time

from kuber.orchestration.contracts import TaskDefinition, TaskOutput
from kuber.orchestration.graph import TaskGraph


def _noop(ctx):
    return {"summary": b""}


def build_tasks(count: int, stride: int = 10) -> list[TaskDefinition]:
    """Chain plus an edge back to node 0 every `stride` nodes."""
    tasks = []
    for index in range(count):
        dependencies = []
        if index:
            dependencies.append(f"n{index - 1:05d}")
        if index and index % stride == 0:
            dependencies.append("n00000")
        tasks.append(TaskDefinition(
            task_id=f"n{index:05d}",
            description=f"node {index}",
            dependencies=tuple(dependencies),
            inputs=(),
            transformation_id="scale.1",
            parameters={"index": index},
            outputs=(TaskOutput("summary"),),
            function=_noop,
        ))
    return tasks


def edge_count(count: int, stride: int = 10) -> int:
    extra = sum(1 for index in range(count) if index and index % stride == 0)
    return (count - 1) + extra


def median(samples: list[float]) -> float:
    ordered = sorted(samples)
    return ordered[len(ordered) // 2]


def measure(sizes: tuple[int, ...] = (100, 1000, 10000), repeats: int = 5, stride: int = 10) -> list[dict]:
    rows = []
    for count in sizes:
        construct = []
        sort_times = []
        walk_times = []
        graph = None
        for _ in range(repeats):
            started = time.perf_counter()
            tasks = build_tasks(count, stride)
            graph = TaskGraph(tasks)
            construct.append(time.perf_counter() - started)
            started = time.perf_counter()
            graph.topological_order()
            sort_times.append(time.perf_counter() - started)
            started = time.perf_counter()
            graph.descendants("n00000")
            walk_times.append(time.perf_counter() - started)
        edges = edge_count(count, stride)
        rows.append({
            "nodes": count,
            "edges": edges,
            "density_edges_per_node": edges / count,
            "repeats": repeats,
            "construction_median_seconds": median(construct),
            "topological_sort_median_seconds": median(sort_times),
            "descendant_walk_median_seconds": median(walk_times),
            "tasks_executed": 0,
        })
    return rows
