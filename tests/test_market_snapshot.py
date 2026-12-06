import json
import sys
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from market_snapshot import get_latest_market_snapshot


class MarketSnapshotTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.processed = Path(temporary.name)

    def snapshot(self):
        return get_latest_market_snapshot(self.processed, as_of=date(2024, 3, 7))

    def test_independent_dates_quotes_and_monthly_cutoff(self):
        (self.processed / "etf_prices_daily_1999_present.csv").write_text(
            "date,ticker,close,adj_close\n"
            "2024-03-06,SPY,505,499\n2024-03-07,XLE,30,30\n"
            "2024-03-07,SPY,,500\n2024-03-08,SPY,520,501\n")
        (self.processed / "fred_DCOILWTICO.csv").write_text(
            "date,value\n2024-03-05,-1.5\n2024-03-06,.\n2024-03-07,NaN\n")
        (self.processed / "fred_DGS10.csv").write_text(
            "date,value\n2024-03-06,0\n2024-03-07,inf\n")
        (self.processed / "gpr_monthly_1900_present.csv").write_text(
            "month,gpr_historical,gpr_modern\n2024-01,1,50\n2024-02,2,55\n2024-03,3,60\n")
        data = self.snapshot()
        channels = data["channels"]
        self.assertEqual(data["as_of"], "2024-03-07")
        self.assertEqual(set(channels), {"spy", "gold", "wti_oil", "treasury_10y", "vix",
                                         "high_yield_spread", "broad_usd", "gpr"})
        self.assertEqual(channels["spy"]["value"], 505.0)
        self.assertEqual(channels["spy"]["observation_date"], "2024-03-06")
        self.assertEqual(channels["wti_oil"]["value"], -1.5)
        self.assertEqual(channels["wti_oil"]["age_days"], 2)
        self.assertEqual(channels["treasury_10y"]["value"], 0.0)
        self.assertEqual(channels["gpr"]["observation_date"], "2024-02")
        self.assertEqual(channels["gpr"]["age_days"], 7)
        self.assertEqual(channels["gpr"]["value"], 55.0)

    def test_missing_feeds_stay_missing_without_cross_source_substitution(self):
        (self.processed / "shiller_monthly_1900_present.csv").write_text(
            "month,price_monthly_average\n2024-02,100\n")
        (self.processed / "french_market_daily_1926_present.csv").write_text(
            "date,market_return_decimal\n2024-03-07,0.9\n")
        (self.processed / "gpr_monthly_1900_present.csv").write_text(
            "month,gpr_historical,gpr_modern\n2024-02,100,\n")
        (self.processed / "fred_VIXCLS.csv").write_text("date,other_column\n2024-03-07,0\n")
        channels = self.snapshot()["channels"]
        self.assertEqual(channels["spy"]["status"], "missing_file")
        self.assertEqual(channels["gpr"]["status"], "no_observations")
        self.assertEqual(channels["vix"]["status"], "invalid_file")
        self.assertTrue(all(row["value"] is None for row in channels.values()))

    def test_gold_requires_instrument_and_quote_units(self):
        (self.processed / "gold_daily.csv").write_text("date,value\n2024-03-06,200\n")
        without_metadata = self.snapshot()["channels"]["gold"]
        self.assertEqual(without_metadata["status"], "missing_metadata")
        self.assertIsNone(without_metadata["value"])
        manifest = {"outputs": {"gold": {"instrument": "GLD", "source": "example ETF feed",
                                         "units": "USD per share"}}}
        (self.processed / "context_manifest.json").write_text(json.dumps(manifest))
        gold = self.snapshot()["channels"]["gold"]
        self.assertEqual((gold["source"], gold["series"], gold["units"], gold["value"]),
                         ("example ETF feed", "GLD", "USD per share", 200))


if __name__ == "__main__":
    unittest.main()
