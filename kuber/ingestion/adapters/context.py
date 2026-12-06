"""GPR, housing starts, and FDIC closings. Each parser is the legacy function."""

from __future__ import annotations

from pathlib import Path

from kuber.ingestion.adapters.base import ParseFailure, SourceAdapter
from kuber.ingestion.legacy_bridge import import_legacy


class ContextAdapter(SourceAdapter):
    name = "context"

    def __init__(self, kind: str) -> None:
        if kind not in {"gpr", "housing", "fdic", "gold"}:
            raise ValueError(kind)
        self.kind = kind

    def parse(self, path: Path) -> list[dict[str, object]]:
        module = import_legacy("collect_context")
        function = {
            "gpr": module.parse_gpr,
            "housing": module.parse_housing,
            "fdic": module.parse_fdic,
            "gold": module.parse_gold,
        }[self.kind]
        try:
            return function(path)
        except (OSError, ValueError, KeyError) as exc:
            raise ParseFailure(str(exc)) from exc
