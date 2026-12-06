# KUBER

Portable Phase 2 foundation: local content-addressed ingestion, immutable dataset versions, and a sequential DAG scheduler with verified cache reuse.

This clean-history export derives from original commit `1919a125ec6045ef3952e032d819404528feb454`. The ingestion and orchestration engines are unchanged. It excludes private financial data, vendored Ucronia, third-party datasets and media, deployment material, and generated artifacts. It contains no Agent 1 frontend or Agent 2 ML work.

Start with [collaborator setup](docs/COLLABORATOR_SETUP.md), [ownership](docs/COLLABORATOR_SCOPE.md), [sanitization](docs/SANITIZATION.md), and [upstream integration](docs/UPSTREAM_INTEGRATION.md). Historical phase reports describe the original development environment; use the fresh-clone results for this export.

Original financial data remains private. Historical November 1 FRED bytes are unavailable. Synthetic fixtures are test inputs, not reconstructed observations. No market-data credential, model server, DGX, or original Mac directory is required for fixture tests.
