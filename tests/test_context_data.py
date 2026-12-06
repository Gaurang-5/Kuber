"""Offline collection and audits for the independent macro context series."""

import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_data import check_factor, check_fred_cache
import collect_context


class OfflineCollectionTests(unittest.TestCase):
    def test_rebuild_uses_cached_observations_including_holidays(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            root = Path(directory)
            raw = root / "data/raw"
            raw.mkdir(parents=True)
            # Only workbook formats unrelated to these channels are stubbed.
            (raw / "gpr_export.xls").touch()
            (raw / "census_housing_starts.xlsx").touch()
            stack.enter_context(patch.object(collect_context, "parse_gpr", return_value=[{"month": "1900-01", "gpr_historical": 74.0}]))
            stack.enter_context(patch.object(collect_context, "parse_housing", return_value=[{"month": "1959-01", "starts_nsa_thousands": 94.0}]))
            (raw / "fdic_failed_banks.csv").write_text("Bank Name,City,State,Cert,Acquiring Institution,Closing Date,Fund\nBank,City,CA,123,Trust,22-Jul-24,1\n")
            for series, records in {
                    "BAMLH0A0HYM2": "2024-12-24,2.91\n2024-12-25,.\n",
                    "DTWEXBGS": "2024-12-24,123.1\n2024-12-25,\n",
                    "USREC": "2020-04-01,1\n2020-05-01,0\n"}.items():
                (raw / f"fred_{series}.csv").write_text(f"observation_date,{series}\n{records}")
            workbook = openpyxl.Workbook()
            sheet = workbook.active
            sheet.title = "US GLD Historical Archive"
            for row in (("Date", "Closing Price"), ("18-Nov-2004", 44.38), ("25-Nov-2004", "US Holiday")):
                sheet.append(row)
            workbook.save(raw / "spdr_gld_archive.xlsx")
            workbook.close()

            stack.enter_context(patch("urllib.request.urlopen", side_effect=AssertionError("Offline collection attempted network access")))
            manifest = collect_context.collect(offline=True, root=root)
            for name, missing in (("BAMLH0A0HYM2", 1), ("DTWEXBGS", 1), ("USREC", 0), ("gold", 1)):
                with self.subTest(series=name):
                    metadata = manifest["outputs"][name]
                    self.assertEqual((metadata["rows"], metadata["missing_rows"]), (2, missing))
                    summary = check_factor(root / metadata["path"], name)
                    self.assertEqual(summary["missing_rows"], missing)
            self.assertEqual((root / manifest["outputs"]["gold"]["path"]).read_text().splitlines(),
                             ["date,value", "2004-11-18,44.38", "2004-11-25,"])

            (raw / "fred_DTWEXBGS.csv").unlink()
            with self.assertRaisesRegex(FileNotFoundError, "DTWEXBGS"):
                collect_context.collect(offline=True, root=root)


class ContextAuditTests(unittest.TestCase):
    def test_fred_rejects_dropped_or_imputed_observations(self):
        with tempfile.TemporaryDirectory() as directory:
            raw = Path(directory) / "raw.csv"
            raw.write_text("observation_date,BAMLH0A0HYM2\n2024-12-24,2.9\n2024-12-25,.\n2024-12-26,3.0\n")
            path = Path(directory) / "normalized.csv"
            original = "date,value\n2024-12-24,2.9\n2024-12-25,\n2024-12-26,3.0\n"
            path.write_text(original)
            check_fred_cache(raw, path, "BAMLH0A0HYM2")
            self.assertEqual(check_factor(path, "BAMLH0A0HYM2")["missing_rows"], 1)
            for replacement in ("", "2024-12-25,2.9\n"):
                with self.subTest(replacement=replacement):
                    path.write_text(original.replace("2024-12-25,\n", replacement))
                    with self.assertRaises(ValueError):
                        check_fred_cache(raw, path, "BAMLH0A0HYM2")

    def test_recession_indicator_requires_a_monthly_binary_series(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "usrec.csv"
            first = "date,value\n2020-04-01,1\n"
            path.write_text(first + "2020-05-01,0\n")
            self.assertEqual(check_factor(path, "USREC")["observed_rows"], 2)
            for invalid in ("2020-05-01,2", "2020-05-01,nan", "2020-06-01,0", "2020-04-02,0"):
                with self.subTest(row=invalid):
                    path.write_text(first + invalid + "\n")
                    with self.assertRaises(ValueError):
                        check_factor(path, "USREC")
