# Phase 0 report

Date: 6 Dec 2026 (IST)  
Repository: `.`  
Starting commit: `7b8eb53` on `main`  
Branch: `kuber/data-platform`  
Nothing was pushed.

## What changed

Phase 0 preserved the legacy Python entry points, recorded the quantile baseline without rewriting it, and separated third-party and generated trees from the future package layout. No ingestion engine, orchestrator, anomaly model, temporal feature builder, DuckDB store, lineage service, API, or dashboard was written.

`.venv` was not deleted or installed into. A second environment, `.venv-kuber`, was created with Python 3.14.3.

## Files moved or preserved

Preserved in place:

- Every module under `scripts/`. Symlinks under `legacy/collection`, `legacy/estimation`, and `legacy/language` point at them. They were not moved, because `ROOT` is `Path(__file__).resolve().parents[1]` and the DGX packager reads those paths.
- `tests/` (plus `tests/test_phase0_layout.py`).
- `deploy/`, `notebooks/`, `presentation/`, `audit/`, `data/drafts/`, `data/templates/`, `data/review/`.
- Gitignored `data/raw/` and `data/processed/`. Not regenerated.

Moved:

- `ucronia-main/` → `third_party/ucronia/`.
- `outputs/dsa-*` → `archive/unrelated/`.
- DGX image, zips, stale `scenario-flow`, and service screenshots → `archive/generated/`.
- `outputs/README.md` explains the empty directory.

Added, empty of implementation: `kuber/{ingestion,orchestration,quality,ml,temporal,storage,lineage,api}/` and `dashboard/`, `pipelines/`, `config/`, `artifacts/`, `experiments/`, `benchmarks/`. Each README says the component is not implemented.

Local snapshot, created before the moves and gitignored: `.phase0-snapshot/`. It holds source tarballs (no `.env`, no `bin/`, no `obj/`, no market-data bytes in the source tarball), a separate copy of the model JSON and the response CSV, and the pre-move git status. Details are in `MIGRATION_INVENTORY.md`.

## Git

Branch `kuber/data-platform` was created from `main` only after `.phase0-snapshot/` existed and `tar -tzf` showed `scripts/evaluate_baseline.py` inside the source archive.

Working tree after the organization: this branch, with the Phase 0 files ready to commit locally. `main` was not reset. Remote was not updated.

Not staged by policy: `.venv`, `.venv-kuber`, `.phase0-snapshot/`, `data/raw/`, `data/processed/`, `third_party/ucronia/.env`, Ucronia `bin/` and `obj/`, archive binaries, `.DS_Store`.

## Tests

| When                                     | Discovered | Passed | Failed | Errors | Skipped |
| ---------------------------------------- | ---------: | -----: | -----: | -----: | ------: |
| Before moves                             |         51 |     45 |      0 |      0 |       6 |
| After layout and `test_phase0_layout.py` |         54 |     48 |      0 |      0 |       6 |

Command both times: `.venv/bin/python -m unittest discover -s tests`. Exit code 0. The six skips are the widget tests (`ipywidgets` missing). The three new tests passed. No previously passing test failed.

## Numerical baseline

In-memory recompute matched `baseline_model.json` on all 270 groups and matched all 18 interval expansions in `release_model.json`. SPY 1-day test MAE remains 0.007206737542029136 against 0.006540065624865145 for a zero return. Tables and the procedure are in `BASELINE_VERIFICATION.md`.

## Data integrity

`scenario_response_daily.csv` and the ETF file still match the hashes stored in `scenario_response_quality.json` on 1 Nov 2026 (18:52 IST).

These current files do not:

| File                                 | Status                               |
| ------------------------------------ | ------------------------------------ |
| `data/processed/fred_DCOILWTICO.csv` | hash differs from the quality report |
| `data/processed/fred_DGS10.csv`      | hash differs                         |
| `data/processed/fred_VIXCLS.csv`     | hash differs                         |

`manifest.json` is dated 28 Nov 2026 (18:21 IST), after the response table. The FRED bytes from 1 Nov are not recoverable. Phase 0 did not rebuild the training table.

Full hash list: `docs/development/dataset-hashes.json` (25 processed, 16 raw).

## Dependency environment

| Env           | Python | Contents                                                                                                                 |
| ------------- | ------ | ------------------------------------------------------------------------------------------------------------------------ |
| `.venv`       | 3.14.3 | Unchanged. `xlrd==2.0.2`, `openpyxl==3.1.5`.                                                                             |
| `.venv-kuber` | 3.14.3 | New. Imports of NumPy 2.5.5, Pandas 3.1.2, scikit-learn 1.9.1, DuckDB 2.0.1, PyArrow 26.0.1, and Pytest 9.2.0 succeeded. |

Python 3.14 was used because those wheels installed on this Mac. The freeze is `requirements-kuber.txt`. Direct dependencies are also listed in `pyproject.toml`. Install command:

```sh
python3.14 -m venv .venv-kuber
.venv-kuber/bin/python -m pip install -r requirements-kuber.txt
```

DuckDB and PyArrow are installed only. No script opens a database or writes Parquet.

## Remaining blockers

1. The FRED files that were hashed on 1 Nov 2026 are gone. Only the hashes in `scenario_response_quality.json` remain. Rebuilding the response table from the files on disk would be a different dataset.
2. Market data, fitted JSON, and `.phase0-snapshot/` are local and gitignored. A clone cannot recompute the baseline until those files are present.
3. `ipywidgets` is still absent, so six tests skip. Nothing is listening for Ministral extraction. That blocks a live text demo, not a version-manifest patch.

## Recommended Phase 1 scope

A read-only version report under `kuber/ingestion/` that compares on-disk hashes to `scenario_response_quality.json` and refuses to overwrite `data/processed`. No scheduler, no model training, no dashboard. The constraint list is `PHASE_1_READINESS.md`.

## Verification checklist

| Check                                                             | Result                                                            |
| ----------------------------------------------------------------- | ----------------------------------------------------------------- |
| Snapshot exists before the branch and the moves                   | yes                                                               |
| `.venv` still imports `xlrd` 2.0.2 and `openpyxl` 3.1.5           | yes                                                               |
| Baseline groups and expansions match stored JSON                  | yes                                                               |
| Tests did not regress                                             | yes                                                               |
| FRED mismatch written down                                        | yes                                                               |
| Scaffold directories contain no Python                            | yes, covered by `test_phase0_layout.py`                           |
| Future engines marked complete                                    | no                                                                |
| Secrets, `.env`, licensed price files, or the 1.2 GB image staged | no, by gitignore; confirm with `git status` before any later push |

PHASE 0: CONDITIONAL GO — BLOCKERS LISTED
