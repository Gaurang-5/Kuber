"""Phase 1 ingestion tests. Fixtures are synthetic. No network and no private files."""

from __future__ import annotations

import json
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
import unittest

from kuber.ingestion.adapters.fred import FredAdapter
from kuber.ingestion.adapters.french import FrenchAdapter
from kuber.ingestion.adapters.tiingo import TiingoPriceAdapter
from kuber.ingestion.catalog import default_bindings
from kuber.ingestion.content_store import ContentStore, CorruptionError, UnsafePath, resolve_inside, sha256_bytes
from kuber.ingestion.contracts import ColumnSpec, DatasetDefinition, SchemaSpec, SourceIdentity
from kuber.ingestion.legacy_bridge import PARSER_VERSION
from kuber.ingestion.manager import IngestionManager
from kuber.ingestion.versions import legacy_integrity


CLOCK = datetime(2026, 12, 6, 2, 0, tzinfo=timezone.utc)
FRED_TEXT = "observation_date,DCOILWTICO\n2020-04-17,18.27\n2020-04-20,-36.98\n"
FRENCH_CSV = (
    "header line the parser skips\n"
    ",Mkt-RF,SMB,HML,RF\n"
    "19260710,    0.10,    0.20,   -0.30,    0.01\n"
    "19260712,    0.50,    0.00,    0.00,    0.01\n"
)


def _definition(dataset_id: str, relative: str, columns: tuple[ColumnSpec, ...], frequency: str, field: str, adapter: str) -> DatasetDefinition:
    return DatasetDefinition(
        dataset_id=dataset_id,
        description=f"fixture {dataset_id}",
        source=SourceIdentity("fixture", "test", relative, None),
        schema=SchemaSpec("schema-1", frequency, field, columns),
        adapter=adapter,
        parser_version=PARSER_VERSION,
    )


def _fred_definition(dataset_id: str = "fred.wti", relative: str = "data/raw/fred_DCOILWTICO.csv") -> DatasetDefinition:
    return _definition(
        dataset_id, relative,
        (
            ColumnSpec("date", "ISO calendar date", "observation date"),
            ColumnSpec("value", "USD per barrel", "WTI price; negative values are kept"),
        ),
        "daily", "date", "fred",
    )


class StoreTests(unittest.TestCase):
    def test_identical_bytes_share_one_object_and_one_byte_changes_the_hash(self):
        root = Path(self._temp())
        store = ContentStore(root)
        source = root / "sample.txt"
        source.write_bytes(b"abc")
        first = store.put_file(source)
        second = store.put_file(source)
        self.assertEqual(first, second)
        self.assertEqual(store.list_digests(), [first])
        self.assertEqual(store.get(first), b"abc")
        changed = sha256_bytes(b"abd")
        self.assertNotEqual(first, changed)
        self.assertEqual(store.put_bytes(b"abd"), changed)
        self.assertEqual(len(store.list_digests()), 2)

    def test_corrupt_object_is_detected_and_partial_files_are_not_artifacts(self):
        root = Path(self._temp())
        store = ContentStore(root)
        digest = store.put_bytes(b"intact")
        target = store.object_path(digest)
        target.write_bytes(b"tampered")
        with self.assertRaises(CorruptionError):
            store.get(digest)
        partial = store.staging / "left-behind.partial"
        partial.write_bytes(b"incomplete")
        self.assertEqual(store.cleanup_incomplete(), 1)
        self.assertFalse(partial.exists())
        self.assertNotIn("left-behind.partial", store.list_digests())

    def test_unsafe_paths_are_rejected(self):
        root = Path(self._temp())
        with self.assertRaises(UnsafePath):
            resolve_inside(root, "../outside.txt")
        with self.assertRaises(UnsafePath):
            resolve_inside(root, "/etc/passwd")

    def _temp(self) -> str:
        import tempfile
        return tempfile.mkdtemp()


class IngestionTests(unittest.TestCase):
    def test_negative_wti_frequencies_unknown_times_and_idempotent_repeat(self):
        project, platform = self._roots()
        raw = project / "data" / "raw" / "fred_DCOILWTICO.csv"
        raw.parent.mkdir(parents=True)
        raw.write_text(FRED_TEXT, encoding="utf-8")
        old_stamp = 631152000  # 1990-01-01, and it must not become a publication time
        import os
        os.utime(raw, (old_stamp, old_stamp))
        before = raw.read_bytes()
        manager = IngestionManager(project, platform, [(_fred_definition(), FredAdapter("DCOILWTICO"))], clock=lambda: CLOCK)
        first = manager.ingest("fred.wti")
        second = manager.ingest("fred.wti")
        self.assertEqual(first.status, "success")
        self.assertTrue(first.created_new_version)
        self.assertTrue(first.parsed)
        self.assertIsNone(first.publication_time)
        self.assertIsNone(first.retrieval_time)
        self.assertEqual(first.frequency, "daily")
        self.assertIn(b"-36.98", manager.store.get(first.normalized_hash))
        self.assertFalse(second.created_new_version)
        self.assertTrue(second.parsed)
        self.assertEqual(second.version_id, first.version_id)
        self.assertEqual(manager.registry.version_count("fred.wti"), 1)
        self.assertEqual(manager.registry.run_count("fred.wti"), 2)
        self.assertEqual(len(manager.store.list_digests()), 2)
        self.assertEqual(raw.read_bytes(), before)
        described = manager.registry.describe("fred.wti")
        self.assertEqual(described["frequency"], "daily")
        self.assertIsNone(described["publication_time"])
        self.assertEqual(described["columns"][1]["unit"], "USD per barrel")

    def test_changed_content_keeps_the_earlier_version(self):
        project, platform = self._roots()
        path = project / "data" / "raw" / "fred_DCOILWTICO.csv"
        path.parent.mkdir(parents=True)
        path.write_text(FRED_TEXT, encoding="utf-8")
        manager = IngestionManager(project, platform, [(_fred_definition(), FredAdapter("DCOILWTICO"))], clock=lambda: CLOCK)
        first = manager.ingest("fred.wti")
        path.write_text(FRED_TEXT + "2020-04-21,13.64\n", encoding="utf-8")
        second = manager.ingest("fred.wti")
        self.assertNotEqual(first.raw_hash, second.raw_hash)
        self.assertEqual(second.version_number, 2)
        earlier = manager.registry.get_version("fred.wti", 1)
        self.assertEqual(earlier.raw_hash, first.raw_hash)
        self.assertEqual(manager.store.get(earlier.raw_hash), FRED_TEXT.encode())

    def test_same_bytes_under_two_datasets_are_stored_once(self):
        project, platform = self._roots()
        path = project / "data" / "raw" / "fred_DCOILWTICO.csv"
        path.parent.mkdir(parents=True)
        path.write_text(FRED_TEXT, encoding="utf-8")
        other = _fred_definition("fred.wti_copy", "data/raw/fred_DCOILWTICO.csv")
        manager = IngestionManager(
            project, platform,
            [(_fred_definition(), FredAdapter("DCOILWTICO")), (other, FredAdapter("DCOILWTICO"))],
            clock=lambda: CLOCK,
        )
        left = manager.ingest("fred.wti")
        right = manager.ingest("fred.wti_copy")
        self.assertEqual(left.raw_hash, right.raw_hash)
        self.assertNotEqual(left.version_id, right.version_id)
        self.assertEqual(manager.store.list_digests().count(left.raw_hash), 1)

    def test_missing_source_and_failed_parse_do_not_publish_a_version(self):
        project, platform = self._roots()
        manager = IngestionManager(project, platform, [(_fred_definition(), FredAdapter("DCOILWTICO"))], clock=lambda: CLOCK)
        missing = manager.ingest("fred.wti")
        self.assertEqual(missing.status, "unavailable")
        self.assertEqual(manager.registry.version_count(), 0)
        bad = project / "data" / "raw" / "fred_DCOILWTICO.csv"
        bad.parent.mkdir(parents=True)
        bad.write_text("observation_date,OTHER\n2020-04-20,1\n", encoding="utf-8")
        failed = manager.ingest("fred.wti")
        self.assertEqual(failed.status, "failed")
        self.assertTrue(failed.raw_retained)
        self.assertIsNone(failed.version_id)
        self.assertEqual(manager.registry.version_count("fred.wti"), 0)
        self.assertTrue(manager.store.has(failed.raw_hash))

    def test_french_saturday_is_preserved_and_returns_are_decimal(self):
        project, platform = self._roots()
        archive = project / "data" / "raw" / "french_factors_daily.zip"
        archive.parent.mkdir(parents=True)
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("factors.csv", FRENCH_CSV)
        definition = _definition(
            "french.market_daily", "data/raw/french_factors_daily.zip",
            (
                ColumnSpec("date", "ISO calendar date", "French session"),
                ColumnSpec("market_return_decimal", "decimal fraction", "not an ETF price"),
                ColumnSpec("market_excess_return_decimal", "decimal fraction", "excess return"),
                ColumnSpec("risk_free_return_decimal", "decimal fraction", "risk free"),
                ColumnSpec("smb_decimal", "decimal fraction", "smb"),
                ColumnSpec("hml_decimal", "decimal fraction", "hml"),
            ),
            "daily", "date", "french",
        )
        manager = IngestionManager(project, platform, [(definition, FrenchAdapter("market"))], clock=lambda: CLOCK)
        result = manager.ingest("french.market_daily")
        self.assertEqual(result.status, "success", result.error)
        text = manager.store.get(result.normalized_hash).decode()
        self.assertIn("1926-07-10", text)
        self.assertEqual(date(1926, 7, 10).weekday(), 5)
        self.assertIn("0.0011", text)
        self.assertEqual(result.frequency, "daily")

    def test_default_catalog_keeps_distinct_meanings(self):
        found = {definition.dataset_id: definition for definition, _adapter in default_bindings()}
        self.assertEqual(found["shiller.monthly"].frequency, "monthly")
        self.assertEqual(found["tiingo.etf.spy"].frequency, "daily")
        self.assertNotEqual(found["shiller.monthly"].dataset_id, found["tiingo.etf.spy"].dataset_id)
        self.assertNotEqual(found["french.market_daily"].dataset_id, found["tiingo.etf.spy"].dataset_id)
        dgs = found["fred.dgs10"]
        self.assertEqual(dgs.schema.columns[1].unit, "percent")
        french = found["french.market_daily"]
        self.assertEqual(french.schema.columns[1].unit, "decimal fraction")
        gpr = found["gpr.monthly"]
        historical = next(column for column in gpr.schema.columns if column.name == "gpr_historical")
        modern = next(column for column in gpr.schema.columns if column.name == "gpr_modern")
        self.assertNotEqual(historical.description, modern.description)
        self.assertIsNone(found["fred.wti"].publication_time)
        self.assertIn("fred.hy_oas", found)
        self.assertIn("spdr.gld", found)

    def test_tiingo_adapter_rejects_a_bad_payload_without_network(self):
        root = Path(self._temp_dir())
        path = root / "prices.json"
        path.write_text("[]", encoding="utf-8")
        with self.assertRaises(Exception):
            TiingoPriceAdapter("SPY").parse(path)

    def test_legacy_mismatch_is_reported_and_not_registered(self):
        project = Path(self._temp_dir())
        processed = project / "data" / "processed"
        processed.mkdir(parents=True)
        (processed / "scenario_response_daily.csv").write_text("shock_date,ticker\n", encoding="utf-8")
        (processed / "etf_prices_daily_1999_present.csv").write_text("ok\n", encoding="utf-8")
        (processed / "fred_DCOILWTICO.csv").write_text("newer\n", encoding="utf-8")
        (processed / "fred_DGS10.csv").write_text("newer\n", encoding="utf-8")
        (processed / "fred_VIXCLS.csv").write_text("newer\n", encoding="utf-8")
        quality = {
            "input_sha256": {
                "etf_prices_daily_1999_present.csv": "36f76ed18e14a5a57166401e8db26dc4b2b46b0830db2ec362537a708de41fcf",
                "fred_DCOILWTICO.csv": "524d280843f20968a3e32be64781193a73f75a2b474b5aa4a1a617d7a3f7cc6c",
                "fred_DGS10.csv": "c6b40b03fada4bc30610068d5df5e0744061d3ad04a243926fd3db31c86e0437",
                "fred_VIXCLS.csv": "275cad7a133b665ba0c9501f48591c855ddbe128af3628a68724e6a2d02d6be7",
            },
            "output_sha256": "3d31123ee357a36afca3cf23192f4e7ca42d20a1dcab9d4832594fc43811c78f",
        }
        quality_path = processed / "scenario_response_quality.json"
        before = json.dumps(quality)
        quality_path.write_text(before, encoding="utf-8")
        # The ETF fixture is not the recorded file, so it is also an unavailable historical hash.
        (processed / "etf_prices_daily_1999_present.csv").write_text("different\n", encoding="utf-8")
        report = legacy_integrity(project, quality_path)
        self.assertFalse(report["output_matches_record"])
        statuses = {item["name"]: item["status"] for item in report["dependencies"]}
        self.assertEqual(statuses["fred_DCOILWTICO.csv"], "historical_reference_bytes_unavailable")
        self.assertFalse(any(item["registered_as_platform_artifact"] for item in report["dependencies"]))
        self.assertFalse(report["registered_as_platform_artifact"])
        self.assertEqual(quality_path.read_text(encoding="utf-8"), before)

    def _roots(self) -> tuple[Path, Path]:
        import tempfile
        parent = Path(tempfile.mkdtemp())
        return parent / "project", parent / "platform"

    def _temp_dir(self) -> str:
        import tempfile
        return tempfile.mkdtemp()


if __name__ == "__main__":
    unittest.main()
