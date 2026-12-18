from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tja_playlister_analysis import AnalysisError, analyze_tja_file, analyze_tja_text


def course_metrics(result: dict, course: str = "Oni") -> dict:
    return next(item for item in result["courses"] if item["course"] == course)


class TjaAnalysisTests(unittest.TestCase):
    def test_metadata_course_headers_and_four_hit_types(self) -> None:
        text = """TITLE:Chart Title
TITLEJA:譜面名
SUBTITLE:--Mapper
ARTIST:Artist Name
GENRE:Rock
BPM:120
COURSE:Oni
LEVEL:9
BALLOON:5,12
#START
1234,
5008,6008,7008,9008,
#END
"""
        result = analyze_tja_text(text)
        self.assertEqual(result["metadata"]["title"], "Chart Title")
        self.assertEqual(result["metadata"]["title_ja"], "譜面名")
        self.assertEqual(result["metadata"]["artist_candidate"], "Artist Name")
        course = course_metrics(result)
        notes = course["common"]["notes"]
        self.assertEqual((notes["small_don"], notes["small_ka"], notes["big_don"], notes["big_ka"]), (1, 1, 1, 1))
        special = course["common"]["special_notes"]
        self.assertEqual(special["rolls"], 1)
        self.assertEqual(special["big_rolls"], 1)
        self.assertEqual(special["balloons"], 1)
        self.assertEqual(special["kusudama"], 1)
        self.assertEqual([item["target_hits"] for item in special["details"]], [None, None, 5, 12])

    def test_overlapping_triples_and_quads_are_extracted_from_long_stream(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
LEVEL:9
#START
11234,
#END
""")
        metrics = course_metrics(result)["common"]
        streams = metrics["streams"]
        self.assertEqual(streams["longest_run"], 5)
        self.assertEqual(streams["long_stream_count"], 1)
        self.assertEqual(streams["triples"], 3)
        self.assertEqual(streams["quads"], 2)
        self.assertEqual(streams["triple_patterns"], {"DDK": 1, "DKD": 1, "KDK": 1})
        self.assertEqual(streams["quad_patterns"], {"DDKD": 1, "DKDK": 1})
        self.assertEqual(streams["triple_occurrences"][1]["note_types"], ["D", "K", "BD"])
        self.assertEqual(streams["triple_occurrences"][1]["big_note_positions"], [2])
        self.assertEqual(streams["triple_occurrences"][1]["big_note_count"], 1)
        self.assertEqual(streams["quad_occurrences"][1]["note_types"], ["D", "K", "BD", "BK"])
        self.assertEqual(streams["quad_occurrences"][1]["big_note_positions"], [2, 3])

        self.assertEqual(len(streams["triple_occurrences"]), 3)
        self.assertEqual(streams["triple_occurrences"][0]["intervals_beats"], [0.8, 0.8])

    def test_big_and_small_notes_share_rhythm_signatures_without_losing_note_size(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
LEVEL:9
#START
1122,
3344,
#END
""")
        metrics = course_metrics(result)["common"]
        streams = metrics["streams"]
        self.assertEqual(streams["quad_patterns"]["DDKK"], 2)
        matching = [item for item in streams["quad_occurrences"] if item["signature"] == "DDKK"]
        self.assertEqual(len(matching), 2)
        self.assertEqual(matching[0]["note_types"], ["D", "D", "K", "K"])
        self.assertEqual(matching[0]["big_note_positions"], [])
        self.assertEqual(matching[1]["note_types"], ["BD", "BD", "BK", "BK"])
        self.assertEqual(matching[1]["big_note_positions"], [0, 1, 2, 3])
        self.assertEqual(matching[1]["big_note_count"], 4)
        notes = metrics["notes"]
        self.assertEqual((notes["small_don"], notes["small_ka"], notes["big_don"], notes["big_ka"]), (2, 2, 2, 2))

    def test_meter_breakdown_reports_mixed_three_four_and_four_four_percentages(self) -> None:
        result = analyze_tja_text("BPM:120\nCOURSE:Oni\nLEVEL:9\n#START\n1111,\n#MEASURE 3/4\n111,\n111,\n#MEASURE 4/4\n1111,\n#END")
        meter = course_metrics(result)["common"]["meter"]
        self.assertEqual(meter["total_bars"], 4)
        self.assertEqual(meter["three_four_bars"], 2)
        self.assertEqual(meter["three_four_percentage"], 50.0)
        self.assertEqual(meter["odd_meter_bars"], 0)
        self.assertEqual({row["signature"]: row["bars"] for row in meter["signatures"]}, {"3/4": 2, "4/4": 2})

    def test_odd_meter_percentage_counts_multiple_signatures_and_equivalent_fractions(self) -> None:
        result = analyze_tja_text("BPM:120\nCOURSE:Oni\nLEVEL:9\n#START\n1111,\n#MEASURE 7/8\n1111111,\n#MEASURE 10/8\n1111111111,\n#MEASURE 4/4\n1111,\n#END")
        meter = course_metrics(result)["common"]["meter"]
        self.assertEqual(meter["total_bars"], 4)
        self.assertEqual(meter["odd_meter_bars"], 2)
        self.assertEqual(meter["odd_meter_percentage"], 50.0)
        odd = {row["signature"]: row["normalized_signature"] for row in meter["odd_meter_signatures"]}
        self.assertEqual(odd, {"7/8": "7/8", "10/8": "5/4"})
        self.assertEqual(meter["three_four_bars"], 0)

    def test_measure_change_inside_a_bar_applies_to_the_following_bar(self) -> None:
        result = analyze_tja_text("BPM:120\nCOURSE:Oni\nLEVEL:9\n#START\n11\n#MEASURE 3/4\n11,\n111,\n#END")
        meter = course_metrics(result)["common"]["meter"]
        self.assertEqual(meter["total_bars"], 2)
        self.assertEqual({row["signature"]: row["bars"] for row in meter["signatures"]}, {"3/4": 1, "4/4": 1})
        self.assertEqual(meter["three_four_percentage"], 50.0)

    def test_stream_continues_across_measure_boundary_and_records_locations(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
#START
111,
2,
#END
""")
        streams = course_metrics(result)["common"]["streams"]
        self.assertEqual(streams["triples"], 2)
        self.assertEqual(streams["triple_patterns"]["DDD"], 1)
        self.assertEqual(streams["triple_patterns"]["DDK"], 1)
        occurrence = next(item for item in streams["triple_occurrences"] if item["signature"] == "DDK")
        self.assertEqual(occurrence["start_measure"], 1)
        self.assertEqual(occurrence["end_measure"], 2)
        self.assertEqual(occurrence["end_slot"], 0)

    def test_timing_tracks_grid_spacing_bpm_changes_and_delay(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
#START
11,
#BPMCHANGE 60
#DELAY 0.5
11,
#END
""")
        metrics = course_metrics(result)["common"]
        events = metrics["streams"]["triple_occurrences"]
        self.assertEqual(events[0]["intervals_beats"], [2.0, 2.0])
        self.assertEqual(events[0]["intervals_seconds"], [1.0, 1.5])
        timing = metrics["timing"]
        self.assertEqual(timing["bpm_changes"], 1)
        self.assertEqual(timing["delay_events"], 1)
        self.assertEqual(timing["total_delay_seconds"], 0.5)
        self.assertAlmostEqual(timing["elapsed_seconds"], 6.5)
        self.assertEqual(timing["base_bpm"], 120.0)
        self.assertEqual(timing["final_bpm"], 60.0)

    def test_delay_at_measure_boundary_is_included_in_elapsed_time(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
#START
1,
#DELAY 0.75
1,
#END
""")
        metrics = course_metrics(result)["common"]
        self.assertAlmostEqual(metrics["timing"]["elapsed_seconds"], 4.75)
        self.assertAlmostEqual(metrics["density"]["average_nps"], 2 / 4.75, places=5)

    def test_measure_signature_changes_the_measure_duration(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
#START
#MEASURE 3/4
111,
#END
""")
        metrics = course_metrics(result)["common"]
        self.assertEqual(metrics["timing"]["chart_beats"], 3.0)
        self.assertAlmostEqual(metrics["timing"]["elapsed_seconds"], 1.5)

    def test_go_go_scroll_and_section_commands_are_counted(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
#START
#GOGOSTART
#SCROLL 1.5
#SECTION
1111,
#GOGOEND
#SCROLL 1
0000,
#END
""")
        metrics = course_metrics(result)["common"]
        self.assertEqual(metrics["timing"]["gogo_blocks"], 1)
        self.assertEqual(metrics["timing"]["gogo_measures"], 1)
        self.assertEqual(metrics["timing"]["scroll_changes"], 2)
        self.assertEqual(metrics["timing"]["sections"], 1)
        self.assertTrue(metrics["density"]["measures"][0]["gogo"])

    def test_branch_paths_are_analyzed_separately_and_do_not_merge_streams(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
LEVEL:10
#START
1,
#BRANCHSTART p,50,80
#N
112,
#E
2211,
#M
3333,
#BRANCHEND
4,
#END
""")
        course = course_metrics(result)
        self.assertTrue(course["has_branches"])
        self.assertEqual(course["common"]["notes"]["total_hits"], 2)
        self.assertEqual(len(course["branch_sections"]), 1)
        branches = course["branch_sections"][0]["branches"]
        self.assertEqual(branches["N"]["metrics"]["notes"]["total_hits"], 3)
        self.assertEqual(branches["E"]["metrics"]["notes"]["total_hits"], 4)
        self.assertEqual(branches["M"]["metrics"]["notes"]["total_hits"], 4)
        self.assertEqual(course["branch_sections"][0]["continuation_clock_branch"], "M")

    def test_branch_specific_balloon_targets_are_used(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
BALLOON:3
BALLOONNOR:5
BALLOONEXP:7
BALLOONMAS:9
#START
#BRANCHSTART p,50,80
#N
7008,
#E
7008,
#M
9008,
#BRANCHEND
#END
""")
        branches = course_metrics(result)["branch_sections"][0]["branches"]
        self.assertEqual(branches["N"]["metrics"]["special_notes"]["details"][0]["target_hits"], 5)
        self.assertEqual(branches["E"]["metrics"]["special_notes"]["details"][0]["target_hits"], 7)
        self.assertEqual(branches["M"]["metrics"]["special_notes"]["details"][0]["target_hits"], 9)

    def test_each_course_is_analyzed_independently(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Hard
LEVEL:7
#START
111,
#END
COURSE:Oni
LEVEL:10
#START
2222,
#END
COURSE:Edit
LEVEL:10
#START
33333,
#END
""")
        self.assertEqual([item["course"] for item in result["courses"]], ["Hard", "Oni", "Ura"])
        self.assertEqual([item["common"]["notes"]["total_hits"] for item in result["courses"]], [3, 4, 5])
        self.assertEqual([item["level"] for item in result["courses"]], [7, 10, 10])
        self.assertEqual(result["courses"][2]["course_raw"], "Edit")

    def test_comments_and_course_number_codes_are_preserved(self) -> None:
        result = analyze_tja_text("""TITLE:Title
BPM:120
COURSE:3
LEVEL:9
#START
1, //opening note
#END
""")
        self.assertEqual(course_metrics(result)["course"], "Oni")
        self.assertIn("opening note", result["metadata"]["comments"])

    def test_unclosed_roll_and_malformed_chart_produce_warnings_not_crashes(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
#START
5000
""")
        course = course_metrics(result)
        self.assertTrue(any("no matching #END" in warning for warning in course["warnings"]))
        self.assertTrue(any("missing its terminating comma" in warning for warning in course["warnings"]))
        self.assertTrue(any("has no closing 8" in warning for warning in course["warnings"]))


    def test_comma_only_rest_measure_advances_timeline(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
#START
1,
,
1,
#END
""")
        metrics = course_metrics(result)["common"]
        self.assertEqual(metrics["timing"]["measure_count"], 3)
        self.assertEqual(metrics["timing"]["chart_beats"], 12.0)
        self.assertAlmostEqual(metrics["timing"]["elapsed_seconds"], 6.0)
        self.assertEqual(metrics["density"]["measures"][1]["hits"], 0)
        self.assertEqual(metrics["density"]["measures"][1]["nps"], 0.0)


    def test_roll_duration_and_roll_end_are_timed(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
#START
5008,
#END
""")
        special = course_metrics(result)["common"]["special_notes"]
        self.assertEqual(special["rolls"], 1)
        self.assertAlmostEqual(special["details"][0]["duration_seconds"], 1.5)
        self.assertAlmostEqual(special["total_roll_and_balloon_duration_seconds"], 1.5)

    def test_multiple_measures_on_one_line_are_split_correctly(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
#START
1,2,3,
#END
""")
        metrics = course_metrics(result)["common"]
        self.assertEqual(metrics["notes"]["total_hits"], 3)
        self.assertEqual(metrics["timing"]["measure_count"], 3)
        self.assertEqual(metrics["timing"]["chart_beats"], 12.0)

    def test_missing_bpm_is_reported_and_time_metrics_are_unavailable(self) -> None:
        result = analyze_tja_text("""COURSE:Oni
#START
1111,
#END
""")
        metrics = course_metrics(result)["common"]
        self.assertIsNone(metrics["density"]["average_nps"])
        self.assertTrue(any("No starting BPM" in item for item in course_metrics(result)["warnings"]))

    def test_cp932_file_encoding_is_supported_without_modifying_source(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "japanese.tja"
            original = "TITLE:太鼓テスト\nBPM:120\nCOURSE:Oni\n#START\n1,\n#END\n".encode("cp932")
            path.write_bytes(original)
            result = analyze_tja_file(path)
            self.assertEqual(result["metadata"]["title"], "太鼓テスト")
            self.assertEqual(result["source"]["encoding"], "cp932")
            self.assertEqual(path.read_bytes(), original)


    def test_bpm_change_and_delay_inside_measure_are_applied_at_their_positions(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
#START
11
#BPMCHANGE 60
#DELAY 0.5
11,
#END
""")
        metrics = course_metrics(result)["common"]
        first = metrics["streams"]["triple_occurrences"][0]
        self.assertEqual(first["intervals_beats"], [1.0, 1.0])
        self.assertEqual(first["intervals_seconds"], [0.5, 1.0])
        self.assertAlmostEqual(metrics["timing"]["elapsed_seconds"], 3.5)
        self.assertEqual(metrics["timing"]["bpm_events"][0]["slot"], 2)
        self.assertEqual(metrics["timing"]["delays"][0]["slot"], 2)

    def test_results_are_json_serializable_and_keep_source_metadata_separate(self) -> None:
        import json

        result = analyze_tja_text("""TITLE:Song
SUBTITLE:--Mapper
ARTIST:Performer
COMMENT:Chart notes
GENRE:Rock
BPM:120
COURSE:Oni
#START
1,
#END
""")
        self.assertEqual(result["metadata"]["subtitle"], "Mapper")
        self.assertEqual(result["metadata"]["subtitle_raw"], "--Mapper")
        self.assertEqual(result["metadata"]["artist_field"], "Performer")
        self.assertEqual(result["metadata"]["comment_field"], "Chart notes")
        json.dumps(result, ensure_ascii=False, allow_nan=False)


    def test_comma_only_rest_measure_breaks_consecutive_stream(self) -> None:
        result = analyze_tja_text("""BPM:120
COURSE:Oni
#START
11,
,
11,
#END
""")
        streams = course_metrics(result)["common"]["streams"]
        self.assertEqual(streams["longest_run"], 2)
        self.assertEqual(streams["triples"], 0)
        self.assertEqual(streams["run_count"], 2)

    def test_file_analysis_records_sha256_and_rejects_missing_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sample.tja"
            path.write_text("BPM:120\nCOURSE:Oni\n#START\n1,\n#END\n", encoding="utf-8")
            result = analyze_tja_file(path)
            self.assertEqual(len(result["source"]["sha256"]), 64)
            self.assertEqual(result["source"]["size_bytes"], path.stat().st_size)
            self.assertEqual(result["source"]["encoding"], "utf-8")
            with self.assertRaises(AnalysisError):
                analyze_tja_file(Path(temp) / "missing.tja")


if __name__ == "__main__":
    unittest.main()
