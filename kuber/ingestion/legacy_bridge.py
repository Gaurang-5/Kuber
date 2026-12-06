"""Import legacy parsers. Calling these functions does not write data/processed."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path


PARSER_VERSION = "kuber-phase1-legacy-1"


def scripts_directory() -> Path:
    return Path(__file__).resolve().parents[2] / "scripts"


def import_legacy(module_name: str):
    scripts = str(scripts_directory())
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    return importlib.import_module(module_name)
