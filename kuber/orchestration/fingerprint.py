"""Canonical SHA-256 fingerprints.

Only explicit fields are hashed. Function bytecode, timestamps, run ids, and
temporary paths are not. Dict key order does not matter. List order does.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from kuber.orchestration.contracts import RUNTIME_ID, PinnedDataset, TaskDefinition


def canonical(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: canonical(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [canonical(item) for item in value]
    if isinstance(value, PinnedDataset):
        return canonical({
            "dataset_id": value.dataset_id,
            "version_id": value.version_id,
            "version_number": value.version_number,
            "raw_hash": value.raw_hash,
            "normalized_hash": value.normalized_hash,
        })
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"fingerprint value is not canonical: {type(value).__name__}")


def dumps(value: Any) -> str:
    return json.dumps(canonical(value), separators=(",", ":"), ensure_ascii=True)


def digest(value: Any) -> str:
    return hashlib.sha256(dumps(value).encode("utf-8")).hexdigest()


def task_fingerprint(
    task: TaskDefinition,
    pins: dict[str, PinnedDataset | None],
    upstream: dict[str, dict[str, str]] | None = None,
) -> str:
    """Hash identity, explicit transformation version, parameters, pins, and direct upstream hashes.

    Downstream tasks do not copy their grandparents' dataset hashes. They hash the
    direct upstream output hashes, so an upstream rerun that emits the same bytes
    does not change this fingerprint.
    """
    pinned = []
    for item in task.inputs:
        pin = pins.get(item.dataset_id)
        pinned.append({
            "name": item.name,
            "dataset_id": item.dataset_id,
            "version_id": None if pin is None else pin.version_id,
            "normalized_hash": None if pin is None else pin.normalized_hash,
            "raw_hash": None if pin is None else pin.raw_hash,
        })
    upstream_rows = []
    for dependency in task.dependencies:
        outputs = {} if upstream is None else upstream.get(dependency, {})
        upstream_rows.append({
            "task_id": dependency,
            "outputs": [{"name": name, "hash": outputs[name]} for name in sorted(outputs)],
        })
    payload = {
        "task_id": task.task_id,
        "transformation_id": task.transformation_id,
        "parameters": task.parameters,
        "inputs": pinned,
        "upstream": upstream_rows,
        "runtime_id": RUNTIME_ID,
        "seed": task.seed,
    }
    return digest(payload)
