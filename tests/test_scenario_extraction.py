"""Unit tests for the cloud scenario-extraction workflow."""

import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from scenario_extraction import (  # noqa: E402
    expected_record,
    extract_json_object,
    normalize_record,
    require_reviewed_training_rows,
    score_record,
)


class ScenarioExtractionTests(unittest.TestCase):
    def setUp(self):
        self.row = {
            "scenario_id": "S001",
            "scenario_text": "WTI oil rises 10 percent",
            "event_type": "oil",
            "countries": "US",
            "affected_sectors": "SPY|XLE",
            "oil_change_percent": "10",
            "treasury_10y_change_basis_points": "",
            "time_horizon_trading_days": "5",
            "missing_assumptions": "treasury_yield_change",
            "review_status": "reviewed",
        }

    def test_expected_record_preserves_null_and_units(self):
        record = expected_record(self.row)
        self.assertEqual(record["oil_change_percent"], 10.0)
        self.assertIsNone(record["treasury_10y_change_basis_points"])
        self.assertEqual(record["time_horizon_trading_days"], 5)

    def test_extract_json_ignores_surrounding_model_text(self):
        parsed = extract_json_object('Answer:\n{"event_type":"oil"}\nDone')
        self.assertEqual(parsed, {"event_type": "oil"})

    def test_normalization_sorts_set_like_fields(self):
        record = expected_record(self.row)
        record["affected_sectors"] = ["XLE", "SPY", "XLE"]
        self.assertEqual(normalize_record(record)["affected_sectors"], ["SPY", "XLE"])

    def test_score_requires_every_field_for_exact_match(self):
        expected = expected_record(self.row)
        predicted = dict(expected)
        self.assertTrue(score_record(predicted, expected)["all_fields"])
        predicted["oil_change_percent"] = -10
        self.assertFalse(score_record(predicted, expected)["all_fields"])

    def test_training_rejects_unreviewed_rows(self):
        require_reviewed_training_rows([self.row], minimum_rows=1)
        draft = dict(self.row, review_status="unreviewed")
        with self.assertRaisesRegex(ValueError, "unreviewed"):
            require_reviewed_training_rows([draft], minimum_rows=1)


if __name__ == "__main__":
    unittest.main()
