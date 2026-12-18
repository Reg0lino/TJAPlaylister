from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_PATH = ROOT / "tja_playlister_app.py"
QML_PATH = ROOT / "qml" / "Main.qml"
APP = APP_PATH.read_text(encoding="utf-8")
QML = QML_PATH.read_text(encoding="utf-8")


def method_block(source: str, method_name: str, next_method_name: str) -> str:
    start = source.find(f"def {method_name}(")
    end = source.find(f"def {next_method_name}(", start + 1)
    if start < 0 or end <= start:
        raise AssertionError(f"Could not isolate {method_name} before {next_method_name}")
    return source[start:end]


class SmartImportReviewContractTests(unittest.TestCase):
    def test_unique_exact_match_with_alternatives_is_accepted_not_reviewed(self):
        handler = method_block(APP, "_on_batch_match_finished", "applyBatchImportSelections")
        self.assertIn('exact_candidates = [candidate for candidate in candidates if candidate.get("exact")]', handler)
        self.assertIn("if exact_count == 1 and len(exact_candidates) == 1:", handler)
        self.assertIn("auto_identities.append(identity)", handler)
        self.assertIn('"selected": False', handler)
        self.assertNotIn("preselected_count", handler)
        self.assertNotIn('selected = bool(candidate.get("selected") and selectable)', handler)

    def test_populate_browser_clears_previous_filters_before_batch_filter(self):
        apply_block = method_block(APP, "_apply_batch_to_browser", "setBatchCandidateSelected")
        for expected in (
            "self.songs_proxy.clear_batch_filter()",
            'self.songs_proxy.set_search("")',
            'self.songs_proxy.set_platform("All platforms")',
            'self.songs_proxy.set_version("All versions")',
            'self.songs_proxy.set_category("All categories")',
            "self.songs_proxy.set_show_selected(False)",
            "self.songs_proxy.set_batch_filter(valid_identities)",
        ):
            self.assertIn(expected, apply_block)
        self.assertIn("return True", apply_block)

    def test_existing_batch_dialog_still_sends_pasted_text_to_bridge(self):
        self.assertIn("id: batchInputDialog", QML)
        self.assertIn("id: batchPasteArea", QML)
        self.assertIn("bridge.analyzeBatchImport(batchPasteArea.text)", QML)
        self.assertIn("bridge.applyBatchImportSelections()", QML)

    def test_review_dialog_only_closes_after_success_signal(self):
        review_block = QML[QML.find("id: batchReviewDialog"):QML.find("id: playlistSortWarning")]
        self.assertIn("bridge.applyBatchImportSelections()", review_block)
        self.assertIn("onBatchImportCompleted", QML)
        self.assertIn("batchReviewDialog.close()", QML)

    def test_app_python_syntax(self):
        ast.parse(APP)


if __name__ == "__main__":
    unittest.main(verbosity=2)
