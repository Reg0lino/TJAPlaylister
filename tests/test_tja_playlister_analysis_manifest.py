from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tja_playlister_analysis import ANALYZER_VERSION, SCHEMA_VERSION
from tja_playlister_analysis_manifest import MANIFEST_VERSION, update_analysis_manifest


class AnalysisManifestTests(unittest.TestCase):
    def test_manifest_records_versions_cache_coverage_and_latest_run(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            analysis_dir = root / "tja_analysis"
            (analysis_dir / "chart_example.json").parent.mkdir(parents=True)
            (analysis_dir / "chart_example.json").write_text("{}", encoding="utf-8")
            path = update_analysis_manifest(
                analysis_dir,
                root,
                mode="pattern_finder",
                scope_label="Entire library",
                logical_song_count=12,
                summary={"chart_files": 18, "analyzed_files": 18, "cached_files": 14, "error_files": 0, "course_count": 42},
            )
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(path.name, "analysis_manifest.json")
            self.assertEqual(data["manifest_version"], MANIFEST_VERSION)
            self.assertEqual(data["schema_version"], SCHEMA_VERSION)
            self.assertEqual(data["analyzer_version"], ANALYZER_VERSION)
            self.assertEqual(data["cached_record_count"], 1)
            self.assertEqual(data["last_pattern_finder_scan"]["chart_files"], 18)
            self.assertEqual(data["last_run"]["logical_song_count"], 12)

    def test_single_song_run_does_not_erase_last_pattern_finder_scan(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = update_analysis_manifest(
                root / "tja_analysis", root,
                mode="pattern_finder", scope_label="Current playlist",
                summary={"chart_files": 7}, logical_song_count=5,
            )
            update_analysis_manifest(
                root / "tja_analysis", root,
                mode="single_song_dna", scope_label="Single-song DNA",
                summary={"chart_files": 2, "cached_files": 2}, logical_song_count=1,
            )
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["last_pattern_finder_scan"]["chart_files"], 7)
            self.assertEqual(data["last_single_song_analysis"]["chart_files"], 2)
            self.assertEqual(data["last_run"]["mode"], "single_song_dna")

    def test_manifest_write_replaces_existing_file_with_valid_json(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            analysis_dir = root / "tja_analysis"
            analysis_dir.mkdir()
            manifest = analysis_dir / "analysis_manifest.json"
            manifest.write_text("not json", encoding="utf-8")
            update_analysis_manifest(
                analysis_dir, root,
                mode="pattern_finder", scope_label="Selected catalog tracks",
                summary={"chart_files": 3}, logical_song_count=3,
            )
            data = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(data["last_run"]["scope_label"], "Selected catalog tracks")
            self.assertFalse(list(analysis_dir.glob("*.tmp")))


if __name__ == "__main__":
    unittest.main()
