# Migration inventory

Recorded from `git status` on `main` at `7b8eb53` before the branch, then from the moves on `kuber/data-platform`. The pre-move porcelain log is `.phase0-snapshot/git-status-before.txt`.

## Tracked before Phase 0 (28 files)

`.gitignore`, `README.md`, five files under `data/drafts/` and `data/templates/`, seven docs, `notebooks/kaggle_mistral_scenario_extractor.ipynb`, `presentation/progress.html`, `presentation/assets/nyse-trading-floor.jpg`, `requirements.txt`, ten scripts, `tests/test_data_pipeline.py`, `tests/test_scenario_extraction.py`.

Modified and uncommitted on that commit:

- `README.md`
- `scripts/audit_data.py`
- `scripts/collect_context.py`
- `scripts/scenario_extraction.py`

Those edits were kept. They were not reverted.

## Untracked before Phase 0, and where it went

| Path before                                                                                      | Action                                                                     | Path now                 |
| ------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------- | ------------------------ |
| `audit/`                                                                                         | Preserved. Not moved.                                                      | `audit/`                 |
| `data/review/scenario_release_review.csv`                                                        | Preserved in place. Not financial prices.                                  | same                     |
| `deploy/`                                                                                        | Preserved in place. Classified as language-model server config.            | `deploy/`                |
| `docs/DGX_*.md`                                                                                  | Preserved in place.                                                        | `docs/`                  |
| Untracked scripts (`scenario_runtime.py`, `calibrate_release_model.py`, packaging, checks)       | Stay in `scripts/` so imports and `ROOT` keep working. Indexed by symlink. | `scripts/` and `legacy/` |
| Untracked tests                                                                                  | Stay in `tests/`.                                                          | `tests/`                 |
| `ucronia-main/`                                                                                  | Moved. Third-party.                                                        | `third_party/ucronia/`   |
| `outputs/dsa-progress-2026-11-01/`, `outputs/dsa-sheet-comparison-2026-11-01/`                   | Moved. Unrelated. Gitignored.                                              | `archive/unrelated/`     |
| `outputs/dgx-image/`, zips, `scenario-flow/`, `dgx-ministral-14b/`, `service-recovery-20261128/` | Moved. Generated. Gitignored except READMEs.                               | `archive/generated/`     |
| `outputs/`                                                                                       | Left as a pointer README.                                                  | `outputs/README.md`      |
| `.DS_Store` files                                                                                | Not committed.                                                             | gitignored               |

`data/raw/` and `data/processed/` were already gitignored. They were not moved and not regenerated.

## Symlink index

Implementations remain the files in `scripts/`. `legacy/collection`, `legacy/estimation`, and `legacy/language` contain 23 relative symlinks. `tests/test_phase0_layout.py` checks that each target is the matching file under `scripts/` and that `evaluate_baseline.ROOT` is the repository root.

| Group                | Modules                                                                                                                                                                                                                                                                                                                        |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Collection           | `audit_data.py`, `build_dataset.py`, `build_event_drafts.py`, `collect_context.py`, `collect_etfs.py`, `validate_drafts.py`                                                                                                                                                                                                    |
| Estimation           | `build_model_tables.py`, `calibrate_release_model.py`, `evaluate_baseline.py`, `evaluate_numerical_candidates.py`, `market_snapshot.py`                                                                                                                                                                                        |
| Language experiments | `scenario_extraction.py`, `scenario_runtime.py`, `scenario_notebook.py`, `evaluate_release_extraction.py`, `check_full_extraction.py`, `check_notebook_release.py`, `check_two_sessions.py`, `replay_full_extraction.py`, `notebook_integrity.py`, `package_dgx_runtime.py`, `package_notebook_ui.py`, `package_service_ui.py` |

`notebooks/` and `deploy/` stay at the repository root. They belong with the language experiments and were not relocated, because docs and the packager name those paths.

## Why the Python files were not relocated

`scripts/*.py` sets `ROOT` with `Path(__file__).resolve().parents[1]`. A real move into `legacy/<group>/` would make `ROOT` the `legacy/` directory and the data paths would break. The packager also reads bytes from `scripts/<name>.py` and expects that text to be the program the DGX notebook runs. Symlinks keep one copy, preserve the import path, and still show the three groups.

## Local snapshot, taken before the moves

Directory: `.phase0-snapshot/` (gitignored)

| File                                                | Role                                                                                                                                                           |
| --------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `source-and-docs-snapshot.tgz`                      | `scripts/`, `tests/`, `docs/`, `notebooks/`, `deploy/`, `presentation/`, `audit/`, drafts and templates. Excludes `.venv`, raw and processed data, and `.env`. |
| `ucronia-source-snapshot.tgz`                       | Ucronia source without `bin/`, `obj/`, `.env`, or `node_modules`.                                                                                              |
| `outputs-without-image-snapshot.tgz`                | Former `outputs/` without `dgx-image/` and without `node_modules`.                                                                                             |
| `model-artifacts/`                                  | Baseline and release JSON, metrics, predictions, response CSV, quality and manifest JSON.                                                                      |
| `dataset-hashes.json`                               | Same inventory now also stored at `docs/development/dataset-hashes.json`.                                                                                      |
| `snapshot.sha256`                                   | Digests of the three tarballs.                                                                                                                                 |
| `git-status-before.txt`, `tracked-files-before.txt` | Status on `main` before the branch.                                                                                                                            |

The 1.2 GB image tarball was not copied into the snapshot. It was renamed into `archive/generated/dgx-image/` on the same filesystem.

## New empty directories

`kuber/ingestion`, `kuber/orchestration`, `kuber/quality`, `kuber/ml`, `kuber/temporal`, `kuber/storage`, `kuber/lineage`, `kuber/api`, plus `dashboard/`, `pipelines/`, `config/`, `artifacts/`, `experiments/`, `benchmarks/`. Each has a README and no Python. `docs/` and `tests/` already existed and were extended, not replaced.

## Not committed

`.venv`, `.venv-kuber`, `.phase0-snapshot/`, `data/raw/`, `data/processed/`, `third_party/ucronia/.env`, Ucronia `bin/` and `obj/`, `archive/generated/*` except its README, `archive/unrelated/*` except its README, `.DS_Store`.
