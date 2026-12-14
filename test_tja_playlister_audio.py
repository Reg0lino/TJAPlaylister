from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tja_playlister_audio import resolve_chart_audio
from tja_playlister_integrity import parse_tja_metadata


class TestChartAudioResolution(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name) / "Song Folder"
        self.folder.mkdir()
        self.chart = self.folder / "chart-file-does-not-match-song-title.tja"
        self.chart.write_text(
            "TITLE:Song Title\nSUBTITLE:Artist\nWAVE:audio-master.ogg\n#START\n1000,\n#END\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_tja_parser_exposes_wave_header(self):
        metadata = parse_tja_metadata(self.chart)
        self.assertEqual(metadata["wave"], "audio-master.ogg")

    def test_explicit_wave_reference_wins_even_when_tja_name_differs(self):
        audio = self.folder / "audio-master.ogg"
        audio.touch()
        (self.folder / "unrelated.wav").touch()
        selected, choices = resolve_chart_audio(self.chart, "audio-master.ogg")
        self.assertEqual(selected, audio.resolve())
        self.assertEqual(choices, [])

    def test_single_audio_file_is_safe_fallback_without_wave(self):
        audio = self.folder / "actual-song-mix.wav"
        audio.touch()
        selected, choices = resolve_chart_audio(self.chart)
        self.assertEqual(selected, audio.resolve())
        self.assertEqual(choices, [])

    def test_exact_chart_basename_wins_over_other_audio_candidates(self):
        matching = self.folder / f"{self.chart.stem}.ogg"
        matching.touch()
        (self.folder / "other-version.wav").touch()
        selected, choices = resolve_chart_audio(self.chart)
        self.assertEqual(selected, matching.resolve())
        self.assertEqual(choices, [])

    def test_multiple_unmatched_audio_files_require_user_choice(self):
        first = self.folder / "mix-a.ogg"
        second = self.folder / "mix-b.wav"
        first.touch()
        second.touch()
        selected, choices = resolve_chart_audio(self.chart)
        self.assertIsNone(selected)
        self.assertEqual(choices, [first.resolve(), second.resolve()])

    def test_unsupported_files_are_not_offered_as_audio(self):
        (self.folder / "readme.txt").touch()
        (self.folder / "cover.jpg").touch()
        selected, choices = resolve_chart_audio(self.chart)
        self.assertIsNone(selected)
        self.assertEqual(choices, [])

    def test_missing_chart_returns_no_audio(self):
        selected, choices = resolve_chart_audio(self.folder / "missing.tja")
        self.assertIsNone(selected)
        self.assertEqual(choices, [])


if __name__ == "__main__":
    unittest.main()
