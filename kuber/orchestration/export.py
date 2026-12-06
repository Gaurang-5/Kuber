"""Mermaid export of a pipeline that was actually constructed."""

from __future__ import annotations

from kuber.orchestration.contracts import PipelineDefinition
from kuber.orchestration.graph import TaskGraph


def mermaid(pipeline: PipelineDefinition) -> str:
    graph = TaskGraph.from_pipeline(pipeline)
    lines = ["flowchart TD"]
    for task_id in graph.nodes:
        label = graph.tasks[task_id].description.replace('"', "'")
        lines.append(f'  {task_id}["{label}"]')
    for source, target in graph.edges():
        lines.append(f"  {source} --> {target}")
    return "\n".join(lines) + "\n"


def dot(pipeline: PipelineDefinition) -> str:
    graph = TaskGraph.from_pipeline(pipeline)
    lines = [f'digraph "{pipeline.pipeline_id}" {{']
    for source, target in graph.edges():
        lines.append(f'  "{source}" -> "{target}";')
    lines.append("}")
    return "\n".join(lines) + "\n"
