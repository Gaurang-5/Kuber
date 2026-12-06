"""Phase 0 checks: legacy imports still resolve, and scaffold dirs stay empty of engines."""

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evaluate_baseline  # noqa: E402


class LegacyPathTests(unittest.TestCase):
    def test_script_root_is_the_repository(self):
        self.assertEqual(evaluate_baseline.ROOT, ROOT)
        self.assertEqual(evaluate_baseline.category(20, 0), "oil_ge_p3|yield_m5_p5")
        self.assertEqual(evaluate_baseline.category(4, 0), evaluate_baseline.category(20, 0))

    def test_symlinks_point_at_scripts(self):
        links = list((ROOT / "legacy").rglob("*.py"))
        self.assertGreaterEqual(len(links), 23)
        for link in links:
            self.assertTrue(link.is_symlink(), link)
            target = link.resolve()
            self.assertEqual(target.parent, ROOT / "scripts")
            self.assertTrue(target.is_file())

    def test_scaffold_readmes_do_not_define_engines(self):
        self.assertTrue((ROOT / "kuber" / "ingestion" / "manager.py").is_file())
        self.assertTrue((ROOT / "kuber" / "orchestration" / "graph.py").is_file())
        self.assertTrue((ROOT / "pipelines" / "financial_demo.py").is_file())
        for rel in (
            "kuber/quality", "kuber/ml",
            "kuber/temporal", "kuber/storage", "kuber/lineage", "kuber/api",
            "dashboard", "benchmarks",
        ):
            readme = ROOT / rel / "README.md"
            self.assertTrue(readme.is_file(), rel)
            py_files = list((ROOT / rel).rglob("*.py"))
            self.assertEqual(py_files, [], rel)
            text = readme.read_text()
            lowered = text.lower()
            self.assertIn("placeholder", lowered)
            self.assertIn("no ", lowered)
