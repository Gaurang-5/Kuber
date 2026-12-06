"""Adapter surface. Network refresh is not part of this interface."""

from __future__ import annotations

from pathlib import Path


class ParseFailure(ValueError):
    """The local file could not be normalized."""


class SourceAdapter:
    name = "base"

    def parse(self, path: Path) -> list[dict[str, object]]:
        raise NotImplementedError
