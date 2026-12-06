"""Financial demo DAG. Reads pinned Phase 1 artifacts and writes new summaries.

It does not modify data/raw, data/processed, or the fitted quantile files.
"""

from __future__ import annotations

import csv
import io
import json
from statistics import fmean

from kuber.ingestion.versions import RECORDED_RESPONSE
from kuber.orchestration.contracts import PipelineDefinition, TaskDefinition, TaskInput, TaskOutput


def _json(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _table(ctx, name: str) -> list[dict[str, str]]:
    text = ctx.read_pin(name).decode("utf-8")
    return list(csv.DictReader(io.StringIO(text)))


def etf_returns(ctx) -> dict[str, bytes]:
    rows = _table(ctx, "spy")
    closes = []
    for row in rows:
        try:
            closes.append(float(row["adj_close"]))
        except (KeyError, TypeError, ValueError):
            continue
    returns = [closes[index] / closes[index - 1] - 1 for index in range(1, len(closes)) if closes[index - 1]]
    payload = {
        "rows": len(rows),
        "start": rows[0]["date"] if rows else None,
        "end": rows[-1]["date"] if rows else None,
        "return_count": len(returns),
        "mean_return": None if not returns else fmean(returns),
        "input_hash": ctx.pins["tiingo.etf.spy"].normalized_hash,
    }
    return {"summary": _json(payload)}


def macro_changes(ctx) -> dict[str, bytes]:
    summary = {}
    for name, field in (("wti", "value"), ("dgs10", "value"), ("vix", "value")):
        rows = _table(ctx, name)
        numeric = []
        for row in rows:
            if str(row.get(field, "")).strip() == "":
                continue
            numeric.append(float(row[field]))
        summary[name] = {
            "rows": len(rows),
            "start": rows[0]["date"] if rows else None,
            "end": rows[-1]["date"] if rows else None,
            "numeric_count": len(numeric),
            "negative_count": sum(value < 0 for value in numeric),
            "input_hash": ctx.pins[{"wti": "fred.wti", "dgs10": "fred.dgs10", "vix": "fred.vix"}[name]].normalized_hash,
        }
    return {"summary": _json(summary)}


def financial_report(ctx) -> dict[str, bytes]:
    etf = json.loads(ctx.read_upstream("etf_returns", "summary"))
    macro = json.loads(ctx.read_upstream("macro_changes", "summary"))
    payload = {
        "etf_rows": etf["rows"],
        "etf_return_count": etf["return_count"],
        "macro_rows": {name: macro[name]["rows"] for name in ("wti", "dgs10", "vix")},
        "wti_negative_count": macro["wti"]["negative_count"],
        "upstream": {
            "etf_returns": ctx.upstream["etf_returns"]["summary"],
            "macro_changes": ctx.upstream["macro_changes"]["summary"],
        },
    }
    return {"summary": _json(payload)}


def french_factors(ctx) -> dict[str, bytes]:
    rows = _table(ctx, "market")
    saturdays = 0
    from datetime import date
    for row in rows:
        day = date.fromisoformat(row["date"])
        if day.weekday() == 5:
            saturdays += 1
    payload = {
        "rows": len(rows),
        "start": rows[0]["date"] if rows else None,
        "end": rows[-1]["date"] if rows else None,
        "saturday_rows": saturdays,
        "input_hash": ctx.pins["french.market_daily"].normalized_hash,
    }
    return {"summary": _json(payload)}


def legacy_response_check(ctx) -> dict[str, bytes]:
    path = ctx.project_root / ctx.parameters["relative_path"]
    if not path.is_file():
        raise FileNotFoundError(str(ctx.parameters["relative_path"]))
    from kuber.ingestion.content_store import sha256_file
    actual = sha256_file(path)
    payload = {"match": actual == ctx.parameters["expected_hash"], "sha256": actual}
    return {"summary": _json(payload)}


def _output() -> tuple[TaskOutput, ...]:
    return (TaskOutput("summary"),)


def financial_demo() -> PipelineDefinition:
    return PipelineDefinition(
        pipeline_id="financial-demo",
        description="Pinned ETF, FRED, and French summaries. The response file is only hashed.",
        tasks=(
            TaskDefinition(
                task_id="etf_returns",
                description="Summarize pinned SPY adjusted returns",
                dependencies=(),
                inputs=(TaskInput("spy", "tiingo.etf.spy"),),
                transformation_id="phase2.etf_return_summary.1",
                parameters={},
                outputs=_output(),
                function=etf_returns,
            ),
            TaskDefinition(
                task_id="macro_changes",
                description="Summarize pinned WTI, DGS10, and VIX",
                dependencies=(),
                inputs=(
                    TaskInput("wti", "fred.wti"),
                    TaskInput("dgs10", "fred.dgs10"),
                    TaskInput("vix", "fred.vix"),
                ),
                transformation_id="phase2.macro_change_summary.1",
                parameters={},
                outputs=_output(),
                function=macro_changes,
            ),
            TaskDefinition(
                task_id="financial_report",
                description="Combine the ETF and macro summaries",
                dependencies=("etf_returns", "macro_changes"),
                inputs=(),
                transformation_id="phase2.financial_report.1",
                parameters={},
                outputs=_output(),
                function=financial_report,
            ),
            TaskDefinition(
                task_id="french_factors",
                description="Summarize pinned French daily market factors",
                dependencies=(),
                inputs=(TaskInput("market", "french.market_daily"),),
                transformation_id="phase2.french_factor_summary.1",
                parameters={},
                outputs=_output(),
                function=french_factors,
            ),
            TaskDefinition(
                task_id="legacy_response_check",
                description="Hash the untouched legacy response table",
                dependencies=(),
                inputs=(),
                transformation_id="phase2.legacy_response_check.1",
                parameters={
                    "relative_path": "data/processed/scenario_response_daily.csv",
                    "expected_hash": RECORDED_RESPONSE,
                },
                outputs=_output(),
                function=legacy_response_check,
            ),
        ),
    )


PIPELINES = {"financial-demo": financial_demo}
