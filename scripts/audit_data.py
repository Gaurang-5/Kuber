"""Run final checks across historical, context, response, and draft tables."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import Counter
from datetime import date
from pathlib import Path

from build_model_tables import PROCESSED, TICKERS, load_etfs
from validate_drafts import validate_events, validate_scenarios


ROOT = Path(__file__).resolve().parents[1]
DRAFTS = ROOT / "data" / "drafts"


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def check_months(name: str, first: str) -> dict[str, object]:
    data = rows(PROCESSED / name)
    months = [row["month"] for row in data]
    if not data or months[0] != first or months != sorted(set(months)):
        raise ValueError(f"Invalid month order in {name}")
    for previous, current in zip(months, months[1:]):
        previous_index = int(previous[:4]) * 12 + int(previous[5:7])
        current_index = int(current[:4]) * 12 + int(current[5:7])
        if current_index != previous_index + 1:
            raise ValueError(f"Month gap in {name}: {previous} to {current}")
    return {"rows": len(data), "first": months[0], "last": months[-1]}


def check_date_table(name: str, first: str) -> dict[str, object]:
    data = rows(PROCESSED / name)
    dates = [row["date"] for row in data]
    if not data or dates[0] != first or dates != sorted(set(dates)):
        raise ValueError(f"Invalid dates in {name}")
    for day in dates:
        date.fromisoformat(day)
    return {"rows": len(data), "first": dates[0], "last": dates[-1]}


def check_factor(path: Path, series: str) -> dict[str, object]:
    data = rows(path)
    if not data or set(data[0]) != {"date", "value"}:
        raise ValueError(f"Expected a separate date/value table for {series}")
    previous = None
    missing = 0
    for row in data:
        day = date.fromisoformat(row["date"])
        if day.isoformat() != row["date"] or (previous is not None and day <= previous):
            raise ValueError(f"Invalid or duplicate date in {series}: {row['date']}")
        if series == "USREC" and (day.day != 1 or (previous is not None and
                (day.year - previous.year) * 12 + day.month - previous.month != 1)):
            raise ValueError(f"Invalid monthly USREC calendar at {day}")
        previous = day
        if row["value"] == "":
            missing += 1
            continue
        value = float(row["value"])
        if not math.isfinite(value) or (series == "USREC" and value not in (0, 1)):
            raise ValueError(f"Invalid {series} observation at {day}: {value}")
        if series in ("gold", "DTWEXBGS") and value <= 0:
            raise ValueError(f"Expected a positive {series} observation at {day}")
    if missing == len(data):
        raise ValueError(f"No observed values for {series}")
    return {"rows": len(data), "first": data[0]["date"], "last": data[-1]["date"],
            "observed_rows": len(data) - missing, "missing_rows": missing}


def check_source_stats(metadata: dict, observed: dict, path: Path, root: Path) -> None:
    expected = {"path": str(path.relative_to(root)), **{k: observed[k] for k in ("rows", "first", "last")}}
    for key, value in expected.items():
        if metadata.get(key) != value:
            raise ValueError(f"{path.name} {key} differs from its manifest: {metadata.get(key)!r} vs {value!r}")


def check_fred_cache(raw: Path, path: Path, series: str) -> None:
    # Compare every source date and value, including reported holidays. A lost
    # holiday and an inserted observation can leave overall row counts equal.
    with raw.open(newline="", encoding="utf-8-sig") as handle:
        original = list(csv.DictReader(handle))
    normalized = rows(path)
    if len(original) != len(normalized):
        raise ValueError(f"Raw/processed row count mismatch for {series}")
    for old, new in zip(original, normalized):
        source_value = old[series].strip()
        expected = None if source_value in ("", ".") else float(source_value)
        actual = None if new["value"] == "" else float(new["value"])
        if old["observation_date"] != new["date"] or actual != expected:
            raise ValueError(f"{series} does not preserve source observation at {new['date']}")


def audit_market_factors(root: Path) -> dict:
    processed = root / "data/processed"
    historical = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))
    context = json.loads((processed / "context_manifest.json").read_text(encoding="utf-8"))
    report = {}
    for series in ("DCOILWTICO", "DGS10", "VIXCLS", "BAMLH0A0HYM2", "DTWEXBGS", "USREC", "gold"):
        manifest = historical if series in ("DCOILWTICO", "DGS10", "VIXCLS") else context
        path = processed / ("gold_daily.csv" if series == "gold" else f"fred_{series}.csv")
        summary = check_factor(path, series)
        metadata = manifest["outputs"][series]
        check_source_stats(metadata, summary, path, root)
        if manifest is context and metadata.get("missing_rows") != summary["missing_rows"]:
            raise ValueError(f"Missing row count differs from manifest for {series}")
        source = manifest["raw_sources"][series]
        raw = root / source["path"]
        if not raw.resolve().is_relative_to((root / "data/raw").resolve()):
            raise ValueError(f"Invalid raw cache path for {series}")
        if hashlib.sha256(raw.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError(f"Raw cache checksum differs from manifest for {series}")
        if series != "gold":
            check_fred_cache(raw, path, series)
        report[series] = summary
    return report


def main() -> None:
    report = {"layers": {
        "shiller": check_months("shiller_monthly_1900_present.csv", "1900-01"),
        "french_market": check_date_table("french_market_daily_1926_present.csv", "1926-07-01"),
        "french_industries": check_date_table("french_10_industries_daily_1926_present.csv", "1926-07-01"),
        "gpr": check_months("gpr_monthly_1900_present.csv", "1900-01"),
        "housing": check_months("housing_starts_monthly_1959_present.csv", "1959-01"),
    }}
    market_dates = [row["date"] for row in rows(PROCESSED / "french_market_daily_1926_present.csv")]
    industry_dates = [row["date"] for row in rows(PROCESSED / "french_10_industries_daily_1926_present.csv")]
    if market_dates != industry_dates:
        raise ValueError("French market and industry calendars differ")
    gpr = rows(PROCESSED / "gpr_monthly_1900_present.csv")
    if any(not row["gpr_historical"] for row in gpr):
        raise ValueError("Historical GPR has missing months")
    first_modern = next(row["month"] for row in gpr if row["gpr_modern"])
    if first_modern != "1985-01":
        raise ValueError(f"Modern GPR begins unexpectedly at {first_modern}")
    housing = rows(PROCESSED / "housing_starts_monthly_1959_present.csv")
    if any(not row["starts_nsa_thousands"] or not row["starts_sa_annual_rate_thousands"]
           for row in housing):
        raise ValueError("Housing starts has missing months")
    # Verify each published layer against its own manifest. Their row counts,
    # calendars and coverage dates intentionally differ across sources.
    historical = json.loads((PROCESSED / "manifest.json").read_text(encoding="utf-8"))["outputs"]
    for layer, series, filename in (
        ("shiller", "shiller", "shiller_monthly_1900_present.csv"),
        ("french_market", "french_factors", "french_market_daily_1926_present.csv"),
        ("french_industries", "french_industries", "french_10_industries_daily_1926_present.csv"),
    ):
        check_source_stats(historical[series], report["layers"][layer], PROCESSED / filename, ROOT)
    etfs, calendar = load_etfs()
    etf_manifest = json.loads((PROCESSED / "tiingo_etf_prices_manifest.json").read_text(encoding="utf-8"))
    if calendar[0] < "1999-01-01" or etf_manifest["rows"] != sum(len(items) for items in etfs.values()):
        raise ValueError("Tiingo ETF coverage differs from its 1999+ layer or recorded row count")
    report["layers"]["etfs"] = {"rows": sum(len(items) for items in etfs.values()),
                                   "dates_per_ticker": len(calendar),
                                   "first": calendar[0], "last": calendar[-1]}
    response = rows(PROCESSED / "scenario_response_daily.csv")
    if len(response) != 6 * len(calendar):
        raise ValueError("Response table has an unexpected row count")
    lookup = {(row["shock_date"], row["ticker"]): row for row in response}
    if len(lookup) != len(response):
        raise ValueError("Duplicate response rows")
    if set(ticker for _, ticker in lookup) != set(TICKERS):
        raise ValueError("Missing response ticker")
    for key, row in lookup.items():
        if row["split"] in ("train", "validation", "test"):
            if any(not row[field] for field in ("oil_change_percent", "treasury_10y_change_basis_points",
                                                "return_1d", "return_5d", "return_20d")):
                raise ValueError(f"Model row has missing data: {key}")
        if row["split"] == "train" and row["outcome_end_date_20d"] > "2018-12-31":
            raise ValueError(f"Train outcome crosses boundary: {key}")
        if row["split"] == "validation" and row["outcome_end_date_20d"] > "2022-12-31":
            raise ValueError(f"Validation outcome crosses boundary: {key}")
        for field in ("return_1d", "return_5d", "return_20d"):
            if row[field] and not math.isfinite(float(row[field])):
                raise ValueError(f"Nonfinite outcome: {key}")
    sample_dates = (("SPY", "1999-01-05"), ("SPY", "1999-03-19"),
                    ("XLE", "2025-12-05"))
    checks = []
    positions = {day: index for index, day in enumerate(calendar)}
    for ticker, day in sample_dates:
        index = positions[day]
        expected = float(etfs[ticker][index]["adj_close"]) / float(etfs[ticker][index - 1]["adj_close"]) - 1
        actual = float(lookup[(day, ticker)]["return_1d"])
        if abs(expected - actual) > 1e-12:
            raise ValueError(f"Return mismatch for {ticker} {day}")
        checks.append({"ticker": ticker, "date": day, "return_1d": actual})
    fdic = rows(PROCESSED / "fdic_failed_banks_2000_present.csv")
    if len({(row["closing_date"], row["fdic_cert"]) for row in fdic}) != len(fdic):
        raise ValueError("Duplicate FDIC event")
    scenarios = rows(DRAFTS / "scenario_examples.csv")
    events = rows(DRAFTS / "event_catalog_draft.csv")
    scenario_audit = validate_scenarios(scenarios)
    event_audit = validate_events(events)
    report["response"] = {"rows": len(response), "split_rows": dict(Counter(row["split"] for row in response)),
                          "hand_checked": checks}
    report["fdic"] = {"rows": len(fdic), "first": fdic[0]["closing_date"],
                      "last": fdic[-1]["closing_date"]}
    report["drafts"] = {"scenarios": scenario_audit, "events": event_audit}
    metrics = rows(PROCESSED / "baseline_metrics.csv")
    if len(metrics) != 36 or any(not 0 <= float(row["p10_p90_coverage"]) <= 1 for row in metrics):
        raise ValueError("Invalid baseline metrics")
    report["baseline"] = {"metric_rows": len(metrics), "test_spy": [row for row in metrics
                           if row["split"] == "test" and row["ticker"] == "SPY"]}
    report["market_factors"] = audit_market_factors(ROOT)
    (PROCESSED / "final_data_audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"layers": report["layers"], "response": report["response"],
                      "fdic": report["fdic"], "drafts": report["drafts"],
                      "market_factors": report["market_factors"]}, indent=2))


if __name__ == "__main__":
    main()
