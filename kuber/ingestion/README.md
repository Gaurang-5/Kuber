# ingestion

Phase 1 local ingestion. It stores original bytes by SHA-256, parses them with the legacy readers, and registers a normalized version.

It does not download data, schedule a DAG, or write `data/raw` or `data/processed`.
