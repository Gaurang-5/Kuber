"""Shiller monthly workbook. Reuses parse_shiller, which drops the last partial month."""

from __future__ import annotations

from pathlib import Path

from kuber.ingestion.adapters.base import ParseFailure, SourceAdapter
from kuber.ingestion.legacy_bridge import import_legacy


class ShillerAdapter(SourceAdapter):
    name = "shiller"

    def parse(self, path: Path) -> list[dict[str, object]]:
        try:
            records, _excluded = import_legacy("build_dataset").parse_shiller(path)
        except (OSError, ValueError) as exc:
            raise ParseFailure(str(exc)) from exc
        return records
