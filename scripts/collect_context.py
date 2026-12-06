"""Collect market and economic context on each source's own calendar."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import openpyxl
import xlrd

if __package__:
    from .build_dataset import parse_fred
else:
    from build_dataset import parse_fred

ROOT = Path(__file__).resolve().parents[1]
FRED_SERIES = {
    "BAMLH0A0HYM2": ("ICE BofA US High Yield Index Option-Adjusted Spread", "percent", "daily"),
    "DTWEXBGS": ("Nominal Broad U.S. Dollar Index", "index January 2006=100", "daily"),
    "USREC": ("NBER-based U.S. recession indicator", "0 expansion or 1 recession", "monthly"),
}
SOURCES = {
    "gpr": ("https://www.matteoiacoviello.com/gpr_files/data_gpr_export.xls", "gpr_export.xls"),
    "housing": ("https://www.census.gov/construction/nrc/xls/starts_cust.xlsx", "census_housing_starts.xlsx"),
    "fdic": ("https://www.fdic.gov/bank-failures/download-data.csv", "fdic_failed_banks.csv"),
    "gold": ("https://api.spdrgoldshares.com/api/v1/historical-archive?product=gld&exchange=NYSE&lang=en",
             "spdr_gld_archive.xlsx"),
    **{key: (f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={key}", f"fred_{key}.csv")
       for key in FRED_SERIES},
}


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "mini-project-dataset/0.1 (student research)"})
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read()


def write_csv(path: Path, fields: list[str], rows: list[dict[str, object]]) -> dict[str, object]:
    if not rows:
        raise ValueError(f"No rows for {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    dates = [str(row[fields[0]]) for row in rows]
    if dates != sorted(dates):
        raise ValueError(f"Dates are not ordered: {path.name}")
    return {"path": f"data/processed/{path.name}", "rows": len(rows), "first": dates[0], "last": dates[-1]}


def parse_gpr(path: Path) -> list[dict[str, object]]:
    book = xlrd.open_workbook(path)
    sheet = book.sheet_by_index(0)
    headers = [str(value).strip() for value in sheet.row_values(0)]
    columns = {name: headers.index(name) for name in ("GPR", "GPRT", "GPRA", "GPRH", "GPRHT", "GPRHA")}
    if sheet.cell_value(1, 0) != 1 or sheet.cell_value(2, 0) != 32:
        raise ValueError("GPR January/February 1900 serials changed")
    result = []
    for index in range(1, sheet.nrows):
        year, month = 1900 + (index - 1) // 12, (index - 1) % 12 + 1
        # Excel's January and February 1900 serials are ambiguous in xlrd.
        if index > 2:
            observed = xlrd.xldate.xldate_as_tuple(sheet.cell_value(index, 0), book.datemode)
            if observed[:2] != (year, month):
                raise ValueError(f"GPR date mismatch at row {index}")
        values = sheet.row_values(index)
        row: dict[str, object] = {"month": f"{year:04d}-{month:02d}"}
        for source, output in (("GPRH", "gpr_historical"), ("GPRHT", "gpr_historical_threats"),
                               ("GPRHA", "gpr_historical_acts"), ("GPR", "gpr_modern"),
                               ("GPRT", "gpr_modern_threats"), ("GPRA", "gpr_modern_acts")):
            value = values[columns[source]]
            row[output] = value if isinstance(value, (int, float)) else ""
        result.append(row)
    if result[0]["month"] != "1900-01" or result[0]["gpr_historical"] == "":
        raise ValueError("GPR historical series does not begin in January 1900")
    return result


def parse_housing(path: Path) -> list[dict[str, object]]:
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    names = (("Not Seasonally Adjusted", "starts_nsa_thousands"),
             ("Seasonally Adjusted", "starts_sa_annual_rate_thousands"))
    by_month: dict[str, dict[str, object]] = {}
    for sheet_name, field in names:
        sheet = book[sheet_name]
        for values in sheet.iter_rows(min_row=7, values_only=True):
            month, amount = values[:2]
            if not isinstance(month, datetime):
                continue
            key = month.strftime("%Y-%m")
            row = by_month.setdefault(key, {"month": key})
            row[field] = amount if isinstance(amount, (int, float)) else ""
    result = [by_month[month] for month in sorted(by_month)]
    if not result or result[0]["month"] != "1959-01":
        raise ValueError("Housing starts do not begin in January 1959")
    return result


def parse_fdic(path: Path) -> list[dict[str, object]]:
    with path.open(newline="", encoding="cp1252") as handle:
        reader = csv.DictReader(handle)
        rows = [{key.strip().replace("\xa0", ""): value.strip() for key, value in row.items()}
                for row in reader]
    required = {"Bank Name", "City", "State", "Cert", "Acquiring Institution", "Closing Date", "Fund"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError("FDIC columns changed")
    result = []
    for row in rows:
        day = datetime.strptime(row["Closing Date"], "%d-%b-%y").date()
        # The failed-bank list starts in 2000; this also guards 2-digit-year parsing.
        if day.year < 2000:
            raise ValueError(f"Unexpected FDIC year for {row['Bank Name']}")
        result.append({"closing_date": day.isoformat(), "bank_name": row["Bank Name"],
                       "city": row["City"], "state": row["State"], "fdic_cert": row["Cert"],
                       "acquiring_institution": row["Acquiring Institution"], "fund": row["Fund"]})
    result.sort(key=lambda row: (row["closing_date"], row["fdic_cert"]))
    if len({(row["closing_date"], row["fdic_cert"]) for row in result}) != len(result):
        raise ValueError("Duplicate FDIC closing date and certificate")
    return result


def parse_gold(path: Path) -> list[dict]:
    """Read the US-listed GLD share close. The workbook marks some dates as US Holiday."""
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        values = iter(book["US GLD Historical Archive"].values)
        header = next(values)
        day_col, price_col = header.index("Date"), header.index("Closing Price")
        rows = []
        for row in values:
            stamp, price = row[day_col], row[price_col]
            if stamp is None and not any(cell is not None for cell in row):
                continue
            day = stamp.date() if isinstance(stamp, datetime) else datetime.strptime(stamp, "%d-%b-%Y").date()
            rows.append({"date": day.isoformat(), "value": "" if price in (None, "", "US Holiday") else price})
        return rows
    finally:
        book.close()


def factor_stats(series: str, rows: list[dict]) -> dict:
    observed = []
    previous = None
    for row in rows:
        day = date.fromisoformat(row["date"])
        if day.isoformat() != row["date"] or (previous is not None and day <= previous):
            raise ValueError(f"Invalid date order or duplicate date in {series}: {day}")
        if series == "USREC" and day.day != 1:
            raise ValueError(f"Expected monthly USREC observation at month start: {day}")
        previous = day
        if row["value"] == "":
            continue
        value = float(row["value"])
        if (not math.isfinite(value) or (series == "USREC" and value not in (0, 1))
                or (series in ("gold", "DTWEXBGS") and value <= 0)):
            raise ValueError(f"Invalid {series} observation at {day}: {value}")
        observed.append(row["date"])
    if not observed:
        raise ValueError(f"No nonmissing observations in {series}")
    return {"observed_rows": len(observed), "missing_rows": len(rows) - len(observed),
            "first_observed": observed[0], "last_observed": observed[-1]}


def collect(offline: bool, root: Path = ROOT) -> dict:
    cache, processed = root / "data/raw", root / "data/processed"
    cache.mkdir(parents=True, exist_ok=True)
    processed.mkdir(parents=True, exist_ok=True)
    # Publish only after every source parses; a network error or an HTML error
    # page must not replace a usable offline cache.
    with TemporaryDirectory(dir=root / "data") as temp:
        stage = Path(temp)
        raw = cache if offline else stage / "raw"
        raw.mkdir(exist_ok=True)
        raw_sources = {}
        for key, (url, filename) in SOURCES.items():
            path = raw / filename
            if not offline:
                path.write_bytes(fetch(url))
            if not path.is_file():
                raise FileNotFoundError(f"Missing cached source {path}. Run collect_context.py online first.")
            raw_sources[key] = {"url": url, "path": f"data/raw/{filename}",
                                "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        outputs = {}
        for key, filename, parse in (
            ("gpr", "gpr_monthly_1900_present.csv", parse_gpr),
            ("housing", "housing_starts_monthly_1959_present.csv", parse_housing),
            ("fdic", "fdic_failed_banks_2000_present.csv", parse_fdic),
        ):
            rows = parse(raw / SOURCES[key][1])
            outputs[key] = write_csv(stage / filename, list(rows[0]), rows)
        for key in (*FRED_SERIES, "gold"):
            path = raw / SOURCES[key][1]
            if key == "gold":
                rows = parse_gold(path)
                filename = "gold_daily.csv"
                source = "SPDR Gold Shares historical archive"
                instrument, units, frequency = "GLD closing price", "USD per share", "daily"
            else:
                rows = parse_fred(path, key)
                filename = f"fred_{key}.csv"
                source = f"FRED {key}"
                instrument, units, frequency = FRED_SERIES[key]
            stats = factor_stats(key, rows)
            outputs[key] = {**write_csv(stage / filename, ["date", "value"], rows), **stats,
                            "source": source, "instrument": instrument, "units": units, "frequency": frequency}
        manifest = {
            "built_at_utc": datetime.now(timezone.utc).isoformat(), "raw_sources": raw_sources, "outputs": outputs,
            "notes": ["GPRH is the three-newspaper historical index; GPR is the modern ten-newspaper index.",
                      "Housing starts are observation-month values, not release-date-aligned daily features.",
                      "FDIC closing dates are not first-public-announcement timestamps.",
                      "USREC is a retrospective monthly recession indicator. Dates are observation months.",
                      "Gold uses the published GLD share close in USD. Holidays remain blank.",
                      "Each context series retains its own dates and missing values."],
        }
        manifest_file = stage / "context_manifest.json"
        manifest_file.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        if not offline:
            for path in raw.iterdir():
                path.replace(cache / path.name)
        for path in stage.glob("*.csv"):
            path.replace(processed / path.name)
        manifest_file.replace(processed / manifest_file.name)
        return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Parse existing data/raw files without network access")
    args = parser.parse_args()
    print(json.dumps(collect(args.offline)["outputs"], indent=2))


if __name__ == "__main__":
    main()
