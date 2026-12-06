"""Extract, clarify, confirm, and run the existing historical baseline.

Python standard library only. No training and no market-data downloads.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from evaluate_baseline import category
from market_snapshot import get_latest_market_snapshot
from scenario_extraction import ALLOWED_TICKERS, OUTPUT_SCHEMA, SYSTEM_PROMPT, normalize_record

REQUIRED = (
    "oil_change_percent", "treasury_10y_change_basis_points",
    "time_horizon_trading_days", "affected_sectors",
)
QUESTIONS = {
    "oil_change_percent": "What WTI price change (%) should be assumed? Enter 0 only for no change.",
    "treasury_10y_change_basis_points": "What US 10-year Treasury yield change (basis points) should be assumed?",
    "time_horizon_trading_days": "How many trading days should the analysis cover: 1, 5, or 20?",
    "affected_sectors": "Which US ETF targets should be analyzed? Choose SPY, XLF, XLE, XLK, XLV, XLY.",
}
LIMITATIONS = [
    "Historical conditional return quantiles, not causal effects or calibrated forecasts.",
    "Return windows include the shock day; these are not pre-event predictions.",
    "Only oil/yield bins, ETF targets, and horizon enter the calculation. Event type and countries are context only.",
    "Different shock magnitudes within a bin receive the same estimate; extreme scenarios are not extrapolated.",
    "The repository reports SPY 1-day test error worse than predicting zero return; this integration does not improve that baseline.",
]
CALIBRATED_LIMITATIONS = [
    "The displayed range is an empirical 80% historical band, expanded using 2019-2022 validation data.",
    "Overlapping return windows and changing market regimes prevent a guaranteed 80% future coverage rate.",
    "The median is unchanged; it did not beat a zero-return benchmark for every ETF and horizon in 2023 onward testing.",
]


def api(base_url: str, path: str, payload: dict | None = None) -> dict:
    request = Request(base_url.rstrip("/") + path, headers={"Content-Type": "application/json"},
                      data=None if payload is None else json.dumps(payload, allow_nan=False).encode())
    try:
        with urlopen(request, timeout=180) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"Model server HTTP {exc.code}: {exc.read().decode(errors='replace')[:2000]}") from exc


def missing_inputs(record: dict) -> list[str]:
    return [key for key in REQUIRED if record[key] is None or record[key] == []]


def validate_inputs(record: dict) -> dict:
    record = normalize_record(record)
    # The baseline excludes nonpositive WTI prices. A <= -100% shock is outside it.
    oil = record["oil_change_percent"]
    if oil is not None and oil <= -100:
        raise ValueError("Oil change must exceed -100% for this positive-price baseline")
    record["missing_assumptions"] = missing_inputs(record)
    return record


def postprocess_record(text: str, raw: dict) -> dict:
    """Keep country candidates only with a literal name/alias in the input text.

    This checks textual support, not geopolitical identity or interpretation.
    It never introduces a country that the model did not return.
    """
    record = validate_inputs(raw)
    evidence = {}
    associations = []
    for candidate in record["countries"]:
        compact = candidate.replace(".", "").strip().casefold()
        if compact in ("us", "usa", "united states", "united states of america"):
            canonical = "US"
            # Uppercase acronyms avoid treating the English pronoun 'us' as a country.
            match = re.search(r"(?<!\w)(?:USA|US|U\.S\.A\.|U\.S\.)(?!\w)", text)
            if match is None:
                match = re.search(r"\bUnited States(?: of America)?\b", text, re.I)
        else:
            canonical = candidate.strip()
            match = re.search(r"(?<!\w)" + re.escape(canonical) + r"(?!\w)", text, re.I) if canonical else None
        if match:
            evidence[canonical] = {"quote": match.group(), "start": match.start(), "end": match.end()}
        else:
            associations.append({"model_country": candidate,
                                 "reason": "No explicit country name or supported alias found in scenario text"})
    record["countries"] = sorted(evidence)
    sources = {key: "model_extracted_unconfirmed" for key in record}
    sources["countries"] = "model_candidates_with_text_evidence_unconfirmed"
    sources["missing_assumptions"] = "computed_from_required_inputs"
    return {"extracted": record, "effective_inputs": dict(record),
            "country_evidence": evidence, "unverified_country_associations": associations,
            "input_sources": sources}


def extract(text: str, base_url: str) -> dict:
    if not text.strip():
        raise ValueError("Provide a nonempty scenario")
    models = api(base_url, "/v1/models")
    model = next((m["id"] for m in models.get("data", []) if "Ministral-3-14B" in m["id"]), None)
    if model is None:
        raise ValueError("Expected the Ministral 3 14B server")
    settings = {"model": model, "messages": [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": text},
    ], "response_format": {"type": "json_object", "schema": OUTPUT_SCHEMA},
        "temperature": 0, "seed": 20261128, "max_tokens": 512}
    response = api(base_url, "/v1/chat/completions", settings)
    result = {"scenario_text": text, "request": settings, "api_response": response,
              "extraction_validation": "Full schema requires live evaluation; prior diagnostics covered two numeric fields only."}
    # Preserve the raw response even when schema validation fails.
    try:
        choice = response["choices"][0]
        if choice.get("finish_reason") != "stop":
            raise ValueError(f"Incomplete response: {choice.get('finish_reason')}")
        result.update(postprocess_record(text, json.loads(choice["message"]["content"])))
        record = result["extracted"]
        result.update(confirmed=False, status="needs_clarification" if missing_inputs(record) else "needs_confirmation")
        result["clarification_questions"] = {key: QUESTIONS[key] for key in missing_inputs(record)}
    except (ValueError, KeyError, IndexError, TypeError, OverflowError) as exc:
        result.update(status="invalid_extraction", error=str(exc), confirmed=False)
    return result


def parse_answer(key: str, answer: str) -> Any:
    if key == "affected_sectors":
        tickers = sorted(set(answer.upper().replace(",", " ").split()))
        if not tickers or not set(tickers) <= set(ALLOWED_TICKERS):
            raise ValueError("Enter one or more supported ETF symbols")
        return tickers
    if key == "time_horizon_trading_days":
        if answer.strip() not in ("1", "5", "20"):
            raise ValueError("Enter 1, 5, or 20 trading days")
        return int(answer)
    number = float(answer)
    if not math.isfinite(number):
        raise ValueError("Enter a finite number")
    if key == "oil_change_percent" and number <= -100:
        raise ValueError("This baseline requires an oil change greater than -100%")
    return number


def clarify_and_confirm(result: dict, ask=input) -> dict:
    if result["status"] == "invalid_extraction":
        return result
    record = dict(result["effective_inputs"])
    for key in missing_inputs(record):
        while True:
            answer = ask(QUESTIONS[key] + " (blank cancels): ").strip()
            if not answer:
                result.update(status="needs_clarification", confirmed=False, effective_inputs=validate_inputs(record))
                result["clarification_questions"] = {k: QUESTIONS[k] for k in missing_inputs(record)}
                return result
            try:
                record[key] = parse_answer(key, answer)
                result["input_sources"][key] = "user_supplied_assumption"
                result["effective_inputs"] = validate_inputs(record)
                break
            except ValueError as exc:
                print(exc)
    result["effective_inputs"] = validate_inputs(record)
    result["clarification_questions"] = {}
    print("Review these inputs against your intended scenario:")
    print(json.dumps(result["effective_inputs"], indent=2))
    answer = ask("Are all inputs correct? Type yes to calculate historical ranges; anything else stops: ")
    result["confirmed"] = answer.strip().lower() == "yes"
    result["status"] = "confirmed" if result["confirmed"] else "needs_confirmation"
    return result


def simulate(record: dict, model: dict, *, confirmed: bool = False) -> dict:
    record = validate_inputs(record)
    if missing_inputs(record):
        return {"status": "needs_clarification", "questions": {key: QUESTIONS[key] for key in missing_inputs(record)}}
    if not confirmed:
        return {"status": "needs_confirmation"}
    if model.get("bin_edges") != {"oil_percent": [-3, -1, 1, 3], "yield_basis_points": [-5, 5]}:
        raise ValueError("Baseline bin edges do not match the runtime")
    minimum = model["minimum_bin_rows"]
    if type(minimum) is not int or minimum < 1:
        raise ValueError("Invalid minimum training count")
    group_name = category(record["oil_change_percent"], record["treasury_10y_change_basis_points"])
    horizon = record["time_horizon_trading_days"]
    calibration = model.get("release_calibration")
    if calibration is not None:
        if (calibration.get("target_coverage") != 0.8 or
                not isinstance(calibration.get("parameters"), list)):
            raise ValueError("Invalid release calibration")
    estimates = []
    for ticker in record["affected_sectors"]:
        conditional = [g for g in model["groups"] if (g["ticker"], g["horizon"], g["bin"]) == (ticker, horizon, group_name)]
        if len(conditional) > 1:
            raise ValueError("Duplicate baseline group")
        stats = conditional[0] if conditional else None
        if stats is not None and (type(stats["n"]) is not int or stats["n"] < 1):
            raise ValueError("Invalid baseline group count")
        fallback = stats is None or stats["n"] < minimum
        if fallback:
            matches = [g for g in model["fallback_groups"] if (g["ticker"], g["horizon"]) == (ticker, horizon)]
            if len(matches) != 1:
                raise ValueError(f"Missing or duplicated fallback for {ticker}/{horizon}")
            stats = matches[0]
        values = [stats[k] for k in ("p10", "median", "p90")]
        if (type(stats["n"]) is not int or stats["n"] < 1 or
                any(type(v) not in (int, float) or not math.isfinite(v) for v in values) or
                values != sorted(values)):
            raise ValueError("Invalid baseline quantiles or training count")
        expansion = 0.0
        if calibration is not None:
            matches = [item for item in calibration["parameters"]
                       if (item.get("ticker"), item.get("horizon")) == (ticker, horizon)]
            if len(matches) != 1:
                raise ValueError(f"Missing or duplicated calibration for {ticker}/{horizon}")
            expansion = matches[0].get("interval_expansion")
            if type(expansion) not in (int, float) or not math.isfinite(expansion) or expansion < 0:
                raise ValueError(f"Invalid calibration for {ticker}/{horizon}")
        estimates.append({"ticker": ticker, "horizon_trading_days": horizon,
                          "training_rows_used": stats["n"], "used_unconditional_fallback": fallback,
                          "fallback_reason": "Conditional group absent or below minimum training count" if fallback else None,
                          "return_percent": {"p10": (stats["p10"] - expansion) * 100,
                                             "median": stats["median"] * 100,
                                             "p90": (stats["p90"] + expansion) * 100},
                          "range_calibration_expansion_percent": expansion * 100})
    return {"status": "historical_baseline_complete", "input_bin": group_name,
            "baseline_fitted_at_utc": model.get("fitted_at_utc"),
            "range_target_coverage": 0.8 if calibration is not None else None,
            "estimates": estimates, "limitations": LIMITATIONS + (CALIBRATED_LIMITATIONS if calibration is not None else [])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--model", type=Path, default=Path(__file__).resolve().parents[1] / "data/processed/baseline_model.json")
    parser.add_argument("--output-dir", type=Path, default=Path.home() / "scenario-results")
    parser.add_argument("--market-data-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data/processed",
                        help="Directory containing the latest processed market observations")
    parser.add_argument("--interactive", action="store_true", help="Ask for missing inputs and explicit confirmation")
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    output = args.output_dir / ("scenario-flow-" + stamp)
    output.mkdir(parents=True, exist_ok=False)
    result = {"status": "started", "scenario_text": args.scenario, "confirmed": False}
    try:
        result["market_snapshot"] = get_latest_market_snapshot(args.market_data_dir)
        result.update(extract(args.scenario, args.base_url))
        (output / "extraction.json").write_text(json.dumps(result, indent=2, allow_nan=False))
        print(json.dumps({key: value for key, value in result.items() if key not in ("request", "api_response")}, indent=2))
        if args.interactive:
            clarify_and_confirm(result)
        if result.get("confirmed"):
            model_bytes = args.model.read_bytes()
            result["baseline_sha256"] = hashlib.sha256(model_bytes).hexdigest()
            result["simulation"] = simulate(result["effective_inputs"], json.loads(model_bytes), confirmed=True)
            result["status"] = result["simulation"]["status"]
            print(json.dumps(result["simulation"], indent=2))
    except (EOFError, KeyboardInterrupt):
        result.update(status="cancelled", confirmed=False)
    except Exception as exc:
        result.update(status="error", error=str(exc))
        print("Could not complete:", exc)
    finally:
        (output / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False))
        print("Saved run to", output, flush=True)
    if result["status"] in ("error", "invalid_extraction"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
