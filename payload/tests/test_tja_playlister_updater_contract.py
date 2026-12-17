from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class UpdaterContractTests(unittest.TestCase):
    def test_zip_updater_includes_chart_dna_runtime_files(self):
        updater = (ROOT / "Update-TJAPlaylister.ps1").read_text(encoding="utf-8")
        required = (
            "tja_playlister_analysis.py",
            "tja_playlister_analysis_store.py",
            "tja_playlister_analysis_manifest.py",
            "tja_playlister_chart_dna.py",
            "tja_playlister_chart_dna_tags.py",
            "tja_playlister_pattern_actions.py",
            "tja_playlister_pattern_finder.py",
            "qml\\PatternFinderWindow.qml",
            "qml\\ChartDnaWindow.qml",
            "qml\\DnaFlatButton.qml",
        )
        missing = [name for name in required if f"'{name}'" not in updater]
        self.assertEqual(missing, [], f"ZIP updater is missing runtime files: {missing}")


if __name__ == "__main__":
    unittest.main()
