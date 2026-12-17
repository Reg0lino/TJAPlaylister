from __future__ import annotations

import unittest
from pathlib import Path


class TagFinderUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qml = (root / "qml" / "Main.qml").read_text(encoding="utf-8")
        cls.app = (root / "tja_playlister_app.py").read_text(encoding="utf-8")
        cls.finder = (root / "tja_playlister_pattern_finder.py").read_text(encoding="utf-8")

    def test_tag_finder_is_available_from_the_main_header(self):
        self.assertIn('text: "◉ TAG FINDER"', self.qml)
        self.assertIn("id: tagFinderDialog", self.qml)
        self.assertIn("tagFinderDialog.open()", self.qml)

    def test_tag_index_keeps_common_and_branch_scope_matches(self):
        self.assertIn("def _tag_scope_rows(", self.finder)
        self.assertIn('"tag_catalog": tag_catalog', self.finder)
        self.assertIn('"tag_matches": tag_matches', self.finder)
        self.assertIn('"match_id": match_id', self.finder)
        self.assertIn('"evidence": dict(_mapping(tag.get("evidence")))', self.finder)

    def test_any_and_all_filter_modes_are_explicit_and_branch_local(self):
        self.assertIn('model: ["ANY SELECTED TAG", "ALL SELECTED TAGS"]', self.qml)
        self.assertIn("function matchingRows()", self.qml)
        self.assertIn("matchModeIndex === 0 ? hits > 0 : hits === selectedTagKeys.length", self.qml)
        self.assertIn("same course/branch path", self.qml)

    def test_tag_filter_supports_groups_and_search(self):
        self.assertIn('model: ["ALL GROUPS", "RHYTHM", "STREAMS", "DENSITY", "NOTES", "MECHANICS"]', self.qml)
        self.assertIn("function visibleTags()", self.qml)
        self.assertIn("tagSearchField.text", self.qml)

    def test_matches_show_branch_course_and_explanation_evidence(self):
        for field in ("modelData.course", "modelData.scope", "modelData.source_path", "modelData.reason"):
            if field == "modelData.reason":
                self.assertIn("item.reason", self.qml)
            else:
                self.assertIn(field, self.qml)
        self.assertIn("JSON.stringify(item.evidence", self.qml)
        self.assertIn("bridge.openPatternChartFolder(modelData.source_path)", self.qml)

    def test_tag_matches_can_be_added_to_playlist_using_existing_safe_action(self):
        self.assertIn('text: "ADD " + tagFinderDialog.selectedMatchPaths.length + " TO PLAYLIST"', self.qml)
        self.assertIn("bridge.addPatternFinderMatches(JSON.stringify(tagFinderDialog.selectedMatchPaths))", self.qml)
        self.assertIn("def addPatternFinderMatches(self, source_paths_json: str)", self.app)

    def test_tag_finder_reuses_scoped_background_analysis_and_updates_after_scan(self):
        self.assertIn("bridge.runPatternFinder(tagFinderDialog.scopeCode())", self.qml)
        self.assertIn("function onPatternFinderChanged()", self.qml)
        self.assertIn("!bridge.patternFinderBusy", self.qml)
        self.assertIn("tagFinderDialog.refreshData()", self.qml)


if __name__ == "__main__":
    unittest.main()
