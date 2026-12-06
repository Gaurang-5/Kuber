# Phase 1 test report

Interpreter: `.venv-kuber` Python 3.14.3  
Date: 6 Dec 2026 (IST)

## Commands

```text
.venv-kuber/bin/python -m unittest discover -s tests
.venv-kuber/bin/python -m unittest discover -s tests/ingestion
```

The first command loads the legacy modules and the Phase 1 package. The second is only Phase 1.

## Counts

| Suite                                                     | Discovered | Passed | Failed | Errors | Skipped |
| --------------------------------------------------------- | ---------: | -----: | -----: | -----: | ------: |
| Top-level legacy tests, including the Phase 0 layout test |         54 |     48 |      0 |      0 |       6 |
| `tests/ingestion`                                         |         11 |     11 |      0 |      0 |       0 |
| `discover -s tests` together                              |         65 |     59 |      0 |      0 |       6 |

The six skips are the existing notebook widget tests. `ipywidgets` is not installed. They were skipped before Phase 1 as well. No legacy numerical test was removed or loosened.

## Phase 1 cases

| Test                                           | What it checks                                                                                                                                                                                                      |
| ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Identical bytes, one object                    | Two puts of the same file share a hash. One changed byte is a different hash                                                                                                                                        |
| Corruption and partial files                   | A flipped object fails `get`. A `staging/*.partial` file is deleted and is not an object                                                                                                                            |
| Unsafe paths                                   | `../` and absolute paths are rejected                                                                                                                                                                               |
| Negative WTI, frequency, unknown times, repeat | `-36.98` remains in the normalized CSV. Publication and retrieval stay null. A file mtime in 1990 is not copied into those fields. The second run parses again, adds a run, and does not add a version or an object |
| New version keeps the old hash                 | Version 1 bytes still match after version 2                                                                                                                                                                         |
| Two dataset ids, one blob                      | Same raw hash, different version ids, one stored object                                                                                                                                                             |
| Missing file and bad header                    | Unavailable creates no version. A wrong FRED column fails, keeps the raw hash, and publishes no version                                                                                                             |
| French Saturday                                | `1926-07-10` is kept. That date is a Saturday. The market return is the decimal `0.0011`, not `0.11`                                                                                                                |
| Catalog distinctions                           | Shiller is monthly. SPY is daily. DGS10 is percent. French returns are decimal fractions. GPR historical and modern descriptions differ. Absent ids are still defined                                               |
| Tiingo empty list                              | Parse fails with no network call                                                                                                                                                                                    |
| Legacy hash report                             | A synthetic mismatch is labeled `historical_reference_bytes_unavailable` and is not marked as a platform artifact. The quality file is not rewritten                                                                |

## Not claimed

These tests do not execute the historical quantile fit. That fit is still covered by `tests/test_data_pipeline.py` and `tests/test_scenario_runtime.py` inside the 54-test legacy count.
