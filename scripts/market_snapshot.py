"""Read the last available observation for each terminal channel from local CSVs."""

from __future__ import annotations

import argparse
import calendar
import csv
import json
import math
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed"


@dataclass(frozen=True)
class Series:
    filename: str
    source: str
    series: str
    units: str
    value_column: str = "value"
    frequency: str = "daily"
    ticker: str | None = None


def fred(series_id: str, units: str) -> Series:
    return Series(f"fred_{series_id}.csv", "FRED", series_id, units)


CHANNELS = {
    "spy": Series("etf_prices_daily_1999_present.csv", "Tiingo", "SPY", "USD per share",
                  value_column="close", ticker="SPY"),
    "gold": Series("gold_daily.csv", "", "", ""),  # Use the collector's instrument and units.
    "wti_oil": fred("DCOILWTICO", "USD per barrel"),
    "treasury_10y": fred("DGS10", "percent"),
    "vix": fred("VIXCLS", "index points"),
    "high_yield_spread": fred("BAMLH0A0HYM2", "percentage points"),
    "broad_usd": fred("DTWEXBGS", "index, January 2006 = 100"),
    "gpr": Series("gpr_monthly_1900_present.csv", "Caldara and Iacoviello", "GPR",
                  "index points", value_column="gpr_modern", frequency="monthly"),
}


def read_latest(path: Path, series: Series, cutoff: date) -> tuple[str, date, float] | None:
    monthly = series.frequency == "monthly"
    period_column = "month" if monthly else "date"
    latest = None
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {period_column, series.value_column}
        if series.ticker:
            required.add("ticker")
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("Unexpected CSV columns")
        for row in reader:
            if series.ticker and row["ticker"] != series.ticker:
                continue
            period = row[period_column]
            if monthly:
                start = date.fromisoformat(f"{period}-01")
                end = start.replace(day=calendar.monthrange(start.year, start.month)[1])
            else:
                end = date.fromisoformat(period)
            if end > cutoff or (latest and end < latest[1]):
                continue
            raw = row[series.value_column]
            if raw is None or raw.strip().upper() in {"", ".", "NA", "N/A", "NULL"}:
                continue
            value = float(raw)
            if math.isfinite(value):
                latest = (period, end, value)
    return latest


def get_latest_market_snapshot(processed_dir: Path = PROCESSED, *, as_of: date | None = None) -> dict:
    """Return eight independent observations through the given date (UTC today by default).

    Observation dates refer to the current cached vintage. Historical cutoffs do
    not reconstruct what had been published at that time. A monthly observation
    retains its YYYY-MM label and is eligible once its month ends.
    """
    cutoff = as_of or datetime.now(timezone.utc).date()
    directory = Path(processed_dir)
    channels = {}
    for key, series in CHANNELS.items():
        channel = {"source": series.source, "series": series.series, "units": series.units,
                   "frequency": series.frequency, "value": None, "observation_date": None,
                   "age_days": None, "status": "no_observations"}
        channels[key] = channel
        try:
            point = read_latest(directory / series.filename, series, cutoff)
        except FileNotFoundError:
            channel["status"] = "missing_file"
            continue
        except (ValueError, TypeError, csv.Error):
            channel["status"] = "invalid_file"
            continue
        if key == "gold":
            try:
                metadata = json.loads((directory / "context_manifest.json").read_text())["outputs"]["gold"]
                source, instrument, units = (metadata[field] for field in ("source", "instrument", "units"))
                if not all(isinstance(field, str) and field.strip() for field in (source, instrument, units)):
                    raise ValueError("Missing gold provenance")
                channel.update(source=source, series=instrument, units=units)
            except (FileNotFoundError, KeyError, ValueError, TypeError):
                channel["status"] = "missing_metadata"
                continue
        if point:
            period, end, value = point
            channel.update(value=value, observation_date=period,
                           age_days=(cutoff - end).days, status="available")
    return {"as_of": cutoff.isoformat(), "channels": channels}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed-dir", type=Path, default=PROCESSED)
    parser.add_argument("--as-of", type=date.fromisoformat, help="Latest observation date (YYYY-MM-DD)")
    args = parser.parse_args()
    print(json.dumps(get_latest_market_snapshot(args.processed_dir, as_of=args.as_of), indent=2,
                     allow_nan=False))
