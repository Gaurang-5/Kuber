"""Local Tiingo price JSON. Does not call the network or write data/processed.

The row checks follow the observation loop in scripts/collect_etfs.py download_prices.
That function also downloads and overwrites raw files, so it is not called.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from kuber.ingestion.adapters.base import ParseFailure, SourceAdapter

START = date(1999, 1, 1)


class TiingoPriceAdapter(SourceAdapter):
    name = "tiingo"

    def __init__(self, ticker: str) -> None:
        self.ticker = ticker

    def parse(self, path: Path) -> list[dict[str, object]]:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ParseFailure(str(exc)) from exc
        if not isinstance(payload, list) or not payload:
            raise ParseFailure(f"{self.ticker} price file is not a non-empty list")
        seen: set[str] = set()
        rows: list[dict[str, object]] = []
        for item in payload:
            if not isinstance(item, dict):
                raise ParseFailure(f"malformed observation for {self.ticker}")
            try:
                day = date.fromisoformat(str(item["date"])[:10]).isoformat()
            except (KeyError, TypeError, ValueError) as exc:
                raise ParseFailure(f"bad date for {self.ticker}") from exc
            if day in seen or day < START.isoformat():
                raise ParseFailure(f"duplicate or out-of-range date for {self.ticker}: {day}")
            seen.add(day)
            for required in ("close", "adjClose", "volume"):
                if item.get(required) is None:
                    raise ParseFailure(f"missing {required} for {self.ticker} on {day}")
            rows.append({
                "date": day,
                "ticker": self.ticker,
                "close": item["close"],
                "adj_close": item["adjClose"],
                "volume": item["volume"],
                "adj_volume": "" if item.get("adjVolume") is None else item.get("adjVolume"),
                "div_cash": "" if item.get("divCash") is None else item.get("divCash"),
                "split_factor": "" if item.get("splitFactor") is None else item.get("splitFactor"),
            })
        rows.sort(key=lambda row: str(row["date"]))
        return rows
