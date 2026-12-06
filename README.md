# Kuber

Kuber is an intelligent financial data engineering platform. This repository contains its implemented Phase 2 foundation; additional modules are under development in separate branches or local worktrees.

## Implemented

- Unified ingestion through local source adapters.
- Immutable content-addressable storage and dataset versioning.
- A dataset registry with source and version metadata.
- Custom sequential DAG orchestration.
- Incremental execution through dependency fingerprints and cache reuse.
- Cache integrity verification before reuse.

ML-based quality assurance, temporal feature processing, DuckDB analytical storage, Parquet materialization, and lineage traversal are planned or under development. Their implementations are not included in this public foundation. No experimental accuracy or performance claim is made here.

## Start here

Fork this repository and follow [collaborator setup](docs/COLLABORATOR_SETUP.md). Contributions use pull requests targeting `kuber/data-platform`; direct write access is not required. Read [contribution rules](CONTRIBUTING.md) and [module ownership](docs/COLLABORATOR_SCOPE.md).

```sh
python3.14 -m venv .venv-kuber
. .venv-kuber/bin/activate
python -m pip install -r requirements-kuber.txt
python -m pip install ipywidgets==8.1.9 nbformat==5.11.1
python -m pip check
python -m unittest discover -s tests -v
```

Portable tests use synthetic fixtures. The private-data integration test is opt-in and skipped by default. No Tiingo credentials, DGX, Ministral, private model, or original Mac folder is required.

## Data and provenance

Original financial data remains private. Historical November 1 FRED bytes are unavailable. Synthetic fixtures are not reconstructed observations. Do not commit credentials, source datasets, private models, generated archives, or derived financial artifacts.

The sanitized foundation is `68da97999b9899e4e882b85ca73abaedcf87dcdc`, derived from original Phase 2 commit `1919a125ec6045ef3952e032d819404528feb454`. See [sanitization](docs/SANITIZATION.md), [public-release audit](docs/PUBLIC_RELEASE_AUDIT.md), and [upstream integration](docs/UPSTREAM_INTEGRATION.md). Historical phase reports describe the original environment; they are not claims that excluded artifacts are published here.

## Licensing

No first-party open-source licence has been assigned. Public visibility does not grant unrestricted permission to reuse or redistribute the code. GitHub fork and pull-request collaboration is the intended workflow; broader reuse requires permission from the rights holder. See [third-party notices](docs/THIRD_PARTY_NOTICES.md).
