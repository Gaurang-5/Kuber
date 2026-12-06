"""Package the notebook interface and its runtime for a DGX upload."""
import hashlib
import json
from pathlib import Path
import zipfile
from notebook_integrity import notebook_sources

ROOT = Path(__file__).resolve().parents[1]


def build(output=None, *, model_path=None):
    names = ["scripts/notebook_integrity.py", "scripts/check_notebook_release.py", "scripts/scenario_notebook.py", "scripts/scenario_runtime.py",
             "scripts/scenario_extraction.py", "scripts/evaluate_baseline.py", "scripts/market_snapshot.py"]
    contents = {name: (ROOT / name).read_bytes() for name in names}
    model_path = Path(model_path) if model_path is not None else ROOT / "data/processed/baseline_model.json"
    contents["data/processed/baseline_model.json"] = model_path.read_bytes()
    contents["README.md"] = (ROOT / "docs/DGX_NOTEBOOK_UI.md").read_bytes()
    intro = """# Market scenario explorer

Keep the model server running in Terminal 1. Use the Python 3 kernel and run all cells.
Click **Extract scenario**, review the numbers and ETF targets, then confirm and calculate.
Blank inputs mean unknown; enter zero only for no change.

Results are historical return ranges, not causal effects or calibrated forecasts.
The extraction diagnostics used unreviewed development labels.
"""
    code = """from pathlib import Path
import sys

root = Path.cwd()
if not (root / 'scripts/scenario_notebook.py').is_file():
    root = Path('/home/jovyan/scenario-ui')
if not (root / 'scripts/scenario_notebook.py').is_file():
    raise FileNotFoundError('Extract dgx-scenario-ui.zip into /home/jovyan first.')
for name in ('scenario_notebook', 'scenario_runtime', 'scenario_extraction', 'evaluate_baseline'):
    loaded = sys.modules.get(name)
    if loaded and Path(loaded.__file__).resolve().parent != (root / 'scripts').resolve():
        raise RuntimeError('Restart this notebook kernel, then run all cells again.')
sys.path.insert(0, str(root / 'scripts'))
from scenario_notebook import ScenarioNotebook

app = ScenarioNotebook(root)
app.display();
"""
    notebook = {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {"kernelspec": {"display_name": "Python 3 (ipykernel)", "language": "python", "name": "python3"}},
        "cells": [
            {"id": "instructions", "cell_type": "markdown", "metadata": {}, "source": intro},
            {"id": "interface", "cell_type": "code", "metadata": {}, "source": code,
             "execution_count": None, "outputs": []},
        ],
    }
    contents["Scenario Simulator.ipynb"] = json.dumps(notebook, indent=2).encode()
    contents["notebook_sources.json"] = json.dumps({'Scenario Simulator.ipynb': notebook_sources(notebook)}, indent=2).encode()
    manifest = {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}
    contents["manifest.json"] = json.dumps(manifest, indent=2).encode()
    output = Path(output) if output else ROOT / "outputs/dgx-scenario-ui.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in contents.items():
            archive.writestr("scenario-ui/" + name, data)
    return output


if __name__ == "__main__":
    path = build()
    print(f"Created {path} ({path.stat().st_size:,} bytes)")
