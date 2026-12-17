from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tja_playlister_analysis import ANALYZER_VERSION, SCHEMA_VERSION, analyze_tja_file
from tja_playlister_analysis_store import AnalysisStoreError, TjaAnalysisStore


class TjaAnalysisStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.songs = self.root / "Songs"
        self.songs.mkdir()
        self.analysis_dir = self.root / "tja_analysis"
        self.store = TjaAnalysisStore(self.analysis_dir, self.songs)
        self.chart = self.songs / "Pack A" / "Song.tja"
        self.chart.parent.mkdir(parents=True)
        self.chart.write_text(
            "TITLE:Store Fixture\nBPM:120\nCOURSE:Oni\nLEVEL:9\n#START\n1000,\n#END\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _analyze(self, path: Path | None = None) -> dict:
        return analyze_tja_file(path or self.chart)

    def test_record_path_is_deterministic_and_scoped_to_physical_file(self) -> None:
        first = self.store.record_path_for(self.chart)
        self.assertEqual(first, self.store.record_path_for(self.chart))

        duplicate = self.songs / "Pack B" / "Song Copy.tja"
        duplicate.parent.mkdir(parents=True)
        duplicate.write_bytes(self.chart.read_bytes())
        self.assertNotEqual(first, self.store.record_path_for(duplicate))

    def test_save_and_load_round_trip_keeps_json_portable(self) -> None:
        record = self._analyze()
        output = self.store.save_analysis(self.chart, record)

        self.assertTrue(output.is_file())
        saved = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(saved["source"]["relative_path"], "Pack A/Song.tja")
        self.assertNotIn("path", saved["source"])
        self.assertNotIn(str(self.root), output.read_text(encoding="utf-8"))
        self.assertEqual(saved["schema_version"], SCHEMA_VERSION)
        self.assertEqual(saved["analyzer_version"], ANALYZER_VERSION)
        self.assertEqual(saved["courses"][0]["course"], "Oni")

        loaded = self.store.load_current(self.chart)
        self.assertEqual(loaded, saved)

    def test_missing_record_is_a_cache_miss(self) -> None:
        self.assertIsNone(self.store.load_current(self.chart))

    def test_content_change_invalidates_cached_record(self) -> None:
        self.store.save_analysis(self.chart, self._analyze())
        self.chart.write_text(
            "TITLE:Store Fixture\nBPM:120\nCOURSE:Oni\nLEVEL:9\n#START\n1110,\n#END\n",
            encoding="utf-8",
        )
        self.assertIsNone(self.store.load_current(self.chart))

    def test_analyzer_version_change_invalidates_record(self) -> None:
        output = self.store.save_analysis(self.chart, self._analyze())
        data = json.loads(output.read_text(encoding="utf-8"))
        data["analyzer_version"] = ANALYZER_VERSION - 1
        output.write_text(json.dumps(data), encoding="utf-8")
        self.assertIsNone(self.store.load_current(self.chart))

    def test_schema_version_change_invalidates_record(self) -> None:
        output = self.store.save_analysis(self.chart, self._analyze())
        data = json.loads(output.read_text(encoding="utf-8"))
        data["schema_version"] = SCHEMA_VERSION - 1
        output.write_text(json.dumps(data), encoding="utf-8")
        self.assertIsNone(self.store.load_current(self.chart))

    def test_malformed_json_is_a_cache_miss(self) -> None:
        output = self.store.record_path_for(self.chart)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("{not valid json", encoding="utf-8")
        self.assertIsNone(self.store.load_current(self.chart))

    def test_save_refuses_analysis_for_different_source_content(self) -> None:
        record = self._analyze()
        self.chart.write_text(self.chart.read_text(encoding="utf-8") + "// edited\n", encoding="utf-8")
        with self.assertRaisesRegex(AnalysisStoreError, "changed after analysis"):
            self.store.save_analysis(self.chart, record)

    def test_save_refuses_payload_with_invalid_fingerprint(self) -> None:
        record = self._analyze()
        record["source"]["sha256"] = "not-a-hash"
        with self.assertRaisesRegex(AnalysisStoreError, "valid source SHA-256"):
            self.store.save_analysis(self.chart, record)

    def test_chart_outside_songs_root_is_rejected(self) -> None:
        outside = self.root / "outside.tja"
        outside.write_text("#START\n1,\n#END\n", encoding="utf-8")
        with self.assertRaisesRegex(AnalysisStoreError, "outside the configured Songs"):
            self.store.record_path_for(outside)

    def test_non_tja_path_is_rejected(self) -> None:
        other = self.songs / "notes.txt"
        other.write_text("not a TJA", encoding="utf-8")
        with self.assertRaisesRegex(AnalysisStoreError, "must be a .tja"):
            self.store.record_path_for(other)

    def test_save_creates_directory_and_leaves_no_temporary_files(self) -> None:
        self.assertFalse(self.analysis_dir.exists())
        output = self.store.save_analysis(self.chart, self._analyze())
        self.assertTrue(output.is_file())
        self.assertEqual(list(self.analysis_dir.glob("*.tmp")), [])
        self.assertEqual(len(list(self.analysis_dir.glob("chart_*.json"))), 1)

    def test_save_replaces_stale_record_at_same_path(self) -> None:
        first_path = self.store.save_analysis(self.chart, self._analyze())
        self.chart.write_text(
            "TITLE:Store Fixture\nBPM:120\nCOURSE:Oni\nLEVEL:9\n#START\n1110,\n#END\n",
            encoding="utf-8",
        )
        self.assertIsNone(self.store.load_current(self.chart))
        second_path = self.store.save_analysis(self.chart, self._analyze())
        self.assertEqual(first_path, second_path)
        self.assertIsNotNone(self.store.load_current(self.chart))
        self.assertEqual(len(list(self.analysis_dir.glob("chart_*.json"))), 1)

    def test_prune_missing_removes_records_for_deleted_sources(self) -> None:
        self.store.save_analysis(self.chart, self._analyze())
        self.chart.unlink()
        self.assertEqual(self.store.prune_missing(), 1)
        self.assertEqual(list(self.analysis_dir.glob("chart_*.json")), [])

    def test_prune_missing_can_use_catalog_path_snapshot(self) -> None:
        self.store.save_analysis(self.chart, self._analyze())
        self.assertEqual(self.store.prune_missing(known_tja_paths=[]), 1)

    def test_prune_missing_preserves_existing_records(self) -> None:
        self.store.save_analysis(self.chart, self._analyze())
        self.assertEqual(self.store.prune_missing(), 0)
        self.assertIsNotNone(self.store.load_current(self.chart))

    def test_prune_missing_does_not_delete_unrecognized_json_or_files(self) -> None:
        self.store.save_analysis(self.chart, self._analyze())
        unrelated = self.analysis_dir / "notes.json"
        unrelated.write_text("{}", encoding="utf-8")
        bad = self.analysis_dir / "chart_not-a-real-record.json"
        bad.write_text("{broken", encoding="utf-8")
        self.assertEqual(self.store.prune_missing(known_tja_paths=[]), 1)
        self.assertTrue(unrelated.exists())
        self.assertTrue(bad.exists())

    def test_invalid_payload_missing_required_fields_is_rejected(self) -> None:
        with self.assertRaisesRegex(AnalysisStoreError, "missing required fields"):
            self.store.save_analysis(self.chart, {"source": {}})


if __name__ == "__main__":
    unittest.main()
