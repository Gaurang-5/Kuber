# Baseline verification

Date: 6 Dec 2026 (IST)  
Interpreter for the recompute: `.venv/bin/python` (CPython 3.14.3)  
Original artifacts were not opened for writing. `build_model_tables.py`, `evaluate_baseline.py`, and `calibrate_release_model.py` were not executed as programs.

## Tests before any move

Command: `.venv/bin/python -m unittest discover -s tests -v`  
Log: `.phase0-snapshot/unittest-before.txt` (local, gitignored)

| Count      | Value |
| ---------- | ----: |
| Discovered |    51 |
| Passed     |    45 |
| Failed     |     0 |
| Errors     |     0 |
| Skipped    |     6 |

The six skips are `ScenarioNotebook` widget tests. `ipywidgets` is not installed in `.venv`. One test prints the fixture text `one ERROR` to stdout. The result line is still success. The process exit code was 0.

## Tests after the layout change

Same command. Log: `.phase0-snapshot/unittest-after.txt`

| Count      | Value |
| ---------- | ----: |
| Discovered |    54 |
| Passed     |    48 |
| Failed     |     0 |
| Errors     |     0 |
| Skipped    |     6 |

The three added tests are in `tests/test_phase0_layout.py` (repository root, symlink targets, empty scaffolds). The previous 45 passes and 6 skips are unchanged.

## Quantile baseline, recomputed in memory

Source of rows: `data/processed/scenario_response_daily.csv` (not rewritten).  
Functions: `evaluate_baseline.category`, `evaluate_baseline.summary`, `calibrate_release_model.higher_quantile`.

| Check                                                          | Result                                                                            |
| -------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| Train rows                                                     | 26,928, matching `baseline_model.json` `training_rows`                            |
| Conditional groups                                             | 270 recomputed, 270 stored, 0 value mismatches above 1e-12, 0 extra stored groups |
| Prediction rows checked                                        | 34,416                                                                            |
| Prediction quantile mismatches                                 | 0                                                                                 |
| Release file equals baseline file except `release_calibration` | yes                                                                               |
| Calibration expansions                                         | 18 parameters, 0 mismatches above 1e-12                                           |
| SPY test, 1-day, median MAE                                    | 0.007206737542029136                                                              |
| SPY test, 1-day, zero-return MAE                               | 0.006540065624865145                                                              |

The median is still worse than predicting zero on that slice. Phase 0 did not change the model to hide that.

`scenario_response_quality.json` `built_at_utc`: `2026-11-01T13:22:19.493101+00:00` (1 Nov 2026, 18:52 IST).  
`manifest.json` `built_at_utc`: `2026-11-28T12:51:06.975162+00:00` (28 Nov 2026, 18:21 IST).

## Dataset hashes

Full inventory, 25 processed files and 16 raw files: `docs/development/dataset-hashes.json`.  
Those are hashes only. The bytes stay in gitignored `data/`.

### Comparison with the 1 Nov 2026 quality report

| File                                | Hash stored when the response table was built                      | Hash of the file on disk now                                       | Match |
| ----------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------ | ----- |
| `etf_prices_daily_1999_present.csv` | `36f76ed18e14a5a57166401e8db26dc4b2b46b0830db2ec362537a708de41fcf` | same                                                               | yes   |
| `scenario_response_daily.csv`       | `3d31123ee357a36afca3cf23192f4e7ca42d20a1dcab9d4832594fc43811c78f` | same                                                               | yes   |
| `fred_DCOILWTICO.csv`               | `524d280843f20968a3e32be64781193a73f75a2b474b5aa4a1a617d7a3f7cc6c` | `1106cd1bb593149fbd6bcfdaf46491bfb92a497aa741cca2c0c40666591f69d7` | no    |
| `fred_DGS10.csv`                    | `c6b40b03fada4bc30610068d5df5e0744061d3ad04a243926fd3db31c86e0437` | `10bc9444ae071b0c642e9d906ca228f79ce986d717fafac91653f3f00073ef9c` | no    |
| `fred_VIXCLS.csv`                   | `275cad7a133b665ba0c9501f48591c855ddbe128af3628a68724e6a2d02d6be7` | `3696649c3bc104a161d159f67f9e94ab7fa418e4a20721afd98eb47ec73a6455` | no    |

The response table and the ETF file are still the files the baseline was fit on. The three FRED files were replaced later. Their 1 Nov bytes are not on disk and are not in `.phase0-snapshot`. Only the old hashes survive, inside `scenario_response_quality.json`.

Phase 0 did not run `build_dataset.py`, `collect_context.py`, or `build_model_tables.py`. A rebuild would train on a different FRED vintage and was refused.

## Model artifacts copied for local recovery

These copies are under `.phase0-snapshot/model-artifacts/` and are gitignored:

- `baseline_model.json`, `release_model.json`
- `baseline_metrics.csv`, `baseline_predictions.csv`
- `scenario_response_daily.csv`
- `numerical_candidate_report.json`, `release_model_report.json`
- `scenario_response_quality.json`, `manifest.json`, `context_manifest.json`, `final_data_audit.json`

The boosting report was not refit. NumPy and scikit-learn are now in `.venv-kuber`, not in `.venv`. Phase 0 did not launch `evaluate_numerical_candidates.py`, because that script writes `numerical_candidate_report.json`.
