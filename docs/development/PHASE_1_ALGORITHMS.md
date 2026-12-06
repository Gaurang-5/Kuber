# Phase 1 algorithms

The new algorithms are small. Parsing of the real files is the legacy code.

## Reused parsers

These functions are called. Their `main` and `save_csv` paths are not.

| Function                                | Used for                                                         | Writes `data/processed` when called this way |
| --------------------------------------- | ---------------------------------------------------------------- | -------------------------------------------- |
| `build_dataset.parse_fred`              | WTI, DGS10, VIX, and the three absent FRED ids if a file appears | no                                           |
| `build_dataset.parse_shiller`           | monthly workbook                                                 | no                                           |
| `build_dataset.parse_french_factors`    | daily market zip                                                 | no                                           |
| `build_dataset.parse_french_industries` | daily industry zip                                               | no                                           |
| `collect_context.parse_gpr`             | monthly GPR                                                      | no                                           |
| `collect_context.parse_housing`         | housing starts                                                   | no                                           |
| `collect_context.parse_fdic`            | failed banks                                                     | no                                           |
| `collect_context.parse_gold`            | GLD, only if the file exists                                     | no                                           |

`scripts/collect_etfs.py` `download_prices` downloads and overwrites raw JSON, so it is not called. `TiingoPriceAdapter.parse` repeats that function's per-row checks on a local file. `scripts/audit_data.py` and `scripts/build_model_tables.py` write outputs, so they are not called. The legacy-integrity command only hashes files.

## Content address

```text
SHA-256 over a stream of 1 MiB chunks
object name = hex digest
placement  = objects / digest[:2] / digest
publish    = write staging/*.partial, fsync, os.link
```

`os.link` fails if the destination exists, which is the rule against overwrite. A second put of the same bytes verifies the existing object and deletes the temporary file. Time is O(n) in bytes. Extra space during the write is one temporary copy, then one stored copy per distinct digest.

## Canonical CSV

Rows are checked against the schema's column set. The writer uses a fixed field order and `\n` line endings. That byte string is the normalized artifact. Its hash is independent of the raw file's hash.

## Version identity

A version is the tuple `(dataset_id, raw_hash, normalized_hash, transformation_id)`.

`transformation_id` is `parser_version:adapter:schema_version`. The parser version in this phase is `kuber-phase1-legacy-1`.

If that tuple already exists, `version_number` is reused and `created_new_version` is false. The run row is still inserted. Parsing is not skipped.

## Time fields

| Field                     | Meaning in Phase 1                     |
| ------------------------- | -------------------------------------- |
| Observation date or month | A column inside the normalized table   |
| Publication time          | Always unknown. Not the file mtime     |
| Retrieval time            | Always unknown. Nothing was downloaded |
| Ingestion time            | Clock when the run finished            |

## What is not an algorithm here

No DAG walk, no anomaly score, no join of series onto a calendar, no SQL warehouse, and no quantile refit.
