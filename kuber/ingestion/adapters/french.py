"""Kenneth French daily zip files. Returns stay decimal fractions."""

from __future__ import annotations

from pathlib import Path

from kuber.ingestion.adapters.base import ParseFailure, SourceAdapter
from kuber.ingestion.legacy_bridge import import_legacy


class FrenchAdapter(SourceAdapter):
    name = "french"

    def __init__(self, kind: str) -> None:
        if kind not in {"market", "industries"}:
            raise ValueError(kind)
        self.kind = kind

    def parse(self, path: Path) -> list[dict[str, object]]:
        module = import_legacy("build_dataset")
        function = module.parse_french_factors if self.kind == "market" else module.parse_french_industries
        try:
            return function(path)
        except (OSError, ValueError, KeyError) as exc:
            raise ParseFailure(str(exc)) from exc
