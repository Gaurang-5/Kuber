# Development roadmap

Phase 0, Phase 1, and Phase 2 are done. Later phases are not started. A box is done only when this file says so.

## Phase 0 — done on this branch

Preserve the legacy tree, record the baseline, separate third-party and unrelated files, and add empty package directories plus a second Python environment.

Done means the checks in `docs/development/PHASE_0_REPORT.md`. It does not mean a data platform.

## Phase 1 — done on this branch

Local ingestion, immutable blobs, and a SQLite registry. Recorded in `docs/development/PHASE_1_REPORT.md`. The items below were the recommended scope; the implementation followed that boundary and did not add a scheduler.

Original recommendation:

- Register the local files already hashed in `docs/development/dataset-hashes.json` as named dataset versions.
- Treat `scenario_response_daily.csv` plus `scenario_response_quality.json` as the pinned training vintage. Do not regenerate it from current FRED files.
- Wrap the existing parsers behind `kuber/ingestion` functions that call `scripts/`, without a new download path.
- Keep `tests/test_phase0_layout.py` and the quantile recompute as a regression check.

Out of scope for that phase: a scheduler, anomaly models, Parquet conversion of the full history, a dashboard, and any language-model training.

## Later phases — not scheduled and not designed in code

| Idea                     | Depends on                                              | Not the same as                                                  |
| ------------------------ | ------------------------------------------------------- | ---------------------------------------------------------------- |
| Incremental execution    | A real version manifest from Phase 1                    | The current one-shot scripts                                     |
| Deterministic validation | The legacy audit checks, extended                       | Claiming `audit_data.py` is already that system                  |
| Anomaly detection        | A declared scikit-learn model that is saved             | `evaluate_numerical_candidates.py`, whose weights were discarded |
| Temporal features        | Lags built beside the response table, not instead of it | The same-day oil column, which is not a lag                      |
| DuckDB / Parquet         | An explicit storage decision after the version manifest | The installed `duckdb` package by itself                         |
| Lineage                  | Hashes plus a writer                                    | The Phase 0 JSON file                                            |
| Dashboard                | An API that reads versions                              | `presentation/progress.html`                                     |

## What must stay true in every phase

- `.venv` remains usable for the legacy tests.
- `Path(__file__).resolve().parents[1]` in `scripts/` remains the repository root, or every caller and the DGX packager change together with a test.
- Financial files stay gitignored.
- Ucronia stays under `third_party/` and is described as upstream MIT code.
