# Collaborator setup

The repository is private. Use a GitHub account with collaborator access.

```sh
git clone --branch kuber/data-platform https://github.com/Gaurang-5/Kuber.git
cd Kuber
# Agent 3:
git switch --track origin/kuber/temporal
# Agent 4 uses this instead:
# git switch --track origin/kuber/storage-lineage
python3.14 -m venv .venv-kuber
. .venv-kuber/bin/activate
python -m pip install -r requirements-kuber.txt
python -m pip check
python -m unittest discover -s tests/ingestion -v
python -m unittest discover -s tests/orchestration -v
python -m unittest discover -s tests -v
```

Run commands from the clone root. Python 3.14 or later is declared. The fixture suite needs no original directory, private data, credentials, Ministral, DGX, or existing virtual environment. Tests create temporary inputs; ingestion and orchestration fixtures are synthetic. Notebook packaging tests use the existing synthetic baseline fixture and preserve their checksum and tamper-rejection assertions.

Six optional widget tests skip without `ipywidgets`. To run them, install `ipywidgets` and `nbformat` in the environment, then repeat discovery. These optional packages are not pinned in the foundation requirements.

## Private-data integration

The historical baseline test is skipped unless explicitly enabled. It fails when enabled without the required model; it never substitutes synthetic observations. Obtain authorized original inputs and build the local historical model through the existing legacy workflow described in `TEAM_SETUP.md`. This workflow cannot reproduce unavailable historical bytes.

```sh
KUBER_PRIVATE_INTEGRATION=1 python -m unittest discover -s tests -p test_scenario_runtime.py -v
```

Original financial data remains private. Historical November 1 FRED bytes are unavailable. New downloads are new dataset versions, not reconstructions. Provider credentials belong in the local environment, never Git. Acquire each dataset only under its provider terms. The export includes no redistributable historical model or market-data bundle.

## Artifact configuration

Use ignored `data/raw/` for acquired inputs, `data/processed/` for private legacy outputs, and `data/platform/` for content-addressed objects and registry state. You may pass an external private directory to `--platform`.

```sh
python -m kuber --root "$PWD" --platform "$PWD/data/platform" datasets list
python -m kuber --root "$PWD" --platform "$PWD/data/platform" ingest --local --all
python -m kuber --root "$PWD" --platform "$PWD/data/platform" verify
```

Ingestion reads local files and records unavailable datasets honestly. Do not upload registry databases or derived financial artifacts. Phase 2 has no shared cloud warehouse configuration.

## Commits and review

Follow `COLLABORATOR_SCOPE.md`. Use your own clone or worktree. Never switch, reset, stash, or edit another agent's working directory. Stage only reviewed owned paths; inspect for secrets and data before pushing.

```sh
git status --short
git diff --check
git add PATHS_YOU_REVIEWED
git diff --cached
git commit -m "Describe the module change"
git push -u origin HEAD
```

Open a draft pull request against `kuber/data-platform` with test results and benchmark conditions. Do not force-push or merge before review. See `UPSTREAM_INTEGRATION.md` for returning reviewed changes to the original repository.
