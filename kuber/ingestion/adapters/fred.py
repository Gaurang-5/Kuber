"""FRED daily series. One adapter, one series id per dataset."""

from __future__ import annotations

from pathlib import Path

from kuber.ingestion.adapters.base import ParseFailure, SourceAdapter
from kuber.ingestion.legacy_bridge import import_legacy


class FredAdapter(SourceAdapter):
    name = "fred"

    def __init__(self, series_id: str) -> None:
        self.series_id = series_id

    def parse(self, path: Path) -> list[dict[str, object]]:
        # build_dataset.parse_fred reads a CSV. It does not write processed output.
        try:
            rows = import_legacy("build_dataset").parse_fred(path, self.series_id)
        except (OSError, UnicodeError, ValueError) as exc:
            raise ParseFailure(str(exc)) from exc
        return rows
