# Sanitized export verification

Verified on 6 December 2026 with Python 3.14.5. All declared dependencies installed in an isolated environment; `pip check` passed. The original development environment and private datasets were not used.

| Configuration | Discovered | Passed | Skipped | Failed/errors |
| --- | ---: | ---: | ---: | ---: |
| Declared dependencies | 75 | 68 | 7 | 0 |
| Declared dependencies plus ipywidgets 8.1.9 and nbformat 5.11.1 | 75 | 74 | 1 | 0 |

The 11 ingestion and 10 orchestration tests pass in both configurations. The six optional widget tests pass with widget dependencies. The remaining skip is the explicitly opt-in private historical baseline integration test. Enabling it without the private model was separately checked and fails with the expected missing-model assertion.

Packaging tests now use the existing synthetic model. They verify checksums, model payload, notebook structure, and rejection of modified runtime or executable notebook cells. No numerical correctness assertion was removed. Diagnostic error text printed by the negative extraction test is expected test output, not a suite failure.

The security gate checks the export inventory and content, retained engine equivalence, path portability, excluded artifacts, and third-party removals before pushing. See `SANITIZATION.md` for scope and limits. GitHub fresh-clone and remote-ref verification are recorded in the maintainer's external publication report after the foundation is pushed; they are not claimed by these pre-publication results.
