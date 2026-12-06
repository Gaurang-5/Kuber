"""Records for a pipeline run. Status strings are the scheduler's states."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable


class TaskStatus(str, Enum):
    PENDING = "PENDING"
    READY = "READY"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    CACHED = "CACHED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"


class GraphError(ValueError):
    """The pipeline graph cannot be scheduled."""


class ExecutionError(RuntimeError):
    """A task or a pipeline failed."""


RUNTIME_ID = "kuber-phase2-stdlib-1"


@dataclass(frozen=True)
class TaskInput:
    name: str
    dataset_id: str


@dataclass(frozen=True)
class TaskOutput:
    name: str
    media_type: str = "application/json"


@dataclass(frozen=True)
class PinnedDataset:
    dataset_id: str
    version_id: str
    version_number: int
    raw_hash: str
    normalized_hash: str


@dataclass(frozen=True)
class TaskDefinition:
    task_id: str
    description: str
    dependencies: tuple[str, ...]
    inputs: tuple[TaskInput, ...]
    transformation_id: str
    parameters: dict
    outputs: tuple[TaskOutput, ...]
    function: Callable
    retry_limit: int = 0
    cache_enabled: bool = True
    deterministic: bool = True
    seed: int | None = None

    def __post_init__(self) -> None:
        if not self.task_id or any(character.isspace() for character in self.task_id):
            raise GraphError(f"task id is blank or contains space: {self.task_id!r}")
        if self.retry_limit < 0:
            raise GraphError("retry_limit cannot be negative")
        if not self.deterministic and self.seed is None:
            raise GraphError(f"{self.task_id} is nondeterministic and needs a seed")
        if not self.outputs:
            raise GraphError(f"{self.task_id} declares no outputs")


@dataclass(frozen=True)
class PipelineDefinition:
    pipeline_id: str
    description: str
    tasks: tuple[TaskDefinition, ...]


@dataclass(frozen=True)
class PlannedTask:
    task_id: str
    level: int
    decision: str
    reason: str
    pinned: tuple[PinnedDataset, ...] = ()


@dataclass
class ExecutionPlan:
    pipeline_id: str
    order: list[str]
    edges: list[tuple[str, str]]
    tasks: list[PlannedTask]
    pins: dict[str, PinnedDataset | None]
    valid: bool
    error: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "pipeline_id": self.pipeline_id,
            "valid": self.valid,
            "error": self.error,
            "order": self.order,
            "edges": [{"from": src, "to": dst} for src, dst in self.edges],
            "pins": {
                key: None if value is None else {
                    "dataset_id": value.dataset_id,
                    "version_id": value.version_id,
                    "version_number": value.version_number,
                    "raw_hash": value.raw_hash,
                    "normalized_hash": value.normalized_hash,
                }
                for key, value in self.pins.items()
            },
            "tasks": [
                {
                    "task_id": item.task_id,
                    "level": item.level,
                    "decision": item.decision,
                    "reason": item.reason,
                }
                for item in self.tasks
            ],
        }


@dataclass
class TaskResult:
    task_id: str
    status: TaskStatus
    fingerprint: str | None
    cache_decision: str
    cache_reason: str
    outputs: dict[str, str] = field(default_factory=dict)
    error: str | None = None
    retry_count: int = 0
    duration_seconds: float = 0.0
    started_at: str | None = None
    finished_at: str | None = None


@dataclass
class PipelineResult:
    run_id: str
    pipeline_id: str
    status: str
    dry_run: bool
    plan: ExecutionPlan
    tasks: list[TaskResult] = field(default_factory=list)
    duration_seconds: float = 0.0

    def to_dict(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "pipeline_id": self.pipeline_id,
            "status": self.status,
            "dry_run": self.dry_run,
            "duration_seconds": self.duration_seconds,
            "plan": self.plan.to_dict(),
            "tasks": [
                {
                    "task_id": item.task_id,
                    "status": item.status.value,
                    "fingerprint": item.fingerprint,
                    "cache_decision": item.cache_decision,
                    "cache_reason": item.cache_reason,
                    "outputs": item.outputs,
                    "error": item.error,
                    "retry_count": item.retry_count,
                    "duration_seconds": item.duration_seconds,
                    "started_at": item.started_at,
                    "finished_at": item.finished_at,
                }
                for item in self.tasks
            ],
        }
