"""Cache hits require a fingerprint match and verified output bytes."""

from __future__ import annotations

from kuber.ingestion.content_store import ContentStore, CorruptionError
from kuber.orchestration.contracts import TaskDefinition
from kuber.orchestration.history import History


def lookup(history: History, store: ContentStore, task: TaskDefinition, fingerprint: str) -> tuple[bool, str, dict[str, str]]:
    if not task.cache_enabled:
        return False, "cache_disabled", {}
    row = history.read_cache(fingerprint)
    if row is None:
        return False, "no_successful_record", {}
    if row["task_id"] != task.task_id or row["transformation_id"] != task.transformation_id:
        return False, "contract_mismatch", {}
    expected = {item.name for item in task.outputs}
    outputs = row["outputs"]
    if set(outputs) != expected:
        return False, "contract_mismatch", {}
    for name, digest in outputs.items():
        if not store.has(digest):
            return False, f"missing_output:{name}", {}
        try:
            store.verify_stored(digest)
        except CorruptionError:
            return False, f"corrupt_output:{name}", {}
        except OSError:
            return False, f"missing_output:{name}", {}
    return True, "verified_hit", outputs
