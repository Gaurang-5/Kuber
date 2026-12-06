"""Recheck saved full-schema responses locally. No API calls or new inference."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import scenario_runtime
from scenario_extraction import score_record


def replay(source: Path) -> dict:
    original_bytes = source.read_bytes()
    originals = [json.loads(line) for line in original_bytes.decode().splitlines() if line.strip()]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    output = source.parent / ("replay-" + stamp)
    output.mkdir(exist_ok=False)
    rows = []
    with (output / "responses.jsonl").open("w") as handle:
        for original in originals:
            row = {"id": original["id"], "raw_matches": {}, "effective_matches": {}}
            try:
                choice = original["result"]["api_response"]["choices"][0]
                if choice.get("finish_reason") != "stop":
                    raise ValueError("Original response was incomplete")
                raw = json.loads(choice["message"]["content"])
                target = original["draft_expected"]
                row["raw_matches"] = score_record(raw, target)
                row["postprocessing"] = scenario_runtime.postprocess_record(original["scenario"], raw)
                row["effective_matches"] = score_record(row["postprocessing"]["extracted"], target)
            except (KeyError, ValueError, TypeError, IndexError, OverflowError) as exc:
                row["error"] = str(exc)
            rows.append(row)
            handle.write(json.dumps({"original": original, "replayed": row}) + "\n")
            handle.flush()
    summary = {
        "status": "UNREVIEWED-LABEL DEVELOPMENT REPLAY; SAME SAVED MODEL RESPONSES",
        "source": str(source), "source_sha256": hashlib.sha256(original_bytes).hexdigest(),
        "runtime_sha256": hashlib.sha256(Path(scenario_runtime.__file__).read_bytes()).hexdigest(),
        "cases": len(rows), "errors": sum("error" in r for r in rows),
        "raw_all_fields_match": sum(r["raw_matches"].get("all_fields", False) for r in rows),
        "effective_all_fields_match": sum(r["effective_matches"].get("all_fields", False) for r in rows),
        "cases_to_review": [r["id"] for r in rows if not r["effective_matches"].get("all_fields")],
        "unverified_country_associations": {r["id"]: r["postprocessing"]["unverified_country_associations"]
            for r in rows if r.get("postprocessing", {}).get("unverified_country_associations")},
        "output_directory": str(output),
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("responses", type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.responses), indent=2))


if __name__ == "__main__":
    main()
