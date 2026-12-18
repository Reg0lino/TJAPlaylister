from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "qml"


class NativeDnaWindowUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main = (QML / "Main.qml").read_text(encoding="utf-8")
        cls.pattern = (QML / "PatternFinderWindow.qml").read_text(encoding="utf-8")
        cls.chart = (QML / "ChartDnaWindow.qml").read_text(encoding="utf-8")
        cls.button = (QML / "DnaFlatButton.qml").read_text(encoding="utf-8")
        cls.app = (ROOT / "tja_playlister_app.py").read_text(encoding="utf-8")

    def test_main_hosts_two_independent_nonmodal_window_components(self):
        self.assertIn("PatternFinderWindow {", self.main)
        self.assertIn("ChartDnaWindow {", self.main)
        self.assertIn("backend: bridge", self.main)
        self.assertIn("hostWindow: window", self.main)
        self.assertIn("patternFinderDialog.show()", self.main)
        self.assertIn("chartAnalysisDialog.show()", self.main)
        self.assertIn("modality: Qt.NonModal", self.pattern)
        self.assertIn("modality: Qt.NonModal", self.chart)
        self.assertIn("flags: Qt.Window |", self.pattern)
        self.assertIn("flags: Qt.Window |", self.chart)
        self.assertIn("transientParent: hostWindow", self.pattern)
        self.assertIn("transientParent: hostWindow", self.chart)

    def test_pattern_finder_uses_margin_constrained_native_geometry(self):
        self.assertIn("minimumWidth: 900", self.pattern)
        self.assertIn("minimumHeight: 620", self.pattern)
        self.assertIn("hostWindow.width - 176", self.pattern)
        self.assertIn("hostWindow.height - 120", self.pattern)
        self.assertIn("(hostWindow.width - width) / 2", self.pattern)
        self.assertIn("(hostWindow.height - height) / 2", self.pattern)
        self.assertNotIn("Overlay.modal", self.pattern)
        self.assertNotIn("Popup.NoAutoClose", self.pattern)

    def test_pattern_work_areas_keep_two_independent_scrollbars_and_no_outer_scroll(self):
        self.assertIn("id: patternFinderList", self.pattern)
        self.assertIn("id: patternMatchesList", self.pattern)
        self.assertEqual(self.pattern.count("ScrollBar.vertical: ScrollBar"), 2)
        self.assertNotIn("ScrollView {", self.pattern)
        self.assertNotIn("contentItem: ScrollView", self.pattern)

    def test_matching_chart_actions_are_grouped_in_one_toolbar_row(self):
        start = self.pattern.index('text: "SELECT ALL"')
        end = self.pattern.index("id: patternMatchesList", start)
        action_region = self.pattern[start:end]
        self.assertLess(action_region.index('text: "SELECT ALL"'), action_region.index('text: "CLEAR"'))
        self.assertLess(action_region.index('text: "CLEAR"'), action_region.index('text: "ADD "'))
        self.assertNotIn("Item { Layout.fillWidth: true }", action_region)

    def test_running_scan_close_is_intercepted_for_native_x_and_escape(self):
        for source, confirm_id, worker_busy in (
            (self.pattern, "patternFinderCloseConfirm.open()", "backend.patternFinderBusy"),
            (self.chart, "chartAnalysisCloseConfirm.open()", "backend.chartAnalysisBusy"),
        ):
            self.assertIn("onClosing: function(closeEvent)", source)
            self.assertIn("closeEvent.accepted = false", source)
            self.assertIn(worker_busy, source)
            self.assertIn(confirm_id, source)
            self.assertIn("onActivated:", source)
            self.assertIn("allowClose = true", source)

    def test_chart_dna_report_keeps_one_internal_scroll_region_and_fixed_window_chrome(self):
        self.assertIn('title: "Chart DNA"', self.chart)
        self.assertEqual(self.chart.count("ScrollView {"), 1)
        self.assertIn("id: chartAnalysisDetailsScroll", self.chart)
        self.assertIn("anchors.margins: 18", self.chart)
        self.assertIn("onClosing: function(closeEvent)", self.chart)
        self.assertNotIn("Overlay.modal", self.chart)

    def test_song_card_dna_action_is_compact_and_precedes_folder_and_play(self):
        dna_start = self.main.index('id: compactDnaButton')
        row_start = self.main.rfind("RowLayout {", 0, dna_start)
        folder = self.main.index("bridge.openSongFolder(model.identity)", dna_start)
        play = self.main.index("bridge.playSong(model.identity)", folder)
        self.assertLess(dna_start, folder)
        self.assertLess(folder, play)
        card_actions = self.main[row_start:play]
        self.assertIn('text: "DNA"', card_actions)
        self.assertIn("Layout.preferredWidth: 40", card_actions)
        self.assertIn("Layout.preferredHeight: 28", card_actions)
        self.assertIn("padding: 0", card_actions)
        self.assertIn("font.pixelSize: Math.round(9 * window.baseFontScale)", card_actions)
        self.assertNotIn("FlatButton {", card_actions)
        self.assertNotIn("ColumnLayout {", card_actions)

    def test_other_card_typography_is_not_reduced_by_this_change(self):
        self.assertIn('font.pixelSize: Math.round(10 * window.baseFontScale)', self.main)
        self.assertIn('font.pixelSize: Math.round(11 * window.baseFontScale)', self.main)
        self.assertIn('font.pixelSize: Math.round(12 * window.baseFontScale)', self.main)

    def test_dedicated_button_component_preserves_app_theme_and_scaling(self):
        self.assertIn("property var hostWindow", self.button)
        self.assertIn("hostWindow.baseFontScale", self.button)
        self.assertIn("hostWindow.textMain", self.button)
        self.assertIn("ToolTip.visible", self.button)

    def test_playlist_entries_offer_a_dna_profile_action(self):
        self.assertIn('glyph: "DNA"', self.main)
        self.assertIn("compactText: true", self.main)
        self.assertIn("bridge.analyzePlaylistSong(index)", self.main)
        self.assertIn("def analyzePlaylistSong(self, index: int)", self.app)


if __name__ == "__main__":
    unittest.main()
