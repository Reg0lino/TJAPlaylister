from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tja_playlister_analysis import analyze_tja_text
from tja_playlister_chart_dna import analyze_chart_paths, iter_analyzed_chart_paths
from tja_playlister_chart_dna_tags import classify_chart_metrics
from tja_playlister_pattern_finder import (
    analyze_library_patterns,
    build_pattern_finder_index,
    calibrate_library_density,
    load_density_calibration,
    save_density_calibration,
)


def occurrence(start_measure: int, start_slot: int, signature: str = "DKD") -> dict:
    return {
        "signature": signature,
        "start_measure": start_measure,
        "start_slot": start_slot,
        "end_measure": start_measure,
        "end_slot": start_slot + 2,
        "start_beat": float(start_slot),
        "end_beat": float(start_slot + 2),
        "intervals_beats": [1.0, 1.0],
        "intervals_seconds": [0.5, 0.5],
        "context_before": ["D"],
        "context_after": ["K"],
    }


def metrics(patterns=None, occurrences=None, average_nps=2.0):
    patterns = patterns or {"DKD": 2}
    occurrences = occurrences or [occurrence(1, 0), occurrence(2, 3)]
    return {
        "notes": {"total_hits": 20},
        "density": {"average_nps": average_nps},
        "streams": {
            "triple_patterns": patterns,
            "quad_patterns": {},
            "triple_occurrences": occurrences,
            "quad_occurrences": [],
        },
    }


def chart_result(path: str, *, title: str | None = None, metric=None, courses=None, cached=False):
    return {
        "source_path": path,
        "cached": cached,
        "error": "",
        "analysis": {
            "metadata": {"title": title or Path(path).stem, "artist_candidate": "Test Artist"},
            "courses": courses if courses is not None else [{
                "course": "Oni", "course_raw": "Oni", "level": 9,
                "common": metric or metrics(), "branch_sections": [],
            }],
        },
    }


class PatternFinderIndexTests(unittest.TestCase):
    def test_big_and_small_note_sizes_aggregate_as_the_same_rhythm(self):
        small = analyze_tja_text("""TITLE:Small Don Chart\nBPM:120\nCOURSE:Oni\nLEVEL:9\n#START\n1111,\n#END\n""")
        big = analyze_tja_text("""TITLE:Big Don Chart\nBPM:120\nCOURSE:Oni\nLEVEL:9\n#START\n3333,\n#END\n""")
        index = build_pattern_finder_index([
            {"source_path": "Small Don.tja", "cached": False, "error": "", "analysis": small},
            {"source_path": "Big Don.tja", "cached": False, "error": "", "analysis": big},
        ])
        pattern = next(item for item in index["patterns"] if item["kind"] == "Quads" and item["signature"] == "DDDD")
        self.assertEqual(pattern["count"], 2)
        self.assertEqual(pattern["chart_count"], 2)
        self.assertEqual(pattern["match_count"], 2)

    def test_aggregates_signature_count_and_physical_chart_count(self):
        first = chart_result("Pack A/Chart.tja", metric=metrics({"DKD": 3}, [occurrence(1, 0)]))
        second = chart_result("Pack B/Chart copy.tja", metric=metrics({"DKD": 5}, [occurrence(2, 4)]), cached=True)
        index = build_pattern_finder_index([first, second])
        pattern = next(item for item in index["patterns"] if item["signature"] == "DKD")
        self.assertEqual(pattern["count"], 8)
        self.assertEqual(pattern["chart_count"], 2)
        self.assertEqual(pattern["match_count"], 2)
        self.assertEqual(index["summary"]["analyzed_files"], 2)
        self.assertEqual(index["summary"]["cached_files"], 1)

    def test_identical_titles_in_different_folders_remain_separate(self):
        results = [
            chart_result("Pack A/Same Title.tja"),
            chart_result("Pack B/Same Title.tja"),
        ]
        index = build_pattern_finder_index(results)
        pattern = next(item for item in index["patterns"] if item["signature"] == "DKD")
        self.assertEqual(pattern["chart_count"], 2)
        self.assertEqual({row["source_path"] for row in pattern["charts"]}, {
            "Pack A/Same Title.tja", "Pack B/Same Title.tja",
        })

    def test_branch_paths_are_indexed_independently_from_shared_path(self):
        course = {
            "course": "Oni", "level": 10,
            "common": metrics({"DDD": 1}, [occurrence(1, 0, "DDD")]),
            "branch_sections": [{
                "index": 1,
                "continuation_clock_branch": "M",
                "branches": {
                    "N": {"metrics": metrics({"DKD": 2}, [occurrence(3, 1)])},
                    "E": {"metrics": metrics({"KKK": 4}, [occurrence(5, 2, "KKK")])},
                    "M": {"metrics": metrics({"DKD": 6}, [occurrence(7, 3)])},
                },
            }],
        }
        index = build_pattern_finder_index([chart_result("Branch.tja", courses=[course])])
        by_signature = {item["signature"]: item for item in index["patterns"]}
        self.assertEqual(by_signature["DKD"]["count"], 8)
        matches = by_signature["DKD"]["charts"]
        self.assertEqual({row["scope"] for row in matches}, {
            "SECTION 1 · NORMAL", "SECTION 1 · MASTER",
        })
        self.assertEqual(by_signature["DDD"]["charts"][0]["scope"], "SHARED + M CONTINUATION")

    def test_duplicate_course_entries_in_one_physical_file_remain_distinct(self):
        first = {
            "course": "Oni", "course_index": 0, "level": 9,
            "common": metrics({"DKD": 2}, [occurrence(1, 0)]), "branch_sections": [],
        }
        second = {
            "course": "Oni", "course_index": 1, "level": 10,
            "common": metrics({"DKD": 3}, [occurrence(2, 0)]), "branch_sections": [],
        }
        index = build_pattern_finder_index([chart_result("Dual Course.tja", courses=[first, second])])
        pattern = next(item for item in index["patterns"] if item["signature"] == "DKD")
        self.assertEqual(pattern["count"], 5)
        self.assertEqual(pattern["chart_count"], 1)
        self.assertEqual(pattern["match_count"], 2)
        self.assertEqual({row["course_index"] for row in pattern["charts"]}, {0, 1})

    def test_zero_based_parser_slots_are_displayed_one_based(self):
        result = chart_result("Chart.tja", metric=metrics(
            {"DKD": 1}, [occurrence(4, 0)]
        ))
        index = build_pattern_finder_index([result])
        sample = index["patterns"][0]["charts"][0]["sample_occurrences"][0]
        self.assertEqual(sample["start_slot"], 1)
        self.assertEqual(sample["start_measure"], 4)
        self.assertNotIn("end_slot", sample)

    def test_each_match_caps_sample_positions_without_truncating_counts(self):
        values = [occurrence(i, i) for i in range(1, 20)]
        result = chart_result("Many.tja", metric=metrics({"DKD": 19}, values))
        index = build_pattern_finder_index([result])
        pattern = index["patterns"][0]
        self.assertEqual(pattern["count"], 19)
        self.assertEqual(len(pattern["charts"][0]["sample_occurrences"]), 4)

    def test_pattern_results_sort_by_total_occurrences(self):
        source = chart_result("Sort.tja", metric=metrics(
            {"DKD": 1, "DDD": 12, "KKK": 5},
            [occurrence(1, 0, "DKD"), occurrence(2, 0, "DDD"), occurrence(3, 0, "KKK")],
        ))
        index = build_pattern_finder_index([source])
        self.assertEqual([row["signature"] for row in index["patterns"]], ["DDD", "KKK", "DKD"])

    def test_errors_are_isolated_and_summarized(self):
        bad = {"source_path": "Bad.tja", "cached": False, "analysis": None, "error": "unreadable"}
        good = chart_result("Good.tja")
        index = build_pattern_finder_index([bad, good])
        self.assertEqual(index["summary"]["error_files"], 1)
        self.assertEqual(index["summary"]["analyzed_files"], 1)
        self.assertEqual(index["errors"][0]["source_path"], "Bad.tja")

    def test_index_is_json_serializable(self):
        index = build_pattern_finder_index([chart_result("Chart.tja")])
        encoded = json.dumps(index, ensure_ascii=False, allow_nan=False)
        self.assertIn("DKD", encoded)


class LibraryDensityCalibrationTests(unittest.TestCase):
    def density_results(self, values):
        return [chart_result(f"Chart {i}.tja", metric=metrics(average_nps=value)) for i, value in enumerate(values)]

    def test_tertile_calibration_uses_all_valid_path_samples(self):
        profile = calibrate_library_density(self.density_results([1, 2, 3, 4, 5, 6]))
        self.assertTrue(profile["enabled"])
        self.assertEqual(profile["sample_count"], 6)
        self.assertAlmostEqual(profile["low_upper_nps"], 2.6667, places=3)
        self.assertAlmostEqual(profile["medium_upper_nps"], 4.3333, places=3)

    def test_calibration_is_disabled_for_sparse_or_constant_samples(self):
        self.assertFalse(calibrate_library_density(self.density_results([1, 2]))["enabled"])
        self.assertFalse(calibrate_library_density(self.density_results([2, 2, 2, 2]))["enabled"])

    def test_calibration_persists_and_is_scoped_to_songs_root(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            songs = base / "Songs"
            songs.mkdir()
            analysis = base / "tja_analysis"
            profile = calibrate_library_density(self.density_results([1, 2, 3, 4, 5, 6]))
            save_density_calibration(analysis, songs, profile)
            self.assertEqual(load_density_calibration(analysis, songs), profile)
            self.assertIsNone(load_density_calibration(analysis, base / "Other Songs"))

    def test_classifier_applies_low_medium_and_high_density_labels(self):
        calibration = {
            "enabled": True, "low_upper_nps": 2.0, "medium_upper_nps": 4.0,
            "sample_count": 300, "method": "tertiles",
        }
        def labels(value):
            data = metrics(average_nps=value)
            return {tag["label"] for tag in classify_chart_metrics(data, calibration)}
        self.assertIn("Low Density", labels(1.5))
        self.assertIn("Medium Density", labels(3.0))
        self.assertIn("High Density", labels(5.0))

    def test_per_chart_analysis_uses_saved_library_calibration_without_reparsing(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            songs = base / "Songs"
            songs.mkdir()
            chart = songs / "Chart.tja"
            chart.write_text(
                "TITLE:Calibrated\nBPM:120\nCOURSE:Oni\nLEVEL:9\n#START\n1111,\n#END\n",
                encoding="utf-8",
            )
            analysis = base / "tja_analysis"
            calibration = {
                "enabled": True, "low_upper_nps": 1.0, "medium_upper_nps": 3.0,
                "sample_count": 10, "method": "test tertiles",
            }
            save_density_calibration(analysis, songs, calibration)
            first = analyze_chart_paths([chart], songs, analysis)
            self.assertFalse(first[0]["cached"])
            labels = {item["label"] for item in first[0]["analysis"]["courses"][0]["tags"]}
            self.assertIn("Medium Density", labels)
            second = analyze_chart_paths([chart], songs, analysis)
            self.assertTrue(second[0]["cached"])
            self.assertIn("Medium Density", {item["label"] for item in second[0]["analysis"]["courses"][0]["tags"]})

    def test_whole_library_wrapper_saves_calibration_and_returns_pattern_index(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            songs = base / "Songs"
            songs.mkdir()
            charts = []
            for index, note_line in enumerate(("1111,", "111111,", "11111111,"), start=1):
                chart = songs / f"Chart {index}.tja"
                chart.write_text(
                    "BPM:120\nCOURSE:Oni\nLEVEL:9\n#START\n" + note_line + "\n#END\n",
                    encoding="utf-8",
                )
                charts.append(chart)
            analysis = base / "tja_analysis"
            original_sources = [chart.read_bytes() for chart in charts]
            index = analyze_library_patterns(charts, songs, analysis, iter_analyzed_chart_paths)
            self.assertEqual(index["summary"]["analyzed_files"], 3)
            self.assertEqual(index["summary"]["cached_files"], 0)
            self.assertTrue((analysis / "density_calibration.json").is_file())
            self.assertEqual(index["density_calibration"]["sample_count"], 3)
            self.assertEqual([chart.read_bytes() for chart in charts], original_sources)

            cached_index = analyze_library_patterns(charts, songs, analysis, iter_analyzed_chart_paths)
            self.assertEqual(cached_index["summary"]["analyzed_files"], 3)
            self.assertEqual(cached_index["summary"]["cached_files"], 3)


if __name__ == "__main__":
    unittest.main()
