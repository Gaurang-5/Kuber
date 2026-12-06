"""Check the installed bundle, live inference, baseline, and workspace writes."""
import hashlib
import importlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import scenario_runtime as runtime
from scenario_notebook import save_new_json
from notebook_integrity import verify_bundle


def main():
    root = Path(__file__).resolve().parents[1]
    verify_bundle(root)
    importlib.import_module("ipywidgets")
    with TemporaryDirectory(dir=Path.home()) as temp:
        probe = Path(temp) / "probe.json"
        save_new_json(probe, {"ok": True})
        if json.loads(probe.read_text()) != {"ok": True}:
            raise ValueError("Workspace write verification failed")
    text = "WTI oil rises 4 percent and the US 10-year Treasury yield is unchanged. Analyze SPY and XLE over 5 trading days."
    extraction = runtime.extract(text, "http://127.0.0.1:8080")
    if extraction["status"] != "needs_confirmation":
        raise ValueError(f"Unexpected extraction status: {extraction['status']}")
    inputs = extraction["effective_inputs"]
    expected = (4, 0, 5, ["SPY", "XLE"])
    actual = tuple(inputs[k] for k in runtime.REQUIRED)
    if actual != expected:
        raise ValueError(f"Smoke scenario expected {expected}, received {actual}")
    model = json.loads((root / "data/processed/baseline_model.json").read_text())
    sample = runtime.simulate(inputs, model, confirmed=True)
    if [row["ticker"] for row in sample["estimates"]] != ["SPY", "XLE"]:
        raise ValueError("Missing ETF results")
    print("PASS: bundle integrity, widget import, workspace save, live extraction and both ETF estimates")


if __name__ == "__main__":
    main()
