# Phase 1 report

Branch: `kuber/data-platform`  
Base: `ad86fc3`  
Date: 6 Dec 2026 (IST)

Phase 1 adds local ingestion, a content-addressed store, and a SQLite registry. It does not add a scheduler, an anomaly model, a temporal join, a warehouse, a frontend, or an API.

## Reused code

| Legacy function                         | Role in Phase 1                                              |
| --------------------------------------- | ------------------------------------------------------------ |
| `build_dataset.parse_fred`              | Normalize FRED CSV, including a negative WTI print           |
| `build_dataset.parse_shiller`           | Monthly rows. Drops the last workbook month, as before       |
| `build_dataset.parse_french_factors`    | Decimal daily market factors, Saturdays included             |
| `build_dataset.parse_french_industries` | Decimal industry returns                                     |
| `collect_context.parse_gpr`             | Historical and modern GPR columns kept separate              |
| `collect_context.parse_housing`         | Monthly starts                                               |
| `collect_context.parse_fdic`            | Closing-date events                                          |
| `collect_context.parse_gold`            | Only if `data/raw/spdr_gld_archive.xlsx` exists. It does not |

Not called, because they write `data/raw` or `data/processed`: `build_dataset.main`, `collect_context.collect`, `collect_etfs.download_prices`, `collect_etfs.coverage`, `audit_data.main`, `build_model_tables.main`, `evaluate_baseline.main`, `calibrate_release_model.main`.

The Tiingo adapter copies the per-row checks from `download_prices` and reads the JSON already on disk.

## New code

| Piece              | Algorithm                                                                                                                                       |
| ------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `ContentStore`     | Streaming SHA-256, staging file, `os.link` so an existing object is never replaced                                                              |
| `Registry`         | SQLite definitions, versions, and runs. A repeat with the same raw hash, normalized hash, and transformation id does not insert another version |
| `IngestionManager` | Discover, store, parse, validate columns, store CSV, publish or record failure                                                                  |
| `legacy_integrity` | Compare processed files with `scenario_response_quality.json` without registering missing historical hashes                                     |
| CLI                | `ingest`, `datasets`, `verify`, `legacy-integrity`                                                                                              |

Libraries used by the new path: the standard library (`hashlib`, `sqlite3`, `csv`, `json`) and, through the legacy parsers, `xlrd` and `openpyxl`. NumPy, Pandas, scikit-learn, DuckDB, and PyArrow stay installed from Phase 0 and are not called.

## Tests

| Suite                            | Discovered | Passed | Failed | Skipped |
| -------------------------------- | ---------: | -----: | -----: | ------: |
| Legacy, including Phase 0 layout |         54 |     48 |      0 |       6 |
| Phase 1 `tests/ingestion`        |         11 |     11 |      0 |       0 |
| Combined `discover -s tests`     |         65 |     59 |      0 |       6 |

Details: `PHASE_1_TEST_REPORT.md`.

## Experiments

Measured on this machine. Numbers are from `artifacts/phase1/`, not from a plan.

| Run                           | Result                                                                                                          |
| ----------------------------- | --------------------------------------------------------------------------------------------------------------- |
| A initial                     | 15 ingested, 4 unavailable, 0 failed, 30 objects, 15 versions, 23,947,404 bytes, 1.471 s                        |
| B repeat                      | 0 new objects, 0 new versions, parsing ran again, 1.208 s                                                       |
| C temp file                   | version 1 then version 2, first hash unchanged, repository file not used                                        |
| D bad file and flipped object | failed with no version; corruption detected                                                                     |
| E legacy                      | response table matches `3d31123e…`; three FRED inputs are historical references whose bytes are not recoverable |

Guarded legacy hashes were identical before and after. Narrative: `PHASE_1_EXPERIMENTS.md`.

## Limitations

- No download and no scheduler. A missing file stays missing.
- A repeat still parses. Only the write of a duplicate blob is skipped.
- Publication and retrieval times are unknown on every version.
- Normalized GPR and housing numbers are the strings produced from the legacy float values. They are not a second rounding policy.
- The platform store is a full extra copy of the raw files plus CSV. It is gitignored.
- The 1 Nov 2026 FRED bytes cannot be fetched from the registry, because they were never here.

## Technical debt

- `Registry.describe` opens a second SQLite connection while the first is still open. It is correct for this size and is not a pool.
- The Tiingo checks are a second copy of the loop in `collect_etfs.py`, because calling that function would download and overwrite raw files.
- Object corruption is detected and not repaired.
- DuckDB and PyArrow are unused. Leaving them unused is intentional.

## Phase 2

Not started. A scheduler could call `ingest` and then re-check the untouched response-table hash. That boundary is `PHASE_2_READINESS.md`.

PHASE 1: GO — READY FOR PHASE 2
