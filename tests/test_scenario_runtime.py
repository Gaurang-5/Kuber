"""Check extraction boundaries and the confirmed-input baseline flow."""
import contextlib
import io
import os
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import scenario_runtime as runtime
from scenario_extraction import normalize_record, OUTPUT_SCHEMA


def record(**changes):
    result = {"event_type": "oil_and_rates", "countries": ["US"],
              "affected_sectors": ["SPY"], "oil_change_percent": 4,
              "treasury_10y_change_basis_points": 0, "time_horizon_trading_days": 5,
              "missing_assumptions": []}
    result.update(changes)
    return result


def model():
    return {"minimum_bin_rows": 30,
            "bin_edges": {"oil_percent": [-3, -1, 1, 3], "yield_basis_points": [-5, 5]},
            "groups": [{"ticker": "SPY", "horizon": 5, "bin": "oil_ge_p3|yield_m5_p5",
                        "n": 35, "p10": -0.02, "median": 0.01, "p90": 0.04}],
            "fallback_groups": [{"ticker": "SPY", "horizon": 5,
                                 "n": 100, "p10": -0.03, "median": 0.005, "p90": 0.05}]}


def fake_api(predicted, finish="stop", content=None):
    def call(base, path, payload=None):
        if path == "/v1/models":
            return {"data": [{"id": "Ministral-3-14B-test"}]}
        assert payload["response_format"]["schema"] == OUTPUT_SCHEMA
        return {"choices": [{"finish_reason": finish, "message": {
            "content": json.dumps(predicted) if content is None else content}}]}
    return call


class RuntimeTests(unittest.TestCase):
    def test_country_aliases_have_source_spans(self):
        for name in ("US", "USA", "U.S.", "U.S.A.", "United States", "united states of america"):
            text = f"A bank fails in {name}."
            result = runtime.postprocess_record(text, record())
            self.assertEqual(result["extracted"]["countries"], ["US"])
            evidence = result["country_evidence"]["US"]
            self.assertEqual(text[evidence["start"]:evidence["end"]], evidence["quote"])

    def test_associated_country_is_preserved_separately_not_stated(self):
        original = record()
        for text in ("The Fed cuts its policy rate.", "Tell us about SPY.", "A RUSSIAN bank fails."):
            result = runtime.postprocess_record(text, original)
            self.assertEqual(result["extracted"]["countries"], [])
            self.assertEqual(result["unverified_country_associations"][0]["model_country"], "US")
            self.assertEqual(original["countries"], ["US"])
            self.assertEqual(result["input_sources"]["missing_assumptions"], "computed_from_required_inputs")

    def test_country_filter_keeps_other_names_and_never_invents_candidates(self):
        result = runtime.postprocess_record("A bank fails in Canada.", record(countries=["Canada", "US"]))
        self.assertEqual(result["extracted"]["countries"], ["Canada"])
        result = runtime.postprocess_record("A US bank fails.", record(countries=[]))
        self.assertEqual(result["extracted"]["countries"], [])

    def test_replay_preserves_raw_scores_and_original_file(self):
        from replay_full_extraction import replay
        text = "The Fed cuts its policy rate."
        raw = record(countries=["US"], oil_change_percent=None, missing_assumptions=[])
        target = record(countries=[], oil_change_percent=None, missing_assumptions=["oil_change_percent"])
        item = {"id": "R1", "scenario": text, "draft_expected": target,
                "result": {"api_response": fake_api(raw)("test", "/v1/chat/completions",
                           {"response_format": {"schema": OUTPUT_SCHEMA}})}}
        with tempfile.TemporaryDirectory() as tmp, patch.object(runtime, "api", side_effect=AssertionError("No API calls allowed")):
            source = Path(tmp) / "responses.jsonl"
            original = json.dumps(item) + "\n"
            source.write_text(original)
            result = replay(source)
            self.assertEqual(source.read_text(), original)
            self.assertEqual(result["raw_all_fields_match"], 0)
            self.assertEqual(result["effective_all_fields_match"], 1)
            self.assertEqual(result["errors"], 0)

    def test_null_horizon_is_preserved_and_zero_is_not_missing(self):
        value = runtime.validate_inputs(record(time_horizon_trading_days=None, affected_sectors=[]))
        self.assertEqual(value["missing_assumptions"], ["time_horizon_trading_days", "affected_sectors"])
        self.assertEqual(value["treasury_10y_change_basis_points"], 0)

    def test_invalid_values_and_extra_fields_are_rejected(self):
        for changes in ({"oil_change_percent": True}, {"oil_change_percent": float("nan")},
                        {"treasury_10y_change_basis_points": float("inf")},
                        {"time_horizon_trading_days": True}, {"time_horizon_trading_days": 5.0},
                        {"time_horizon_trading_days": 7}, {"affected_sectors": ["AAPL"]},
                        {"extra": "ignored"}, {"countries": "US"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                normalize_record(record(**changes))
        with self.assertRaises(ValueError):
            runtime.validate_inputs(record(oil_change_percent=-100))

    def test_missing_inputs_prevent_any_model_access(self):
        result = runtime.simulate(record(oil_change_percent=None), {}, confirmed=True)
        self.assertEqual(result["status"], "needs_clarification")
        self.assertNotIn("estimates", result)

    def test_complete_inputs_still_require_confirmation(self):
        self.assertEqual(runtime.simulate(record(), {})["status"], "needs_confirmation")

    def test_conditional_quantiles_are_converted_to_percent(self):
        result = runtime.simulate(record(), model(), confirmed=True)
        estimate = result["estimates"][0]
        self.assertEqual(estimate["return_percent"], {"p10": -2, "median": 1, "p90": 4})
        self.assertEqual(estimate["training_rows_used"], 35)
        self.assertFalse(estimate["used_unconditional_fallback"])

    def test_release_calibration_expands_only_range(self):
        value = model()
        value["release_calibration"] = {"target_coverage": 0.8, "parameters": [
            {"ticker": "SPY", "horizon": 5, "interval_expansion": 0.01}]}
        result = runtime.simulate(record(), value, confirmed=True)
        self.assertEqual(result["range_target_coverage"], 0.8)
        self.assertEqual(result["estimates"][0]["return_percent"],
                         {"p10": -3, "median": 1, "p90": 5})
        value["release_calibration"]["parameters"][0]["interval_expansion"] = -0.01
        with self.assertRaises(ValueError):
            runtime.simulate(record(), value, confirmed=True)

    def test_sparse_or_absent_groups_use_disclosed_fallback(self):
        for groups in ([], [dict(model()["groups"][0], n=29)]):
            value = model()
            value["groups"] = groups
            estimate = runtime.simulate(record(), value, confirmed=True)["estimates"][0]
            self.assertTrue(estimate["used_unconditional_fallback"])
            self.assertEqual(estimate["return_percent"]["median"], 0.5)

    def test_corrupt_baseline_is_rejected(self):
        for field, bad in (("p10", 0.8), ("median", float("nan")), ("n", 0)):
            value = model()
            value["groups"][0][field] = bad
            with self.subTest(field=field), self.assertRaises(ValueError):
                runtime.simulate(record(), value, confirmed=True)
        value = model()
        value["bin_edges"]["oil_percent"] = [0]
        with self.assertRaises(ValueError):
            runtime.simulate(record(), value, confirmed=True)

    def test_extraction_is_strict_and_does_not_silently_strip_fences(self):
        for raw, finish in (("```json\n{}\n```", "stop"), (json.dumps(record()), "length")):
            with patch.object(runtime, "api", fake_api(record(), finish, raw)):
                result = runtime.extract("test", "http://test")
            self.assertEqual(result["status"], "invalid_extraction")
            self.assertIn("api_response", result)

    def test_model_cannot_hide_missing_inputs(self):
        with patch.object(runtime, "api", fake_api(record(oil_change_percent=None))):
            result = runtime.extract("an unspecified shock", "http://test")
        self.assertEqual(result["status"], "needs_clarification")
        self.assertIn("oil_change_percent", result["clarification_questions"])

    def test_clarification_records_explicit_assumptions_and_preserves_original(self):
        with patch.object(runtime, "api", fake_api(record(oil_change_percent=None))):
            result = runtime.extract("test", "http://test")
        answers = iter(["4", "yes"])
        with contextlib.redirect_stdout(io.StringIO()):
            runtime.clarify_and_confirm(result, lambda question: next(answers))
        self.assertTrue(result["confirmed"])
        self.assertIsNone(result["extracted"]["oil_change_percent"])
        self.assertEqual(result["effective_inputs"]["oil_change_percent"], 4)
        self.assertEqual(result["input_sources"]["oil_change_percent"], "user_supplied_assumption")

    def test_cancel_and_reject_never_confirm(self):
        for value, answer in ((record(oil_change_percent=None), ""), (record(), "no")):
            with patch.object(runtime, "api", fake_api(value)):
                result = runtime.extract("test", "http://test")
            with contextlib.redirect_stdout(io.StringIO()):
                runtime.clarify_and_confirm(result, lambda question: answer)
            self.assertFalse(result["confirmed"])

    def test_context_labels_do_not_change_baseline(self):
        before = runtime.simulate(record(), model(), confirmed=True)
        after = runtime.simulate(record(event_type="war", countries=["other"]), model(), confirmed=True)
        self.assertEqual(before, after)

    def test_cli_saves_pending_extraction_without_loading_baseline(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(runtime, "api", fake_api(record())), \
                patch.object(sys, "argv", ["scenario_runtime", "--scenario", "WTI rises 4%", "--output-dir", tmp,
                                           "--market-data-dir", tmp, "--model", "/does-not-exist"]), contextlib.redirect_stdout(io.StringIO()):
            (Path(tmp) / "fred_DCOILWTICO.csv").write_text("date,value\n2020-04-20,-36.98\n2020-04-21,\n")
            runtime.main()
            saved = json.loads(next(Path(tmp).rglob("result.json")).read_text())
        wti = saved["market_snapshot"]["channels"]["wti_oil"]
        self.assertEqual((wti["value"], wti["observation_date"]), (-36.98, "2020-04-20"))
        self.assertIsNone(saved["market_snapshot"]["channels"]["spy"]["value"])
        self.assertEqual(saved["status"], "needs_confirmation")
        self.assertNotIn("simulation", saved)

    @unittest.skipUnless(os.environ.get("KUBER_PRIVATE_INTEGRATION") == "1",
                         "Private-data integration requires KUBER_PRIVATE_INTEGRATION=1")
    def test_cli_confirmed_flow_with_real_baseline(self):
        path = Path(__file__).resolve().parents[1] / "data/processed/baseline_model.json"
        if not path.exists():
            self.fail("Private-data integration requested but the authorized baseline model is missing")
        original_confirm = runtime.clarify_and_confirm
        with tempfile.TemporaryDirectory() as tmp, patch.object(runtime, "api", fake_api(record())), \
                patch.object(sys, "argv", ["scenario_runtime", "--scenario", "test", "--output-dir", tmp,
                                           "--model", str(path), "--interactive"]), \
                patch.object(runtime, "clarify_and_confirm", side_effect=lambda r: original_confirm(r, lambda q: "yes")), \
                contextlib.redirect_stdout(io.StringIO()):
            runtime.main()
            saved = json.loads(next(Path(tmp).rglob("result.json")).read_text())
        self.assertEqual(saved["status"], "historical_baseline_complete")
        self.assertEqual(len(saved["baseline_sha256"]), 64)
        self.assertEqual(saved["simulation"]["estimates"][0]["ticker"], "SPY")


if __name__ == "__main__":
    unittest.main()
