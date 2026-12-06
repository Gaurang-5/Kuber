# KUBER project specification

Status: Phase 0 only. This document separates what runs today from what the pivot is allowed to become later. Nothing in the "Planned" section is implemented.

## Name

KUBER, in this repository, means a financial data-engineering platform. The directory `third_party/ucronia/` contains an unrelated MIT program whose local notes also use the word Kuber. That program is not this platform. See `docs/THIRD_PARTY_NOTICES.md`.

## Purpose of the pivot

The legacy tree is a US market data pipeline plus a historical quantile lookup and an unfinished text extractor. The pivot keeps that work and aims, later, at a platform that can ingest those series under explicit versions, check them, and build temporal features without mixing vintages.

## Implemented now

- Parsers for Shiller, Kenneth French, FRED WTI / DGS10 / VIX, GPR, housing starts, FDIC closings, and Tiingo ETF prices. Code: `scripts/`, indexed by symlinks under `legacy/collection/`.
- A daily response table and a type-7 quantile baseline with an optional interval widening. Code: `legacy/estimation/`. Artifacts: local `data/processed/baseline_model.json` and `release_model.json` (gitignored).
- A Ministral extraction prompt, schema, and runtime. No checkpoint is in the tree, and no reviewed labels exist. Code: `legacy/language/`.
- Local ingestion: content-addressed copies, a SQLite registry, and `python -m kuber`. It reads `data/raw` and does not rewrite it. See `docs/development/PHASE_1_REPORT.md`.
- Unit tests, including the Phase 0 layout checks in `tests/test_phase0_layout.py` and `tests/ingestion/`.
- A second virtual environment, `.venv-kuber`, with NumPy, Pandas, scikit-learn, DuckDB, PyArrow, and Pytest. Creating it did not modify `.venv`.

## Explicitly not implemented

- A downloader or a scheduler. Phase 1 only reads files that are already on disk.
- A DAG runner, a scheduler, or dependency-aware incremental execution.
- A new validation framework. `scripts/audit_data.py` and `scripts/validate_drafts.py` remain the legacy checks.
- ML anomaly detection. The histogram-gradient script is a saved comparison, not a deployed detector, and its weights were not stored.
- Temporal joins or a feature store. The response table is one hand-written join.
- DuckDB or Parquet storage. The libraries are installed so later work can use them. No code calls them.
- Artifact versioning or a lineage database. Phase 0 recorded SHA-256 hashes. That is a document, not a lineage system.
- An API and an interactive dashboard. `kuber/api/` and `dashboard/` contain only README placeholders.
- Any rebuild of `scenario_response_daily.csv` from the FRED files currently on disk.

## Data rule

`data/raw/` and `data/processed/` stay local and gitignored. They include vendor files whose terms do not belong in git. Model JSON and the response table used by the baseline are in the same ignored tree. A local recovery copy is in `.phase0-snapshot/` (also ignored).

## Environments

| Environment   | Python | Role                                                       |
| ------------- | ------ | ---------------------------------------------------------- |
| `.venv`       | 3.14.3 | Original. `xlrd==2.0.2`, `openpyxl==3.1.5`. Left in place. |
| `.venv-kuber` | 3.14.3 | New. Scientific stack. See `requirements-kuber.txt`.       |

Install the new environment without touching the old one:

```sh
python3.14 -m venv .venv-kuber
.venv-kuber/bin/python -m pip install -r requirements-kuber.txt
```

`pyproject.toml` lists the direct libraries. `requirements-kuber.txt` is the freeze that was actually installed on 6 Dec 2026 (IST), including transitive pins. Python 3.14 was selected because wheels for NumPy 2.5.5, Pandas 3.1.2, scikit-learn 1.9.1, DuckDB 2.0.1, and PyArrow 26.0.1 installed and imported on this machine. Python 3.12 is also installed and was not required.
