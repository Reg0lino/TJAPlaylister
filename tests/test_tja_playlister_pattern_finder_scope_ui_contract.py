import unittest
from pathlib import Path


class ExistingPatternFinderScopeContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qml = (Path(__file__).resolve().parents[1] / "qml" / "Main.qml").read_text(encoding="utf-8")
        start = cls.qml.index("// CHART_DNA_UI_REDESIGN_VERSION = 1")
        end = cls.qml.index('id: patternFinderCloseConfirm', start)
        cls.dialog = cls.qml[start:end]

    def test_pattern_finder_is_size_constrained_and_has_no_outer_scrollview(self):
        self.assertIn("width: Math.min(1320, window.width - 80)", self.dialog)
        self.assertIn("height: Math.min(820, window.height - 90)", self.dialog)
        self.assertIn("contentItem: ColumnLayout", self.dialog)
        self.assertNotIn("ScrollView {", self.dialog)
        self.assertEqual(self.dialog.count("ScrollBar.vertical: ScrollBar"), 2)
