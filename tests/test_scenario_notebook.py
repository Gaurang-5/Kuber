"""Exercise notebook confirmation, provenance, failures, and packaging."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import scenario_notebook as ui
from package_notebook_ui import build
from test_scenario_runtime import record, model

try:
    import ipywidgets
except ImportError:
    ipywidgets = None


def extracted(**changes):
    result = ui.runtime.postprocess_record("A US scenario", record(**changes))
    result.update(status="needs_confirmation", scenario_text="A US scenario", confirmed=False,
                  api_response={"original": "preserved"})
    return result


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "data/processed").mkdir(parents=True)
        (self.root / "data/processed/baseline_model.json").write_text(json.dumps(model()))
        self.session = ui.ScenarioSession(self.root, self.root / "runs")

    def begin(self, **changes):
        with patch.object(ui.runtime, "extract", return_value=extracted(**changes)):
            return self.session.begin("A US scenario")

    def test_confirmation_and_unknown_values_block_calculation(self):
        self.begin(oil_change_percent=None)
        for oil, confirmed in (("", True), ("4", False), ("nan", True), ("-100", True)):
            with self.subTest(oil=oil, confirmed=confirmed), self.assertRaises(ValueError):
                self.session.calculate("A US scenario", oil, "0", 5, ["SPY"], confirmed)
        self.assertEqual(list(self.session.directory.glob("result-*.json")), [])

    def test_result_preserves_extraction_and_records_assumptions(self):
        original = self.begin(oil_change_percent=None)
        saved = (self.session.directory / "extraction.json").read_bytes()
        result, path = self.session.calculate("A US scenario", "4", "0", 5, ["SPY"], True)
        self.assertEqual(result["simulation"]["estimates"][0]["return_percent"]["median"], 1)
        self.assertEqual(result["input_sources"]["oil_change_percent"], "user_supplied_assumption")
        self.assertEqual(result["api_response"], original["api_response"])
        self.assertIsNone(self.session.extraction["effective_inputs"]["oil_change_percent"])
        self.assertEqual(saved, (self.session.directory / "extraction.json").read_bytes())
        self.assertTrue(path.exists())
        _, second = self.session.calculate("A US scenario", "4", "0", 5, ["SPY"], True)
        self.assertNotEqual(path, second)

    def test_changed_text_and_failed_extraction_cannot_reuse_inputs(self):
        self.begin()
        with self.assertRaises(ValueError):
            self.session.calculate("Different scenario", "4", "0", 5, ["SPY"], True)
        with patch.object(ui.runtime, "extract", side_effect=RuntimeError("offline")), self.assertRaises(ValueError):
            self.session.begin("Different scenario")
        self.assertIsNone(self.session.extraction)

    def test_bundle_hashes_and_notebook_structure(self):
        archive_path = build(self.root / "ui.zip", model_path=self.root / "data/processed/baseline_model.json")
        with zipfile.ZipFile(archive_path) as archive:
            self.assertEqual(json.loads(archive.read("scenario-ui/data/processed/baseline_model.json")), model())
            manifest = json.loads(archive.read("scenario-ui/manifest.json"))
            for name, expected in manifest.items():
                self.assertEqual(hashlib.sha256(archive.read("scenario-ui/" + name)).hexdigest(), expected)
            notebook = json.loads(archive.read("scenario-ui/Scenario Simulator.ipynb"))
            code = notebook["cells"][1]["source"]
            compile(code, "notebook", "exec")
            self.assertEqual(notebook["cells"][1]["outputs"], [])
            try:
                import nbformat
            except ImportError:
                return
            nbformat.validate(notebook)


@unittest.skipUnless(ipywidgets, "ipywidgets not installed in this test interpreter")
class WidgetTests(SessionTests):
    def make_ui(self, **changes):
        app = ui.ScenarioNotebook(self.root, self.root / "runs")
        app.scenario.value = "A US scenario"
        with patch.object(ui.runtime, "extract", return_value=extracted(**changes)):
            app.extract_button.click()
        return app

    def test_widget_flow_and_edit_invalidates_confirmation(self):
        app = self.make_ui(oil_change_percent=None)
        self.assertEqual(app.oil.value, "")
        self.assertTrue(app.confirm.disabled)
        app.oil.value = "4"
        self.assertFalse(app.confirm.disabled)
        app.confirm.value = True
        self.assertFalse(app.calculate_button.disabled)
        app.calculate_button.click()
        self.assertIn("+1.00%", app.results.value)
        self.assertIn("calculated and saved", app.status.value)
        self.assertFalse(app.confirm.value)
        app.confirm.value = True
        app.rate.value = "1"
        self.assertFalse(app.confirm.value)
        self.assertTrue(app.calculate_button.disabled)
        self.assertEqual(app.results.value, "")
        app.scenario.value = "New scenario"
        self.assertIsNone(app.session.extraction)
        self.assertTrue(app.oil.disabled)

    def test_failure_clears_old_results_and_escapes_error(self):
        app = self.make_ui()
        app.confirm.value = True
        app.calculate_button.click()
        with patch.object(ui.runtime, "extract", side_effect=RuntimeError("<script>bad</script>")):
            app.extract_button.click()
        self.assertEqual(app.results.value, "")
        self.assertIsNone(app.session.extraction)
        self.assertTrue(app.calculate_button.disabled)
        self.assertNotIn("<script>", app.status.value)
        self.assertIn("&lt;script&gt;", app.status.value)


if __name__ == "__main__":
    unittest.main()
