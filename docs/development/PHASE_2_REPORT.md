# Phase 2 report

Branch: `kuber/data-platform`  
Base: `31f20e1`  
Date: 6 Dec 2026 (IST)

Phase 2 adds a sequential DAG engine. It does not add data-quality rules, anomaly detection, a temporal join, a warehouse, a frontend, or an API. Tasks run one at a time. `ThreadPoolExecutor` was not added.

## What was verified in Phase 1 before this design

`ContentStore.put_bytes` streams SHA-256 and uses `os.link`, so an existing object is not replaced. `Registry.latest_version` returns the latest ingested version. Those two facts are what the scheduler uses. The Phase 1 repeat still parses; the new cache is a separate table, not a change to ingestion.

## Engine

| Piece              | Role                                                                             |
| ------------------ | -------------------------------------------------------------------------------- |
| `TaskGraph`        | Adjacency lists, iterative cycle DFS, Kahn with a heap                           |
| `plan`             | Pins dataset versions once and marks downstream tasks potentially stale          |
| `task_fingerprint` | SHA-256 of explicit fields. Dict key order is normalized. Bytecode is not hashed |
| `lookup`           | A hit needs the fingerprint, every output blob, and a matching hash              |
| `Engine.run`       | Sequential. Failed tasks block dependents. Other branches continue               |
| `History`          | `orchestration.sqlite` runs and cache rows. The content store is unchanged       |

The financial demo reads pinned SPY, WTI, DGS10, VIX, and French market versions, writes summaries into the content store, and hashes the legacy response file without modifying it.

## Tests

| Suite                                     | Discovered | Passed | Failed | Skipped |
| ----------------------------------------- | ---------: | -----: | -----: | ------: |
| Legacy, including the Phase 0 layout test |         54 |     48 |      0 |       6 |
| Phase 1 `tests/ingestion`                 |         11 |     11 |      0 |       0 |
| Phase 2 `tests/orchestration`             |         10 |     10 |      0 |       0 |
| Combined `discover -s tests`              |         75 |     69 |      0 |       6 |

## Experiments

Cold scheduler run of `financial-demo`: 5 tasks executed, 0 cached, 5 new objects, 1,273 bytes written, 0.111 seconds. Repeat: 5 cache hits, 0 new objects, same output hashes, 0.00591 seconds. Speedup 18.7. Recomputation avoided 100 percent. Cache verification of those outputs took 0.00027 seconds.

Synthetic graphs, median of 5, no task functions called. Density is about 1.10 edges per node. Construction time from 100 to 10,000 nodes grew much faster than the node count (0.00039 s to 0.764 s). This run does not support a linear-scaling claim for construction. Topological sort went from 2.4e-5 s to 0.00261 s.

A synthetic FRED change recomputed `fred_branch` and `report` and left `french_branch` cached. The cycle `extract → normalize → features → extract` was rejected with no runs and no objects. A failed task published nothing, blocked its child, and let an independent task succeed. A later run with the task fixed succeeded. A corrupted cached object was not reused. Recompute then failed because Phase 1 will not overwrite that object. That is an explicit integrity failure, not a silent hit.

Legacy file hashes were unchanged.

## Limitations

- Caching follows `transformation_id`, parameters, pins, and direct upstream hashes. It does not hash arbitrary Python functions.
- A corrupt object whose digest matches the recomputed bytes cannot be repaired. The task fails.
- Parallel execution is not implemented, so no CPU speedup is claimed.
- Publication and retrieval times are still unknown.
- The 1 Nov 2026 FRED bytes are still absent.

## Phase 3

Not started. The next boundary is `PHASE_3_READINESS.md`.

PHASE 2: GO — READY FOR PHASE 3
