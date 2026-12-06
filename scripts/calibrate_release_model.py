"""Calibrate historical return bands on a later, chronological period.

The 10th and 90th percentile bin estimates target 80% empirical coverage.
This step fits a nonnegative expansion on 2019-2022 data and reports 2023+
performance. It does not alter the median or train on the test period.
"""
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/processed"
TARGET_COVERAGE = 0.80


def higher_quantile(values, proportion):
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil((len(ordered) + 1) * proportion) - 1))
    return ordered[index]


def assess(items, expansion):
    n = len(items)
    return {
        "n": n,
        "median_mae": sum(abs(row["actual"] - row["median"]) for row in items) / n,
        "zero_mae": sum(abs(row["actual"]) for row in items) / n,
        "original_coverage": sum(row["p10"] <= row["actual"] <= row["p90"] for row in items) / n,
        "calibrated_coverage": sum(row["p10"] - expansion <= row["actual"] <= row["p90"] + expansion for row in items) / n,
        "original_mean_width": sum(row["p90"] - row["p10"] for row in items) / n,
        "calibrated_mean_width": sum(row["p90"] - row["p10"] + 2 * expansion for row in items) / n,
    }


def main():
    with (DATA / "baseline_predictions.csv").open(newline="", encoding="utf-8") as handle:
        predictions = list(csv.DictReader(handle))
    groups = defaultdict(lambda: defaultdict(list))
    for row in predictions:
        group = (row["ticker"], int(row["horizon_trading_days"]))
        groups[group][row["split"]].append({
            "actual": float(row["actual_return"]),
            "median": float(row["median"]),
            "p10": float(row["p10"]),
            "p90": float(row["p90"]),
        })
    parameters = []
    results = []
    for (ticker, horizon), parts in sorted(groups.items()):
        validation, test = parts["validation"], parts["test"]
        if len(validation) < 100 or len(test) < 100:
            raise ValueError(f"Insufficient chronological data for {ticker}/{horizon}")
        nonconformity = [max(row["p10"] - row["actual"],
                             row["actual"] - row["p90"], 0) for row in validation]
        expansion = higher_quantile(nonconformity, TARGET_COVERAGE)
        parameters.append({"ticker": ticker, "horizon": horizon,
                           "interval_expansion": expansion,
                           "validation_rows": len(validation)})
        results.append({"ticker": ticker, "horizon": horizon,
                        "validation": assess(validation, expansion),
                        "test": assess(test, expansion)})
    model = json.loads((DATA / "baseline_model.json").read_text(encoding="utf-8"))
    model["release_calibration"] = {
        "method": "Validation-selected additive expansion of historical p10/p90 bands",
        "target_coverage": TARGET_COVERAGE,
        "validation_period": "2019-2022",
        "parameters": parameters,
        "caveat": "Overlapping return windows and regime shifts prevent a finite-sample coverage guarantee. Same-day oil/yield inputs preclude pre-event forecasting.",
    }
    (DATA / "release_model.json").write_text(json.dumps(model, indent=2) + "\n", encoding="utf-8")
    report = {
        "protocol": "Bins fitted on 1999-2018; expansion fitted on 2019-2022; one 2023+ test evaluation",
        "target_coverage": TARGET_COVERAGE,
        "test_groups_at_or_above_target": sum(row["test"]["calibrated_coverage"] >= TARGET_COVERAGE for row in results),
        "test_groups_median_beats_zero": sum(row["test"]["median_mae"] < row["test"]["zero_mae"] for row in results),
        "results": results,
    }
    (DATA / "release_model_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "results"}, indent=2))


if __name__ == "__main__":
    main()
