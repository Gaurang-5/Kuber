# Contributing

Fork Kuber, create your assigned branch from upstream `kuber/data-platform`, and submit a draft pull request back to that branch. See [exact commands](docs/COLLABORATOR_SETUP.md).

Agent 3 owns temporal code, tests, benchmarks and Phase 5 documentation. Agent 4 owns storage and lineage code, tests, benchmarks and Phase 6A documentation. Work only within assigned modules. Coordinate any shared interface change before editing it.

Run `python -m pip check` and `python -m unittest discover -s tests -v` before pushing. Install the declared requirements plus the optional widget packages documented in setup. New functionality must have meaningful fixture tests; keep numerical, integrity, leakage and missing-data assertions intact. Explain benchmark datasets and conditions without claiming unmeasured performance.

Do not commit provider datasets, credentials, environment files, model weights, binaries, generated archives, or private logs. Synthetic fixtures must be labelled and reproducible. Original financial data remains private; historical November 1 FRED bytes are unavailable.

Pull requests require review, resolved conversations and successful portable CI before integration. Do not force-push or delete the integration branch. Maintainers may approve first-time fork workflow runs after inspecting the changes. CI uses `pull_request`, read-only contents permission, no repository secrets, and no privileged fork-code execution.

No first-party open-source licence has been assigned. This contribution workflow does not grant unrestricted reuse rights or introduce a contributor licence agreement. Preserve attribution and dependency notices. Do not add third-party code or assets without verified distribution rights and required notices.
