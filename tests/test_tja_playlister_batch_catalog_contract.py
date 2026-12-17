from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "tja_playlister_app.py").read_text(encoding="utf-8")
QML = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")


def block_between(source: str, start: str, end: str) -> str:
    left = source.find(start)
    if left < 0:
        raise AssertionError(f"Missing source anchor: {start!r}")
    right = source.find(end, left + len(start))
    if right < 0:
        raise AssertionError(f"Missing source anchor: {end!r}")
    return source[left:right]


class BatchCatalogContractTests(unittest.TestCase):
    def test_app_python_syntax(self):
        ast.parse(APP)

    def test_batch_worker_matches_indexed_snapshot_without_scanning(self):
        worker = block_between(APP, "class BatchMatchWorker(QObject):", "class TJAPlaylisterBridge(QObject):")
        self.assertIn("match_batch_titles(self.text, self.catalog_rows", worker)
        self.assertNotIn("CatalogScanner", worker)
        self.assertIn("self.catalog_rows = [dict(row) for row in catalog_rows]", worker)

    def test_batch_analysis_uses_loaded_catalog_rows(self):
        analyze = block_between(APP, "def analyzeBatchImport(", "def _on_batch_match_finished(")
        self.assertIn("BatchMatchWorker(", analyze)
        self.assertIn("self._batch_import_text", analyze)
        self.assertIn("list(self._catalog_rows)", analyze)
        self.assertNotIn("CatalogScanner", analyze)

    def test_batch_results_select_catalog_rows_and_never_append_to_playlist(self):
        apply_results = block_between(APP, "def applyBatchImportSelections(", "def _apply_batch_to_browser(")
        self.assertIn("self._batch_auto_identities", apply_results)
        self.assertIn("chosen_identities", apply_results)
        self.assertIn("self._apply_batch_to_browser(combined)", apply_results)
        browser = block_between(APP, "def _apply_batch_to_browser(", "@Slot(int, bool)")
        self.assertIn("self.songs_source.set_selected_many(valid_identities, True)", browser)
        self.assertIn("self.songs_proxy.set_batch_filter(valid_identities)", browser)
        self.assertNotIn("_current_entries.append", browser)
        self.assertNotIn("addSelectedSongs", browser)

    def test_show_selected_overrides_every_filter_without_changing_selection(self):
        filter_method = block_between(APP, "def filterAcceptsRow(", "@staticmethod\n    def _difficulty_sort_value")
        self.assertLess(filter_method.index("if self.show_selected"), filter_method.index("if self.batch_active"))
        self.assertIn('return bool(row.get("selected"))', filter_method)
        setter = block_between(APP, "def set_show_selected(", "def set_search(")
        self.assertIn("self.show_selected = enabled", setter)
        self.assertIn("self.invalidateFilter()", setter)
        toggle = block_between(APP, "def toggleShowSelected(", "def resetCatalogFilters(")
        self.assertIn("not self.songs_proxy.show_selected", toggle)
        self.assertIn("set_show_selected(enabled)", toggle)
        self.assertNotIn("clear_selected", toggle)

    def test_reset_clears_all_catalog_filters_but_preserves_selection(self):
        reset = block_between(APP, "def resetCatalogFilters(", "def setPlatformFilter(")
        for expected in (
            'set_search("")',
            'set_platform("All platforms")',
            'set_version("All versions")',
            'set_category("All categories")',
            "clear_batch_filter()",
            "set_show_selected(False)",
            "filterControlsReset.emit()",
        ):
            self.assertIn(expected, reset)
        self.assertNotIn("clearSongSelection", reset)
        self.assertNotIn("clear_selected", reset)

    def test_qml_has_show_selected_reset_and_batch_count_controls(self):
        self.assertIn('text: bridge.showSelected ? "SHOW ALL" : "SHOW SELECTED"', QML)
        self.assertEqual(QML.count('text: "RESET"'), 1)
        self.assertEqual(QML.count("BATCH RESULTS ·"), 1)
        self.assertIn("onClicked: bridge.toggleShowSelected()", QML)
        self.assertIn("onClicked: bridge.resetCatalogFilters()", QML)
        self.assertIn("function onFilterControlsReset()", QML)
        for combo in ("platformFilterCombo", "versionFilterCombo", "categoryFilterCombo"):
            self.assertIn(f"{combo}.currentIndex = 0", QML)

    def test_qml_batch_review_uses_current_dialog_and_browser_action(self):
        review = block_between(QML, "id: batchReviewDialog", "id: playlistSortWarning")
        self.assertIn('title: "REVIEW BATCH MATCHES"', review)
        self.assertIn("onClicked: bridge.openSongFolder(model.identity)", review)
        self.assertIn('text: "POPULATE BROWSER  →"', review)
        self.assertIn("bridge.applyBatchImportSelections()", review)
        self.assertNotIn("NO PROBLEM ENTRIES", review)

    def test_review_scroll_contract_matches_current_qml(self):
        review = block_between(QML, "id: batchReviewDialog", "id: playlistSortWarning")
        self.assertIn("maximumFlickVelocity: 14000", review)
        self.assertIn("flickDeceleration: 18000", review)
        self.assertIn("event.pixelDelta.y * 2.8", review)
        self.assertIn("batchReviewList.contentY - delta", review)


if __name__ == "__main__":
    unittest.main(verbosity=2)
