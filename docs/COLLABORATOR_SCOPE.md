# Collaborator responsibilities

These assignments reproduce the authorized ownership split. The public collaboration request defines the responsibilities below.

| Agent | Branch | Ownership |
| --- | --- | --- |
| 3 | `kuber/temporal` | `kuber/temporal/`, temporal tests and benchmarks, Phase 5 documentation |
| 4 | `kuber/storage-lineage` | `kuber/storage/`, `kuber/lineage/`, storage and lineage tests and benchmarks, Phase 6A documentation |

Keep new tests in `tests/temporal/`, `tests/storage/`, or `tests/lineage/` with package initializers so unittest discovery recurses. Keep benchmarks in matching directories under `benchmarks/`. Put Phase 5 and Phase 6A documentation under `docs/development/`. These directory conventions are setup guidance, not previously recovered specifications.

Read the Phase 1 and Phase 2 architecture and contract definitions before implementation. Preserve immutable content hashes, dataset version pins, source provenance, missing-data distinctions, and scheduler behavior. Coordinate shared interfaces and dependency changes before editing them. Do not alter frontend or ML work. Submit draft pull requests against `kuber/data-platform`; merge only after implementation and tests have been reviewed.

Agent 3: temporal join algorithms, revision-aware retrieval, rolling windows, feature engineering, data leakage prevention and performance benchmarks.

Agent 4: DuckDB analytical storage, Parquet materialization, versioned feature storage, lineage, BFS/DFS traversal, database design and storage benchmarks.
