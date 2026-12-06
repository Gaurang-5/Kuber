# Fork-based collaborator setup

Open https://github.com/Gaurang-5/Kuber and use GitHub's Fork button. Each contributor clones and pushes to their own fork. No invitation or write access to Gaurang-5/Kuber is required. Replace YOUR_GITHUB_USERNAME with your GitHub username. Forking only the default branch is sufficient.

## Agent 3: temporal

```sh
git clone https://github.com/YOUR_GITHUB_USERNAME/Kuber.git
cd Kuber
git remote add upstream https://github.com/Gaurang-5/Kuber.git
git fetch upstream
git switch -c kuber/temporal upstream/kuber/data-platform
python3.14 -m venv .venv-kuber
. .venv-kuber/bin/activate
python -m pip install -r requirements-kuber.txt
python -m pip install ipywidgets==8.1.9 nbformat==5.11.1
python -m pip check
python -m unittest discover -s tests -v
```

Own `kuber/temporal/`, `tests/temporal/`, temporal benchmarks, and Phase 5 documentation. Scope: temporal joins, revision-aware retrieval, rolling-window algorithms, feature engineering, data leakage prevention, and performance benchmarking.

## Agent 4: storage and lineage

```sh
git clone https://github.com/YOUR_GITHUB_USERNAME/Kuber.git
cd Kuber
git remote add upstream https://github.com/Gaurang-5/Kuber.git
git fetch upstream
git switch -c kuber/storage-lineage upstream/kuber/data-platform
python3.14 -m venv .venv-kuber
. .venv-kuber/bin/activate
python -m pip install -r requirements-kuber.txt
python -m pip install ipywidgets==8.1.9 nbformat==5.11.1
python -m pip check
python -m unittest discover -s tests -v
```

Own `kuber/storage/`, `kuber/lineage/`, their tests and benchmarks, and Phase 6A documentation. Scope: DuckDB analytical storage, Parquet materialization, versioned feature storage, data lineage, BFS/DFS traversal, database design, and storage benchmarks.

## Develop and submit

Work only in assigned modules and corresponding tests, benchmarks, and documentation. Discuss shared contracts or dependency changes with the maintainer before editing them. Add `__init__.py` in new test directories so unittest discovery recurses. Do not modify another agent's worktree.

After implementation, run the commands above, then stage only reviewed owned paths:

```sh
git status --short
git diff --check
git add PATHS_YOU_REVIEWED
git diff --cached
git commit -m "Describe the module change"
# Agent 3:
git push -u origin kuber/temporal
# Agent 4 uses this instead:
# git push -u origin kuber/storage-lineage
```

Open a draft pull request with base repository `Gaurang-5/Kuber`, base branch `kuber/data-platform`, and your fork's assigned branch as the head. With GitHub CLI:

```sh
# Agent 3:
gh pr create --repo Gaurang-5/Kuber --base kuber/data-platform --head YOUR_GITHUB_USERNAME:kuber/temporal --draft
# Agent 4:
# gh pr create --repo Gaurang-5/Kuber --base kuber/data-platform --head YOUR_GITHUB_USERNAME:kuber/storage-lineage --draft
```

Include test results, benchmark input conditions, and known limitations. Wait for passing CI, at least one approval, and resolved review conversations. Do not merge collaborator work yourself. Fork workflow runs may need maintainer approval for first-time contributors.

## Private data and artifacts

Original financial data remains private. Historical November 1 FRED bytes are unavailable. New downloads are new versions, not reconstructions. Use existing synthetic fixtures for portable tests; never invent observations to stand in for missing historical bytes. Acquire real data only under provider terms.

Keep data in ignored `data/raw/`, `data/processed/`, and `data/platform/`, or pass a private external directory to `--platform`:

```sh
python -m kuber --root "$PWD" --platform "$PWD/data/platform" datasets list
python -m kuber --root "$PWD" --platform "$PWD/data/platform" ingest --local --all
python -m kuber --root "$PWD" --platform "$PWD/data/platform" verify
```

The private historical-model test is skipped unless explicitly enabled. Enabling it without the authorized local baseline fails rather than fabricating a model:

```sh
KUBER_PRIVATE_INTEGRATION=1 python -m unittest discover -s tests -p test_scenario_runtime.py -v
```

Normal CI never enables that flag. Optional widget tests require the two additional packages in the setup commands. Phase 2 does not configure shared cloud storage. For reviewed changes returning to the original repository, use `UPSTREAM_INTEGRATION.md`.
