# Integrating collaborator changes into the original repository

The sanitized repository has a new root commit. Its source is original Phase 2 commit `1919a125ec6045ef3952e032d819404528feb454`, recorded in `SOURCE_COMMIT`. The new foundation hash is the root returned by `git rev-list --max-parents=0 origin/kuber/data-platform`; record that value when reviewing collaborator work. Do not merge unrelated histories or apply the sanitized root commit to the original tree.

Export only reviewed collaborator commits after the sanitized foundation. In a collaborator clone:

```sh
git fetch origin
foundation=$(git rev-list --max-parents=0 origin/kuber/data-platform)
git log --oneline "$foundation"..origin/kuber/temporal
git format-patch --binary --output-directory ../temporal-patches "$foundation"..origin/kuber/temporal
# Use origin/kuber/storage-lineage and a different output directory for Agent 4.
```

The maintainer should review every patch, including shared-file changes and unexpected data. In the original repository, create a separate integration worktree from the intended integration branch. Set ORIGINAL_REPOSITORY, INTEGRATION_WORKTREE and PATCH_DIRECTORY to local paths. Do not run checkout or reset in an agent's active directory.

```sh
git -C "$ORIGINAL_REPOSITORY" worktree add -b codex/integrate-temporal "$INTEGRATION_WORKTREE" kuber/data-platform
git -C "$INTEGRATION_WORKTREE" am --3way "$PATCH_DIRECTORY"/*.patch
```

Apply only reviewed patches, not the root export commit. If conflicts occur, inspect them in that isolated worktree, resolve deliberately, stage the resolution, and run `git am --continue`; use `git am --abort` to abandon the patch application. Do not force-push. Run ingestion, orchestration, the new module tests, and the original repository's applicable integration tests before opening a draft integration PR. Keep the original private data and upstream notices in place. Agent branches remain unmerged until their implementation and tests have been reviewed.

The root-relative patch procedure transfers changes across unrelated histories without rewriting the original repository. A branch containing merge commits needs individual review before format-patch; do not silently omit merge resolutions. For the initial non-merge collaborator workflow, use focused linear commits.
