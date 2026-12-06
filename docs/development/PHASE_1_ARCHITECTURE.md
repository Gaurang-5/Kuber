# Phase 1 architecture

Phase 1 is a local ingestion path. It is not a scheduler, a warehouse, or an API.

## What runs

```mermaid
flowchart LR
  RAW[data/raw local files]
  ADAPT[source adapters]
  LEG[scripts parsers]
  STORE[data/platform/objects]
  REG[registry.sqlite]
  CLI[python -m kuber]
  RAW --> ADAPT
  ADAPT --> LEG
  ADAPT --> STORE
  ADAPT --> REG
  CLI --> ADAPT
```

`data/raw` and `data/processed` are read. They are not rewritten. Copies of raw bytes and normalized CSV live under `data/platform/`, which is gitignored because those copies include the local market files.

## Class diagram

```mermaid
classDiagram
  class DatasetDefinition {
    dataset_id
    schema
    source
    transformation_id
  }
  class SchemaSpec {
    schema_version
    frequency
    columns
  }
  class SourceAdapter {
    parse(path)
  }
  class ContentStore {
    put_file()
    put_bytes()
    get()
  }
  class Registry {
    publish()
    record_unsuccessful()
  }
  class IngestionManager {
    ingest()
  }
  DatasetDefinition --> SchemaSpec
  IngestionManager --> SourceAdapter
  IngestionManager --> ContentStore
  IngestionManager --> Registry
  FredAdapter --|> SourceAdapter
  TiingoPriceAdapter --|> SourceAdapter
  ShillerAdapter --|> SourceAdapter
  FrenchAdapter --|> SourceAdapter
  ContextAdapter --|> SourceAdapter
```

## Ingestion sequence

```mermaid
sequenceDiagram
  participant CLI
  participant Manager
  participant Disk as data/raw
  participant Store as object store
  participant Parser as legacy parser
  participant Registry
  CLI->>Manager: ingest(dataset_id)
  Manager->>Disk: resolve relative path
  alt file missing
    Manager->>Registry: run status unavailable
  else file present
    Manager->>Store: stream bytes, link by SHA-256
    Manager->>Parser: parse(path)
    alt parse or schema fails
      Manager->>Registry: run status failed, no version
    else rows valid
      Manager->>Store: store canonical CSV
      Manager->>Registry: version if content and transformation are new
    end
  end
```

## Registry tables

`definitions` holds the contract: id, schema version, frequency, units, source path, parser version, transformation id. Publication and retrieval columns stay null.

`versions` holds one row per distinct `(dataset_id, raw_hash, normalized_hash, transformation_id)`. `version_number` increases only when that tuple is new. `publication_time` and `retrieval_time` are null.

`runs` holds every attempt, including repeats that do not create a version, and failed parses. A failed run can keep `raw_hash` and still have a null `version_id`.

## Version lifecycle

1. Definition is registered when the manager starts. That is not a dataset version.
2. A successful parse publishes version `v1` the first time.
3. The same bytes and the same transformation id publish nothing new. A new run row is still written. Parsing still runs.
4. Different bytes publish `v2`. `v1` stays addressable by its hash.
5. Unavailable sources never get a version.

## Content address

```text
digest = SHA-256 of the exact bytes
path   = data/platform/objects/<digest[0:2]>/<digest>
```

The writer streams into `staging/*.partial`, fsyncs, then `os.link`s onto the final name. `link` does not replace an existing object. If the name exists, the stored bytes are hashed again and must equal the name. A mismatch raises corruption and leaves the bad file in place for inspection. Staging files are deleted in `finally`, and `cleanup_incomplete` removes leftovers.

Raw bytes and normalized CSV are separate objects. The same byte string is stored once even if two dataset ids point at it. Dataset id and content hash are different fields.

## Errors

| Situation                               | Stored raw           | Published version | Status                 |
| --------------------------------------- | -------------------- | ----------------- | ---------------------- |
| Path escapes the project root           | no                   | no                | failed                 |
| Relative path has no file               | no                   | no                | unavailable            |
| Parser or column check fails            | yes                  | no                | failed                 |
| Object bytes do not match the file name | no new write over it | no                | failed or verify error |
| Success                                 | yes                  | yes, or reuse     | success                |

## Complexity

Hashing and copying a file are linear in its size. A repeat still parses, so CPU follows the parser, while disk does not grow when the hashes already exist. Registry lookups are indexed by dataset id and version number. The object directory has one file per distinct blob, so space is the sum of unique raw and normalized payloads, not the sum of runs.

## Relationship to a future scheduler

A later DAG could call `IngestionManager.ingest` as one task and refuse to start a downstream task until `status == success`. Phase 1 does not order tasks, skip work based on a graph, or retry on a clock. `kuber/orchestration/` is still a placeholder.
