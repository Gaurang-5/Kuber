"""Exercise two independent sessions against an installed notebook release."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from threading import Barrier


def main(root):
    sys.path.insert(0, str(root / "scripts"))
    from scenario_notebook import ScenarioSession

    start = Barrier(2)
    def run(case):
        text, oil, yield_bps, ticker = case
        session = ScenarioSession(root)
        start.wait(timeout=15)
        extracted = session.begin(text)
        fields = extracted["effective_inputs"]
        expected = (oil, yield_bps, 5, [ticker])
        actual = tuple(fields[k] for k in ("oil_change_percent", "treasury_10y_change_basis_points",
                                            "time_horizon_trading_days", "affected_sectors"))
        if actual != expected:
            raise ValueError(f"{ticker}: expected {expected}, received {actual}")
        _, path = session.calculate(text, str(oil), str(yield_bps), 5, [ticker], True)
        saved = json.loads(path.read_text())
        if saved["scenario_text"] != text or [r["ticker"] for r in saved["simulation"]["estimates"]] != [ticker]:
            raise ValueError(f"Incorrect saved result: {path}")
        return path

    cases = [
        ("WTI rises 4 percent and the US 10-year Treasury yield is unchanged. Analyze SPY over 5 trading days.", 4, 0, "SPY"),
        ("WTI falls 6 percent and the US 10-year Treasury yield rises 15 basis points. Analyze XLK over 5 trading days.", -6, 15, "XLK"),
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        paths = list(pool.map(run, cases))
    if paths[0].parent == paths[1].parent:
        raise ValueError("Both sessions used the same result directory")
    print(*paths, sep="\n")
    print("PASS: two simultaneous submissions saved the correct results in separate directories")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
