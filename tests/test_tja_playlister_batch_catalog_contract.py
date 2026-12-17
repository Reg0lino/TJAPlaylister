from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "tja_playlister_app.py").read_text(encoding="utf-8")
QML = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")


def block_between(source: str, start: str, end: str) -> str:
    left = source.index(start)
    right = source.index(end, left + len(start))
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
        analyze = block_between(APP, "def analyzeBatchImport(self, text: str)", "def _on_batch_import_scan_finished")
        self.assertIn("BatchMatchWorker(self._batch_import_text, self._catalog_rows)", analyze)
        self.assertNotIn("CatalogScanner", analyze)

    def test_batch_results_select_catalog_rows_and_never_append_to_playlist(self):
        apply_results = block_between(APP, "def applyBatchImportResults(self)", "def addSelectedSongs(self)")
        self.assertIn("self.songs_source.set_selected_many(resolved_identities, True)", apply_results)
        self.assertIn("self.songs_proxy.set_batch_filter(resolved_identities)", apply_results)
        self.assertNotIn("_current_entries.append", apply_results)
        self.assertNotIn("addSelectedSongs", apply_results)

    def test_show_selected_overrides_filters_without_changing_selection(self):
        filter_method = block_between(APP, "def filterAcceptsRow(", "def _difficulty_sort_value")
        self.assertLess(filter_method.index("if self.show_selected"), filter_method.index("if self.batch_identities"))
        self.assertIn('return bool(row.get("selected"))', filter_method)
        toggle = block_between(APP, "def toggleShowSelected(self)", "def resetCatalogFilters(self)")
        self.assertIn("set_show_selected(enabled)", toggle)
        self.assertNotIn("clear_selected", toggle)

    def test_reset_clears_filters_but_preserves_selection(self):
        reset = block_between(APP, "def resetCatalogFilters(self)", "def _visible_source_rows(self)")
        self.assertIn('set_search("")', reset)
        self.assertIn('set_platform("All platforms")', reset)
        self.assertIn('set_version("All versions")', reset)
        self.assertIn('set_category("All categories")', reset)
        self.assertIn("set_batch_filter(None)", reset)
        self.assertIn("set_show_selected(False)", reset)
        self.assertNotIn("clear_selected", reset)

    def test_qml_has_selection_counter_reset_show_selected_and_footer_batch_count(self):
        self.assertIn('text: bridge.selectedCount + " SELECTED"', QML)
        self.assertIn('text: "RESET"', QML)
        self.assertIn('"SHOW SELECTED"', QML)
        self.assertEqual(QML.count("BATCH RESULTS ·"), 1)
        self.assertNotIn("BATCH RESULTS ·", block_between(QML, 'id: searchField', 'id: songList'))

    def test_qml_batch_review_is_problem_only_and_has_folder_action(self):
        self.assertIn('title: "REVIEW PROBLEM ENTRIES"', QML)
        self.assertNotIn("NO PROBLEM ENTRIES", QML)
        self.assertIn('onClicked: bridge.openSongFolder(model.identity)', QML)
        self.assertIn('text: "SHOW IN CATALOG  →"', QML)
        self.assertIn('text: "BATCH IMPORT"', QML)
        self.assertNotIn('text: "BATCH ADD"', QML)

    def test_review_scroll_uses_high_velocity_and_faster_wheel(self):
        review = block_between(QML, 'id: batchReviewDialog', 'id: playlistSortWarning')
        self.assertIn("maximumFlickVelocity: 52000", review)
        self.assertIn("flickDeceleration: 2600", review)
        self.assertIn("pixelDelta.y * 6.5", review)


if __name__ == "__main__":
    unittest.main(verbosity=2)
