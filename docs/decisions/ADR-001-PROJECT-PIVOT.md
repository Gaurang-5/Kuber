# ADR-001: Pivot the repository toward a data platform without replacing the baseline

Date: 6 Dec 2026 (IST)  
Status: accepted for Phase 0 only

## Context

The checkout on `main` is a market-data pipeline, a historical quantile baseline, and an unvalidated text extractor. An audit on 6 Dec 2026 showed the baseline reproduces from `scenario_response_daily.csv`, that several collected series never enter that model, and that FRED files on disk are a later vintage than the files hashed when the response table was built. `ucronia-main/` was an untracked third-party tree. `outputs/` mixed DGX bundles with an unrelated DSA assignment and a 1.2 GB image.

The desired later system is a data platform: ingestion, orchestration, quality checks, anomaly detection, temporal features, DuckDB/Parquet, lineage, and a dashboard. Building those engines in the same step as the move would hide whether the baseline still runs.

## Decision

1. Keep executable legacy modules in `scripts/`. Index them with symlinks under `legacy/collection`, `legacy/estimation`, and `legacy/language`.
2. Move Ucronia to `third_party/ucronia`. Do not call it first-party KUBER. Do not commit its `.env`, `bin/`, or `obj/`.
3. Move generated and unrelated outputs to `archive/`, gitignored except for README markers.
4. Add empty directories for the future packages. READMEs state that nothing there is implemented.
5. Add `.venv-kuber` beside `.venv`. Do not rebuild or delete `.venv`.
6. Do not regenerate the response table or the model JSON from the current FRED files.
7. Record hashes and the FRED mismatch. Leave the datasets local.

## Consequences

- Existing imports and the DGX packager keep working, which the unit tests cover.
- The directory tree shows the pivot without pretending the engines exist.
- A clone of this branch does not contain the market data or the fitted JSON. Reproduction of the numbers requires the local ignored tree or `.phase0-snapshot/`.
- The FRED files that produced the 1 Nov 2026 response table are not recoverable. Only their SHA-256 values remain, inside `scenario_response_quality.json`.

## Not decided here

Storage format, orchestrator design, and whether text extraction stays in the product. Those wait for a later ADR.
