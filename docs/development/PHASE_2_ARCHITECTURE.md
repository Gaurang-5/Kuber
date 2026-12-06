# Phase 2 architecture

The scheduler calls task functions and stores their bytes with the Phase 1 content store. It does not replace that store.

## Components

```mermaid
flowchart LR
  CLI[python -m kuber pipeline]
  DEMO[pipelines/financial_demo.py]
  GRAPH[TaskGraph]
  PLAN[planner.plan]
  ENG[Engine.run]
  CACHE[cache.lookup]
  HIST[orchestration.sqlite]
  STORE[ContentStore]
  REG[Registry versions]
  CLI --> ENG
  DEMO --> ENG
  ENG --> GRAPH
  ENG --> PLAN
  PLAN --> REG
  ENG --> CACHE
  CACHE --> HIST
  CACHE --> STORE
  ENG --> STORE
  ENG --> HIST
```

`data/raw` and `data/processed` are not writers' targets. New summaries go to `data/platform/objects/`, which stays gitignored.

## Classes

```mermaid
classDiagram
  class PipelineDefinition
  class TaskDefinition
  class TaskGraph {
    topological_order()
    find_cycle()
    descendants()
  }
  class Engine {
    make_plan()
    run()
  }
  class History
  class ContentStore
  PipelineDefinition --> TaskDefinition
  Engine --> TaskGraph
  Engine --> History
  Engine --> ContentStore
```

## Financial demo

```mermaid
flowchart TD
  etf_returns["etf_returns pinned SPY"]
  macro_changes["macro_changes pinned WTI DGS10 VIX"]
  financial_report["financial_report"]
  french_factors["french_factors pinned French market"]
  legacy_response_check["legacy_response_check hash only"]
  etf_returns --> financial_report
  macro_changes --> financial_report
```

`french_factors` and `legacy_response_check` have no edges into the report. A FRED pin change does not change their fingerprints.

## Scheduler sequence

```mermaid
sequenceDiagram
  participant Engine
  participant Registry
  participant Task
  participant Store
  participant History
  Engine->>Registry: latest version once per dataset
  loop topological order
    Engine->>Engine: fingerprint with upstream hashes
    Engine->>History: cache lookup
    alt verified hit
      Engine->>History: status CACHED
    else miss
      Engine->>Task: function
      Engine->>Store: put_bytes then verify
      Engine->>History: cache row and SUCCESS
    end
  end
```

If the process stops after `put_bytes` and before the cache row, the next run is a miss. `put_bytes` links the same digest and does not add a second file, then the success row is written.

## Task states

`PENDING` is the state before the loop reaches a task. The recorded states are `SUCCESS`, `CACHED`, `FAILED`, and `BLOCKED`. `RUNNING` is the pipeline row written at the start. A row left `running` is not a success. Dry-run does not write that row.

## Cache and invalidation

A downstream fingerprint contains the direct upstream output hashes, not the grandparent dataset hash. If an upstream task reruns and emits the same bytes, the downstream fingerprint matches and the cache can hit. If the upstream bytes change, the downstream fingerprint changes and the task runs. Tasks with no shared ancestor are not in that fingerprint, so they stay reusable.

Conservative report from the graph: descendants of a changed task are potentially affected. The run then shows which of those actually executed.

## Failure

Policy name: `continue_independent`. A failed task is not cached. Dependents become `BLOCKED` and their functions are not called. Tasks that do not depend on the failure still run.

## Not in this diagram

Quality checks, anomaly models, calendar joins, DuckDB, and a UI. `kuber/quality/` is still a placeholder.
