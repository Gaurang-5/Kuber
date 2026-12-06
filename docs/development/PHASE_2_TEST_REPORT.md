# Phase 2 test report

Interpreter: `.venv-kuber` Python 3.14.3  
Date: 6 Dec 2026 (IST)  
Command: `.venv-kuber/bin/python -m unittest discover -s tests`

## Counts

| Suite                                            | Discovered | Passed | Failed | Errors | Skipped |
| ------------------------------------------------ | ---------: | -----: | -----: | -----: | ------: |
| Legacy top-level tests, including Phase 0 layout |         54 |     48 |      0 |      0 |       6 |
| Phase 1 `tests/ingestion`                        |         11 |     11 |      0 |      0 |       0 |
| Phase 2 `tests/orchestration`                    |         10 |     10 |      0 |      0 |       0 |
| Combined discovery                               |         75 |     69 |      0 |      0 |       6 |

The six skips are still the notebook widget tests. `ipywidgets` is not installed. No legacy assertion was removed.

## Phase 2 coverage

Graph: empty, single node, chain, branch, diamond, disconnected nodes, duplicate id, missing dependency, self-cycle `loop → loop`, and `extract → normalize → features → extract`. Ancestor order on a chain is upstream-first from the child. Executable tasks in a diamond are `d` only after `a`, `b`, and `c`.

Fingerprints: two dicts with different insertion order match. Swapping a list does not. A different seed does not. A French pin is unchanged when only the FRED pin changes. A new `transformation_id` changes the hash.

Execution: dry-run leaves the call list empty and writes no objects or run rows. The first real run order is `a`, `b`, `c`. A new process reuses cache. `--force` runs all three again and does not add objects when the bytes match. A task that writes a scratch file and raises does not publish an object. Its child is `BLOCKED` and is not called. The independent task succeeds. One retry then success records `retry_count` 1. Corrupting that output makes the next run `FAILED` with a corrupt-object error. Two FRED fixtures show a new WTI version recomputes that branch and the report, while the VIX branch stays `CACHED`, and version 1 of WTI is still readable. `latest_version` is called once for the pinned dataset.

## Not measured here

The 10,000-node timings are in the experiment file, not in this unit suite. The unit tests do not open the real market files.
