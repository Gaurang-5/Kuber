"""Build a private DGX upload archive with the runtime and fitted baseline."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", choices=("v1", "v2", "v3"), default="v1")
    args = parser.parse_args()
    files = {
        "scripts/scenario_runtime.py": ROOT / "scripts/scenario_runtime.py",
        "scripts/market_snapshot.py": ROOT / "scripts/market_snapshot.py",
        "scripts/scenario_extraction.py": ROOT / "scripts/scenario_extraction.py",
        "scripts/evaluate_baseline.py": ROOT / "scripts/evaluate_baseline.py",
        "scripts/check_full_extraction.py": ROOT / "scripts/check_full_extraction.py",
        "scripts/replay_full_extraction.py": ROOT / "scripts/replay_full_extraction.py",
        "data/processed/baseline_model.json": ROOT / "data/processed/baseline_model.json",
        "README.md": ROOT / "docs/DGX_SCENARIO_FLOW.md",
    }
    # Read first so a missing input cannot leave a partially built archive.
    contents = {name: path.read_bytes() for name, path in files.items()}
    suffix = "" if args.version == "v1" else "-" + args.version
    if suffix:
        contents["README.md"] = contents["README.md"].replace(
            b"dgx-scenario-flow.zip", f"dgx-scenario-flow{suffix}.zip".encode()
        ).replace(b"/scenario-flow/", f"/scenario-flow{suffix}/".encode())
    manifest = {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}
    output = ROOT / f"outputs/dgx-scenario-flow{suffix}.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in contents.items():
            archive.writestr(f"scenario-flow{suffix}/" + name, data)
        archive.writestr(f"scenario-flow{suffix}/manifest.json", json.dumps(manifest, indent=2))
    print(f"Created {output} ({output.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
