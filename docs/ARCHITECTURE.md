# Architecture

Phase 0 recorded the legacy system. Phase 1 adds local ingestion under `kuber/ingestion/` and `data/platform/`. The second diagram's other boxes are still not built. See `docs/development/PHASE_1_ARCHITECTURE.md`.

## A. Preserved system

```mermaid
flowchart TD
  subgraph localData [Local gitignored data]
    ETF[Tiingo ETF CSV]
    FRED[FRED WTI DGS10 VIX]
    RESP[scenario_response_daily.csv]
    BASE[baseline_model.json]
    REL[release_model.json]
  end
  COL[scripts collection parsers]
  EST[scripts estimation]
  LLM[scripts language runtime]
  SRV[Ministral server not running here]
  ETF --> COL
  FRED --> COL
  COL --> EST
  EST --> RESP
  RESP --> BASE
  BASE --> REL
  LLM --> SRV
  LLM --> BASE
  UCR[third_party/ucronia]
  UCR -.->|no import| EST
```

`legacy/*` symlinks point at `scripts/`. They do not change this graph.

Shiller, French, GPR, housing, and FDIC are parsed into `data/processed/` and are not read by the quantile fit. Gold, high-yield OAS, the broad dollar, and USREC are named in collector code and are absent as files.

The default runtime loads `baseline_model.json`. `release_model.json` adds interval widening and is what `scripts/package_service_ui.py` writes into a zip under the baseline filename. Those two entry points are not the same interval.

## B. Proposed target

Every box below is planned. None of it has code beyond a README.

```mermaid
flowchart LR
  subgraph planned [Not built]
    ING[kuber/ingestion]
    ORCH[kuber/orchestration]
    QUAL[kuber/quality]
    ML[kuber/ml]
    TEMP[kuber/temporal]
    STORE[kuber/storage DuckDB Parquet]
    LIN[kuber/lineage]
    API[kuber/api]
    DASH[dashboard]
  end
  ING --> ORCH
  ORCH --> QUAL
  QUAL --> STORE
  STORE --> TEMP
  TEMP --> ML
  STORE --> LIN
  API --> DASH
  LIN --> DASH
```

## C. Migration boundary

```mermaid
flowchart TD
  subgraph keep [Preserved and callable]
    SCR[scripts/*.py implementations]
    SYM[legacy symlinks]
    TESTS[tests including phase 0 layout]
    VENV[.venv unchanged]
  end
  subgraph parked [Separated, not the platform]
    TP[third_party/ucronia]
    ARCH[archive local only]
    DEPLOY[deploy Ministral container config]
  end
  subgraph later [Empty scaffold]
    NEW[kuber dashboard pipelines config artifacts experiments benchmarks]
  end
  SYM --> SCR
  TESTS --> SCR
  NEW -.->|must not replace until a phase says so| SCR
  TP -.-> SCR
```

Rules for later phases:

- Call the legacy modules. Do not fork a second copy of the parsers.
- Do not rebuild `scenario_response_daily.csv` from the FRED files now on disk. Their hashes do not match the 1 Nov 2026 quality report. The original FRED bytes are not in the snapshot.
- Do not import `third_party/ucronia` from `kuber/`.
- Do not commit `data/raw`, `data/processed`, `.env`, `archive/generated`, or `.phase0-snapshot`.
