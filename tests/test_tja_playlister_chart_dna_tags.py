from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tja_playlister_chart_dna import analyze_chart_paths

from tja_playlister_chart_dna_tags import TAG_RULES_VERSION, build_dense_passages, classify_chart_metrics


def metrics(**overrides):
    base = {
        "notes": {
            "total_hits": 100, "small_don": 45, "small_ka": 35,
            "big_don": 10, "big_ka": 10, "don_total": 55, "ka_total": 45,
            "don_ratio": 0.55, "ka_ratio": 0.45, "big_ratio": 0.20,
        },
        "streams": {
            "triples": 20, "quads": 12, "triple_rate_per_100_hits": 20.0,
            "quad_rate_per_100_hits": 12.0, "longest_run": 10,
            "long_stream_count": 2,
            "triple_patterns": {"DKD": 12, "DDK": 8},
            "quad_patterns": {"DKDK": 8, "DDKK": 4},
            "run_length_histogram": {"3": 8, "4": 4, "5": 2, "10": 1},
        },
        "density": {"average_measure_nps": 4.0, "maximum_measure_nps": 8.0},
        "timing": {
            "measure_count": 16, "bpm_changes": 2, "scroll_changes": 1,
            "gogo_blocks": 3,
        },
        "special_notes": {"rolls": 4, "big_rolls": 2, "balloons": 3, "kusudama": 1},
    }
    for key, value in overrides.items():
        base[key] = value
    return base


class ChartDnaTagTests(unittest.TestCase):
    def labels(self, data):
        return {tag["label"]: tag for tag in classify_chart_metrics(data)}

    def test_rules_version_is_explicit_and_each_tag_is_explainable(self):
        result = classify_chart_metrics(metrics())
        self.assertTrue(result)
        self.assertTrue(all(tag["rules_version"] == TAG_RULES_VERSION for tag in result))
        self.assertTrue(all(tag["group"] and tag["reason"] and isinstance(tag["evidence"], dict) for tag in result))

    def test_alternating_tag_uses_overlapping_pattern_frequencies(self):
        result = self.labels(metrics(streams={
            "triple_patterns": {"DKD": 8, "KDK": 4},
            "quad_patterns": {"DKDK": 4},
        }))
        self.assertIn("Alternating", result)
        self.assertEqual(result["Alternating"]["evidence"]["alternating_windows"], 16)

    def test_repeated_hits_tag_is_color_aware_and_keeps_big_notes(self):
        result = self.labels(metrics(streams={
            "triple_patterns": {"DDD": 8, "KKK": 2},
            "quad_patterns": {"D-D-BD-D": 4},
        }))
        self.assertIn("Repeated Hits", result)
        self.assertNotIn("Alternating", result)

    def test_mixed_tag_is_used_when_no_rhythm_type_dominates(self):
        result = self.labels(metrics(streams={
            "triple_patterns": {"DKD": 2, "DDD": 2, "DDK": 2},
            "quad_patterns": {"DKKK": 2, "DDKK": 2},
        }))
        self.assertIn("Mixed", result)

    def test_stream_tags_use_normalized_rates_and_run_lengths(self):
        result = self.labels(metrics())
        for label in ("Triple-heavy", "Quad-heavy", "Long Streams", "Burst-heavy"):
            self.assertIn(label, result)

    def test_stream_tags_do_not_depend_on_raw_chart_length(self):
        data = metrics(streams={
            "triples": 200, "quads": 100,
            "triple_rate_per_100_hits": 10.0,
            "quad_rate_per_100_hits": 5.0,
            "longest_run": 7, "long_stream_count": 0,
            "triple_patterns": {}, "quad_patterns": {},
            "run_length_histogram": {"2": 100},
        })
        result = self.labels(data)
        self.assertNotIn("Triple-heavy", result)
        self.assertNotIn("Quad-heavy", result)
        self.assertNotIn("Long Streams", result)

    def test_density_peaks_are_relative_to_the_chart_not_library_cutoffs(self):
        result = self.labels(metrics())
        self.assertIn("Density Peaks", result)
        self.assertIn("2.00×", result["Density Peaks"]["reason"])

    def test_dense_passages_group_adjacent_measures_and_preserve_peak_context(self):
        data = metrics(density={
            "average_measure_nps": 1.625,
            "maximum_measure_nps": 5.0,
            "measures": [
                {"measure": 1, "hits": 0, "duration_seconds": 2.0, "nps": 0.0, "gogo": False},
                {"measure": 2, "hits": 8, "duration_seconds": 2.0, "nps": 4.0, "gogo": False},
                {"measure": 3, "hits": 10, "duration_seconds": 2.0, "nps": 5.0, "gogo": True},
                {"measure": 4, "hits": 0, "duration_seconds": 2.0, "nps": 0.0, "gogo": False},
                {"measure": 5, "hits": 0, "duration_seconds": 2.0, "nps": 0.0, "gogo": False},
                {"measure": 6, "hits": 8, "duration_seconds": 2.0, "nps": 4.0, "gogo": False},
                {"measure": 7, "hits": 0, "duration_seconds": 2.0, "nps": 0.0, "gogo": False},
                {"measure": 8, "hits": 0, "duration_seconds": 2.0, "nps": 0.0, "gogo": False},
            ],
        })
        passages = build_dense_passages(data)
        self.assertEqual(
            [(row["start_measure"], row["end_measure"]) for row in passages],
            [(2, 3), (6, 6)],
        )
        first = passages[0]
        self.assertEqual(first["measure_count"], 2)
        self.assertEqual(first["hits"], 18)
        self.assertEqual(first["peak_measure"], 3)
        self.assertEqual(first["peak_nps"], 5.0)
        self.assertEqual(first["average_nps"], 4.5)
        self.assertTrue(first["contains_gogo"])
        self.assertEqual(first["gogo_measure_count"], 1)

    def test_dense_passages_are_empty_without_usable_timing(self):
        self.assertEqual(build_dense_passages(metrics(density={"average_measure_nps": None, "measures": []})), [])
        self.assertEqual(build_dense_passages(metrics(density={"average_measure_nps": 0, "measures": []})), [])

    def test_density_peak_tag_includes_derived_passage_evidence_when_available(self):
        data = metrics(density={
            "average_measure_nps": 1.625,
            "maximum_measure_nps": 5.0,
            "measures": [
                {"measure": 1, "hits": 0, "duration_seconds": 2.0, "nps": 0.0},
                {"measure": 2, "hits": 8, "duration_seconds": 2.0, "nps": 4.0},
                {"measure": 3, "hits": 10, "duration_seconds": 2.0, "nps": 5.0},
                {"measure": 4, "hits": 0, "duration_seconds": 2.0, "nps": 0.0},
                {"measure": 5, "hits": 0, "duration_seconds": 2.0, "nps": 0.0},
                {"measure": 6, "hits": 8, "duration_seconds": 2.0, "nps": 4.0},
                {"measure": 7, "hits": 0, "duration_seconds": 2.0, "nps": 0.0},
                {"measure": 8, "hits": 0, "duration_seconds": 2.0, "nps": 0.0},
            ],
        })
        tag = self.labels(data)["Density Peaks"]
        self.assertEqual(tag["evidence"]["passage_count"], 2)
        self.assertEqual(tag["evidence"]["passages"][0]["start_measure"], 2)

    def test_no_density_tag_when_measure_samples_are_insufficient(self):
        result = self.labels(metrics(timing={"measure_count": 1}, density={
            "average_measure_nps": 2.0, "maximum_measure_nps": 9.0,
        }))
        self.assertNotIn("Density Peaks", result)

    def test_note_tags_use_don_ka_big_note_roll_and_balloon_metrics(self):
        result = self.labels(metrics(notes={
            "total_hits": 100, "don_total": 70, "ka_total": 30,
            "don_ratio": 0.7, "ka_ratio": 0.3,
            "big_don": 8, "big_ka": 4, "big_ratio": 0.12,
        }))
        for label in ("Don-heavy", "Big-note Accents", "Roll-heavy", "Balloon-heavy"):
            self.assertIn(label, result)

    def test_ka_heavy_is_mutually_exclusive_with_don_heavy(self):
        result = self.labels(metrics(notes={
            "total_hits": 100, "don_total": 20, "ka_total": 80,
            "don_ratio": 0.2, "ka_ratio": 0.8,
            "big_don": 0, "big_ka": 0, "big_ratio": 0.0,
        }))
        self.assertIn("Ka-heavy", result)
        self.assertNotIn("Don-heavy", result)

    def test_mechanics_tags_are_emitted_only_for_present_mechanics(self):
        result = self.labels(metrics(timing={
            "measure_count": 5, "bpm_changes": 1, "scroll_changes": 0, "gogo_blocks": 2,
        }))
        self.assertIn("Tempo Changes", result)
        self.assertIn("Go-Go Sections", result)
        self.assertNotIn("Scroll Changes", result)

    def test_missing_and_partial_metrics_are_safe(self):
        self.assertEqual(classify_chart_metrics(None), [])
        self.assertEqual(classify_chart_metrics({}), [])
        self.assertEqual(classify_chart_metrics({"notes": {"total_hits": 0}}), [])

    def test_tag_classifier_does_not_mutate_input(self):
        source = metrics()
        original = repr(source)
        classify_chart_metrics(source)
        self.assertEqual(repr(source), original)

    def test_orchestrator_enriches_common_and_branch_metrics_without_persisting_tags(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            songs = base / "Songs"
            songs.mkdir()
            chart = songs / "Branch Chart.tja"
            chart.write_text("""BPM:120
COURSE:Oni
LEVEL:9
#START
1111,
#BRANCHSTART p,50,80
#N
1111,
#E
2222,
#M
3333,
#BRANCHEND
#END
""", encoding="utf-8")
            analysis_dir = base / "tja_analysis"
            first = analyze_chart_paths([chart], songs, analysis_dir)
            self.assertEqual(first[0]["error"], "")
            course = first[0]["analysis"]["courses"][0]
            self.assertIn("tags", course)
            self.assertIn("dense_passages", course["common"]["density"])
            self.assertIn("Branching", [tag["label"] for tag in course["tags"]])
            self.assertIn("tags", course["branch_sections"][0]["branches"]["N"])
            self.assertIn("dense_passages", course["branch_sections"][0]["branches"]["N"]["metrics"]["density"])
            self.assertIn("tags", course["branch_sections"][0]["branches"]["E"])
            record_path = next(analysis_dir.glob("chart_*.json"))
            persisted = json.loads(record_path.read_text(encoding="utf-8"))
            self.assertNotIn("tags", persisted["courses"][0])
            self.assertNotIn("dense_passages", persisted["courses"][0]["common"]["density"])
            second = analyze_chart_paths([chart], songs, analysis_dir)
            self.assertTrue(second[0]["cached"])
            self.assertIn("tags", second[0]["analysis"]["courses"][0])


if __name__ == "__main__":
    unittest.main()
