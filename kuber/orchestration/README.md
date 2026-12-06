# orchestration

Phase 2 sequential DAG engine. It sorts tasks with Kahn's algorithm, fingerprints explicit inputs, and reuses verified blobs from the Phase 1 content store.

It does not run tasks in parallel, and it does not check data quality or fit a model.
