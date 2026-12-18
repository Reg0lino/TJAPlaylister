from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tja_playlister_chart_dna import analyze_chart_paths


class ChartDnaOrchestrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.songs = self.base / "Songs"
        self.songs.mkdir()
        self.analysis = self.base / "tja_analysis"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def make_chart(self, relative: str, notes: str = "1111,") -> Path:
        path = self.songs / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "TITLE:Test Chart\nBPM:120\nCOURSE:Oni\nLEVEL:9\n#START\n" + notes + "\n#END\n",
            encoding="utf-8",
        )
        return path

    def test_first_request_analyzes_and_persists_result(self) -> None:
        chart = self.make_chart("Pack A/Chart.tja")
        results = analyze_chart_paths([chart], self.songs, self.analysis)
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0]["cached"])
        self.assertEqual(results[0]["source_path"], "Pack A/Chart.tja")
        self.assertEqual(results[0]["analysis"]["courses"][0]["common"]["notes"]["total_hits"], 4)
        self.assertIn("dense_passages", results[0]["analysis"]["courses"][0]["common"]["density"])
        self.assertEqual(len(list(self.analysis.glob("chart_*.json"))), 1)

    def test_second_request_reuses_cache(self) -> None:
        chart = self.make_chart("Pack A/Chart.tja")
        first = analyze_chart_paths([chart], self.songs, self.analysis)
        second = analyze_chart_paths([chart], self.songs, self.analysis)
        self.assertFalse(first[0]["cached"])
        self.assertTrue(second[0]["cached"])
        self.assertEqual(first[0]["analysis"], second[0]["analysis"])

    def test_physical_copies_get_separate_records(self) -> None:
        first = self.make_chart("Pack A/Chart.tja", "1111,")
        second = self.make_chart("Pack B/Chart Copy.tja", "2222,")
        results = analyze_chart_paths([first, second], self.songs, self.analysis)
        self.assertEqual([item["source_path"] for item in results], ["Pack A/Chart.tja", "Pack B/Chart Copy.tja"])
        self.assertNotEqual(
            results[0]["analysis"]["source"]["sha256"],
            results[1]["analysis"]["source"]["sha256"],
        )
        self.assertEqual(len(list(self.analysis.glob("chart_*.json"))), 2)

    def test_duplicate_paths_are_only_processed_once(self) -> None:
        chart = self.make_chart("Pack A/Chart.tja")
        results = analyze_chart_paths([chart, chart, str(chart)], self.songs, self.analysis)
        self.assertEqual(len(results), 1)

    def test_missing_file_returns_error_without_aborting_valid_chart(self) -> None:
        good = self.make_chart("Pack A/Chart.tja")
        missing = self.songs / "Missing.tja"
        results = analyze_chart_paths([missing, good], self.songs, self.analysis)
        self.assertEqual(len(results), 2)
        self.assertTrue(results[0]["error"])
        self.assertIsNone(results[0]["analysis"])
        self.assertEqual(results[1]["error"], "")
        self.assertIsNotNone(results[1]["analysis"])

    def test_progress_callback_reports_each_file(self) -> None:
        first = self.make_chart("A.tja")
        second = self.make_chart("B.tja")
        progress: list[tuple[int, int, str]] = []
        results = analyze_chart_paths([first, second], self.songs, self.analysis,
                                      progress_callback=lambda *values: progress.append(values))
        self.assertEqual(len(results), 2)
        self.assertEqual(len(progress), 2)
        self.assertEqual([item[0] for item in progress], [1, 2])
        self.assertEqual([item[1] for item in progress], [2, 2])

    def test_results_are_json_serializable(self) -> None:
        chart = self.make_chart("Pack A/Chart.tja")
        results = analyze_chart_paths([chart], self.songs, self.analysis)
        encoded = json.dumps(results, ensure_ascii=False, allow_nan=False)
        self.assertIn("Pack A/Chart.tja", encoded)


if __name__ == "__main__":
    unittest.main()
