# Phase 3 readiness

Phase 2 can hand a successful or cached task, with output hashes, to a later check. It does not decide whether a series is clean.

## Safe next step

A quality task that reads a pinned normalized hash and writes a pass or fail artifact through the same scheduler. It should not rebuild `scenario_response_daily.csv` and should not treat the missing 1 Nov 2026 FRED bytes as present.

## Not built

| Area                        | State                                                   |
| --------------------------- | ------------------------------------------------------- |
| Data-quality rules          | Not built. `kuber/quality/` is a README                 |
| Anomaly detection           | Not built                                               |
| Temporal joins              | Not built                                               |
| DuckDB or Parquet warehouse | Not built                                               |
| API and dashboard           | Not built                                               |
| Parallel scheduling         | Not built. Sequential execution is the tested scheduler |

## Constraints

1. Cache identity is the explicit fingerprint. Editing a function without changing `transformation_id` will reuse old output.
2. A corrupt object is not repaired. A recompute that lands on the same digest fails.
3. `orchestration.sqlite` is history and cache metadata. It is not a lineage warehouse.
4. Publication times are still unknown. Do not fill them from file mtimes.
5. Unavailable datasets stay unavailable. The demo does not download them.

## Suggested boundary

One quality task on the already pinned WTI version: count blanks and negative prices, store that count, and fail the task when the schema columns are absent. No new model and no dashboard.
