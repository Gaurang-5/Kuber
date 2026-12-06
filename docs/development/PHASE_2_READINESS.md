# Phase 2 readiness

Phase 2 has been implemented. This file is the note written before that work. The result is `PHASE_2_REPORT.md`.

Phase 1 can hand a dataset id, a raw hash, and a normalized hash to a later task. It does not decide the order of tasks.

## Safe next step

A scheduler that calls `IngestionManager.ingest` and treats `success` as the only input to a downstream check. The first downstream check should stay read-only: confirm `legacy.scenario_response_daily` still matches `3d31123ee357a36afca3cf23192f4e7ca42d20a1dcab9d4832594fc43811c78f` before any new feature table is built beside it.

## Do not treat these as done

| Area                        | State after Phase 1                                                     |
| --------------------------- | ----------------------------------------------------------------------- |
| DAG / incremental execution | Not built. `kuber/orchestration/` is a README                           |
| ML anomaly detection        | Not built                                                               |
| Temporal join               | Not built. Same-day oil in the legacy response table is still not a lag |
| DuckDB / Parquet warehouse  | Libraries are installed. No table is created                            |
| API and dashboard           | Not built                                                               |
| Network refresh             | Not implemented. Adapters return unavailable when the file is missing   |

## Constraints the next phase inherits

1. The 1 Nov 2026 FRED bytes are not on disk. Do not rebuild `scenario_response_daily.csv` from the current FRED files and call it the same dataset.
2. `data/platform/` contains copies of local market bytes and is gitignored. A clone has the code and the synthetic tests, not those objects.
3. Repeating an ingestion parses again. A scheduler that wants to skip parsing has to add that rule and test it. Phase 1 does not skip.
4. Publication and retrieval times are unknown. Do not fill them from file mtimes.

## Suggested Phase 2 boundary

One orchestrated chain: ingest the already registered raw ids, then run the existing in-memory quantile check against the untouched response CSV. No new estimator. No dashboard.
