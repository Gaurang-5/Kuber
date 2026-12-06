# Phase 1 experiments

Run: 6 Dec 2026 (IST), `.venv-kuber`, command `.venv-kuber/bin/python -m kuber.ingestion.experiments`.  
Machine-readable copies: `artifacts/phase1/`.  
The run hashes `baseline_model.json`, `release_model.json`, `scenario_response_daily.csv`, and the raw and processed WTI files before and after. The hashes matched. `legacy_files_unchanged` is true.

## A. Initial local ingestion

19 definitions. 15 ingested. 4 unavailable. 0 failed. 30 objects. 15 versions. 23,947,404 bytes stored. 1.471 seconds.

Parsing ran for every success. Unavailable means the path is not a file. No rows were invented for those ids.

| Dataset                                           | Frequency |       Rows | Coverage                 |
| ------------------------------------------------- | --------- | ---------: | ------------------------ |
| fred.wti                                          | daily     |     10,669 | 1986-01-02 .. 2026-11-24 |
| fred.dgs10                                        | daily     |     16,932 | 1962-01-02 .. 2026-11-25 |
| fred.vix                                          | daily     |      9,628 | 1990-01-02 .. 2026-11-26 |
| tiingo.etf.spy, xlf, xle, xlk, xlv, xly           | daily     | 7,000 each | 1999-01-04 .. 2026-10-30 |
| shiller.monthly                                   | monthly   |      1,521 | 1900-01 .. 2026-09       |
| french.market_daily                               | daily     |     26,338 | 1926-07-01 .. 2026-09-30 |
| french.industries_daily                           | daily     |     26,338 | 1926-07-01 .. 2026-09-30 |
| gpr.monthly                                       | monthly   |      1,521 | 1900-01 .. 2026-09       |
| census.housing_starts                             | monthly   |        813 | 1959-01 .. 2026-09       |
| fdic.failed_banks                                 | event     |        578 | 2000-10-13 .. 2026-09-25 |
| fred.hy_oas, fred.broad_usd, fred.usrec, spdr.gld |           |            | unavailable              |

`verify` after this run reported 30 objects and 0 corrupt.

## B. Repeat

Second pass: 1.208 seconds. New objects: 0. New versions: 0. `B_parsed_again` is true. The repeat did not skip parsing. It avoided writing a second copy of each blob and a second version row.

## C. Changed temporary file

A temporary FRED-shaped file, not `data/raw/fred_DCOILWTICO.csv`, was ingested, then one row was appended and ingested again.

| Check                                   | Result |
| --------------------------------------- | ------ |
| First version                           | 1      |
| Second version                          | 2      |
| First hash still readable and unchanged | true   |
| Hashes differ                           | true   |
| Used the repository file                | false  |

## D. Invalid file and a corrupt object

The invalid file used a column named `OTHER` instead of `DCOILWTICO`. Status `failed`. `version_id` is null. The raw bytes were retained.

A stored object was then overwritten in that temporary store. `get` raised corruption. The message named the expected hash `7117fff2d0fd294462b3c802b7cb8753579f23f3946b99cf55f38e873f013f10` and the actual hash `d67e2e944994496c8d8ec76eed0cf9f09679448d584b532bebf941852a37f5ed`.

## E. Legacy integrity

Read-only check of `data/processed`.

| File                                                       | Result                                                                                   |
| ---------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| `scenario_response_daily.csv`                              | matches recorded hash `3d31123ee357a36afca3cf23192f4e7ca42d20a1dcab9d4832594fc43811c78f` |
| `etf_prices_daily_1999_present.csv`                        | matches the hash stored in the 1 Nov 2026 quality report                                 |
| `fred_DCOILWTICO.csv`, `fred_DGS10.csv`, `fred_VIXCLS.csv` | `historical_reference_bytes_unavailable`                                                 |

Those three recorded hashes were not inserted into `data/platform/objects`. The response-table id `legacy.scenario_response_daily` is in the integrity report and is not a platform version. The current raw WTI file, which was ingested as `fred.wti`, is a different byte string from the processed file the quality report hashed on 1 Nov 2026.
