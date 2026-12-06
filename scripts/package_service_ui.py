"""Build a separate notebook bundle for the managed Kubernetes Service."""
import hashlib
import json
from pathlib import Path
import zipfile

from package_notebook_ui import build
from notebook_integrity import notebook_sources

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "http://ministral-inference:8080"


def build_service():
    source = build(ROOT / "outputs/dgx-scenario-ui.zip")
    with zipfile.ZipFile(source) as archive:
        contents = {name.removeprefix("scenario-ui/"): archive.read(name)
                    for name in archive.namelist() if not name.endswith("manifest.json")}
    contents["data/processed/baseline_model.json"] = (ROOT / "data/processed/release_model.json").read_bytes()
    notebook = json.loads(contents["Scenario Simulator.ipynb"])
    notebook["cells"][0]["source"] = (
        "# Market scenario explorer\n\n"
        "Run all cells with the Python 3 kernel. This notebook uses the managed "
        "Kubernetes model Service; a terminal server or port-forward is not required.\n\n"
        "Extract a scenario, review the assumptions, confirm, and calculate. "
        "Results are validation-calibrated historical 80% ranges, not causal effects or forecasts. "
        "Extraction diagnostics used unreviewed development labels.\n"
    )
    code = notebook["cells"][1]["source"]
    code = code.replace("/home/jovyan/scenario-ui", "/home/jovyan/service-ui")
    code = code.replace("dgx-scenario-ui.zip", "dgx-service-ui.zip")
    code = code.replace("app = ScenarioNotebook(root)",
                        f"app = ScenarioNotebook(root, base_url={ENDPOINT!r})")
    notebook["cells"][1]["source"] = code
    contents["Scenario Simulator.ipynb"] = json.dumps(notebook, indent=2).encode()
    contents["notebook_sources.json"] = json.dumps({'Scenario Simulator.ipynb': notebook_sources(notebook)}, indent=2).encode()
    check = contents["scripts/check_notebook_release.py"].decode()
    contents["scripts/check_notebook_release.py"] = check.replace("http://127.0.0.1:8080", ENDPOINT).encode()
    ui = contents["scripts/scenario_notebook.py"].decode()
    ui = ui.replace("Check that Terminal 1's model server is running, then retry.",
                    "Check the configured model endpoint and retry.")
    contents["scripts/scenario_notebook.py"] = ui.encode()
    contents["README.md"] = (notebook["cells"][0]["source"] +
        "\nThe Service is reachable from the authorized notebook pod. "
        "Saved results are under /home/jovyan/scenario-results and include model_endpoint.\n").encode()
    contents["manifest.json"] = json.dumps(
        {name: hashlib.sha256(value).hexdigest() for name, value in contents.items()},
        indent=2).encode()
    output = ROOT / "outputs/dgx-service-ui.zip"
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, value in contents.items():
            archive.writestr("service-ui/" + name, value)
    return output


if __name__ == "__main__":
    print(build_service())
