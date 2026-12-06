"""Compare the legacy response table with the files on disk.

Historical FRED hashes from 1 Nov 2026 are references. Their bytes are not registered
as recoverable artifacts, because those bytes are not on disk.
"""

from __future__ import annotations

import json
from pathlib import Path

from kuber.ingestion.content_store import sha256_file


RECORDED_RESPONSE = "3d31123ee357a36afca3cf23192f4e7ca42d20a1dcab9d4832594fc43811c78f"
RECORDED_INPUTS = {
    "etf_prices_daily_1999_present.csv": "36f76ed18e14a5a57166401e8db26dc4b2b46b0830db2ec362537a708de41fcf",
    "fred_DCOILWTICO.csv": "524d280843f20968a3e32be64781193a73f75a2b474b5aa4a1a617d7a3f7cc6c",
    "fred_DGS10.csv": "c6b40b03fada4bc30610068d5df5e0744061d3ad04a243926fd3db31c86e0437",
    "fred_VIXCLS.csv": "275cad7a133b665ba0c9501f48591c855ddbe128af3628a68724e6a2d02d6be7",
}


def legacy_integrity(project_root: Path, quality_path: Path | None = None) -> dict[str, object]:
    root = Path(project_root)
    quality_file = quality_path or (root / "data" / "processed" / "scenario_response_quality.json")
    recorded_inputs = dict(RECORDED_INPUTS)
    recorded_output = RECORDED_RESPONSE
    quality_present = quality_file.is_file()
    if quality_present:
        quality = json.loads(quality_file.read_text(encoding="utf-8"))
        recorded_inputs = dict(quality["input_sha256"])
        recorded_output = quality["output_sha256"]
    response_path = root / "data" / "processed" / "scenario_response_daily.csv"
    response_actual = sha256_file(response_path) if response_path.is_file() else None
    dependencies = []
    for name, recorded in recorded_inputs.items():
        path = root / "data" / "processed" / name
        actual = sha256_file(path) if path.is_file() else None
        if actual == recorded:
            status = "matches_recorded_hash"
            recoverable = True
        elif actual is None:
            status = "file_missing"
            recoverable = False
        else:
            status = "historical_reference_bytes_unavailable"
            recoverable = False
        dependencies.append({
            "name": name,
            "recorded_hash": recorded,
            "actual_hash": actual,
            "status": status,
            "bytes_recoverable_for_recorded_hash": recoverable,
            "registered_as_platform_artifact": False,
        })
    return {
        "dataset_id": "legacy.scenario_response_daily",
        "quality_file_present": quality_present,
        "recorded_output_hash": recorded_output,
        "actual_output_hash": response_actual,
        "output_matches_record": response_actual == recorded_output,
        "output_bytes_present": response_actual is not None,
        "registered_as_platform_artifact": False,
        "dependencies": dependencies,
        "historical_hashes_not_registered": [
            item["recorded_hash"] for item in dependencies if item["status"] == "historical_reference_bytes_unavailable"
        ],
        "note": "Mismatched FRED hashes are historical references. Those old bytes are not stored and are not claimed to be recoverable.",
    }
