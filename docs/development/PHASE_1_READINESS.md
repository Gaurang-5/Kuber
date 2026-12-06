# Phase 1 readiness

Phase 1 has since been implemented. This file is the constraint list that was written before that work. The result is `PHASE_1_REPORT.md`.

## Safe to start

- Add functions under `kuber/ingestion/` that call the existing collectors and return the paths and hashes already recorded in `docs/development/dataset-hashes.json`.
- Give the pinned response table an explicit version id. The id should include `scenario_response_daily.csv` hash `3d31123ee357a36afca3cf23192f4e7ca42d20a1dcab9d4832594fc43811c78f` and the three FRED hashes stored inside `scenario_response_quality.json`, not the hashes of the FRED files on disk today.
- Keep running `.venv/bin/python -m unittest discover -s tests` after each change.

## Do not do in Phase 1

- Run `scripts/build_model_tables.py` or `scripts/evaluate_baseline.py` as writers against the current FRED files. The WTI, DGS10, and VIX hashes no longer match the quality report. The original bytes are gone.
- Run `scripts/build_dataset.py` or `scripts/collect_context.py` in a mode that replaces `data/processed`.
- Implement a scheduler, an anomaly model, a Parquet lake, a lineage database, or a dashboard and mark it complete. Those directories are placeholders.
- Import `third_party/ucronia` into the platform.
- Commit `.env`, market data, or `archive/generated`.
- Delete or recreate `.venv`.

## Blockers that Phase 1 inherits

1. The FRED inputs that match the fitted response table cannot be restored. Any "rebuild from source" will be a new experiment and must be stored as a new version, beside the current CSV, not over it.
2. A fresh git clone has no `data/processed` and no `.phase0-snapshot`. Numerical checks pass only on a machine that still has those local files.
3. Widget tests skip until `ipywidgets` is installed in the interpreter that runs them. Live extraction needs a Ministral server. Neither is required to register dataset versions.

## Suggested first patch

One module, `kuber/ingestion/versions.py`, that reads `docs/development/dataset-hashes.json` and `data/processed/scenario_response_quality.json` and reports match or mismatch. It should not download, and it should not write `data/processed`. A test can point it at a temporary copy of the quality JSON.

That is a version report. It is not an ingestion framework.

## Status of the future system

| Component                          | Phase 0 state                           |
| ---------------------------------- | --------------------------------------- |
| Unified ingestion                  | Not built                               |
| DAG orchestration                  | Not built                               |
| Incremental execution              | Not built                               |
| Deterministic validation framework | Not built. Legacy audit script remains. |
| ML anomaly detection               | Not built                               |
| Temporal joins and features        | Not built                               |
| DuckDB and Parquet storage         | Libraries installed. No storage code.   |
| Lineage system                     | Not built. A hash file exists.          |
| Benchmarks and experiments         | Directories empty                       |
| Dashboard and API                  | Directories empty                       |
