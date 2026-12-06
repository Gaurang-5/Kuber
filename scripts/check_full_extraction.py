"""Six unreviewed full-schema regression cases; no training or simulations."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from scenario_runtime import extract, missing_inputs
from scenario_extraction import SYSTEM_PROMPT, normalize_record, score_record, OUTPUT_FIELDS


def expected(event, countries, targets, oil, rate, horizon):
    value = dict(zip(OUTPUT_FIELDS, (event, countries, targets, oil, rate, horizon, [])))
    value["missing_assumptions"] = missing_inputs(value)
    return value


CASES = [
    ("F001", "WTI oil rises 4 percent and the US 10-year Treasury yield is unchanged. Analyze SPY and XLE over 5 trading days.",
     expected("oil_and_rates", ["US"], ["SPY", "XLE"], 4, 0, 5)),
    ("F002", "A large US bank fails tomorrow.",
     expected("bank_failure", ["US"], [], None, None, None)),
    ("F003", "The Fed cuts its policy rate by 25 basis points. Analyze XLF over 1 trading day.",
     expected("monetary_policy", [], ["XLF"], None, None, 1)),
    ("F004", "WTI falls 6 percent. Analyze XLE over 20 trading days.",
     expected("oil", [], ["XLE"], -6, None, 20)),
    ("F005", "The United States 10-year Treasury yield falls 11 basis points. Analyze SPY over 5 trading days.",
     expected("rates", ["US"], ["SPY"], None, -11, 5)),
    ("F006", "A bank fails in Canada. Analyze XLF over 5 trading days.",
     expected("bank_failure", ["Canada"], ["XLF"], None, None, 5)),
]


def evaluate(result, target):
    """Score raw model fields separately from runtime repairs to missing_assumptions."""
    raw = json.loads(result["api_response"]["choices"][0]["message"]["content"])
    normalize_record(raw)
    return score_record(raw, target), score_record(result["extracted"], target)


def main():
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    output = Path.home() / "scenario-results" / ("full-extraction-" + stamp)
    output.mkdir(parents=True, exist_ok=False)
    (output / "cases.json").write_text(json.dumps(CASES, indent=2))
    (output / "run.json").write_text(json.dumps({
        "status": "UNREVIEWED-LABEL DEVELOPMENT DIAGNOSTIC ONLY",
        "system_prompt": SYSTEM_PROMPT,
        "prompt_sha256": hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest(),
        "note": "Includes previously observed failures; not a held-out benchmark. No simulation or training.",
    }, indent=2))
    results = []
    with (output / "responses.jsonl").open("w") as handle:
        for identifier, text, target in CASES:
            item = {"id": identifier, "scenario": text, "draft_expected": target,
                    "review_status": "unreviewed", "raw_matches": {}, "effective_matches": {}}
            try:
                item["result"] = extract(text, "http://127.0.0.1:8080")
                if item["result"]["status"] == "invalid_extraction":
                    raise ValueError(item["result"]["error"])
                item["raw_matches"], item["effective_matches"] = evaluate(item["result"], target)
            except Exception as exc:
                item["error"] = str(exc)
            results.append(item)
            handle.write(json.dumps(item) + "\n")
            handle.flush()
            print(identifier, "match" if item["raw_matches"].get("all_fields") else "review", flush=True)
            if not item["raw_matches"].get("all_fields"):
                print(json.dumps(item, indent=2), flush=True)
    summary = {
        "status": "UNREVIEWED-LABEL DEVELOPMENT DIAGNOSTIC ONLY", "cases": len(results),
        "errors": sum("error" in r for r in results),
        "raw_field_matches": {k: sum(r["raw_matches"].get(k, False) for r in results) for k in OUTPUT_FIELDS},
        "raw_all_fields_match": sum(r["raw_matches"].get("all_fields", False) for r in results),
        "effective_all_fields_match": sum(r["effective_matches"].get("all_fields", False) for r in results),
        "cases_to_review": [r["id"] for r in results if not r["raw_matches"].get("all_fields")],
        "output_directory": str(output),
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
