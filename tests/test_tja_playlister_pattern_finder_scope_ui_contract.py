import unittest
from pathlib import Path


class ExistingPatternFinderScopeContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qml = (Path(__file__).resolve().parents[1] / "qml" / "PatternFinderWindow.qml").read_text(encoding="utf-8")
        cls.dialog = cls.qml

    def test_pattern_finder_is_size_constrained_and_has_no_outer_scrollview(self):
        self.assertIn("Window {", self.dialog)
        self.assertIn("modality: Qt.NonModal", self.dialog)
        self.assertIn("minimumWidth: 900", self.dialog)
        self.assertIn("anchors.margins: 18", self.dialog)
        self.assertNotIn("ScrollView {", self.dialog)
        self.assertEqual(self.dialog.count("ScrollBar.vertical: ScrollBar"), 2)
