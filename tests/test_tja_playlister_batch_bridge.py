"""Runtime regression tests for TJAPlaylister's catalog and batch bridge."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication

from tja_playlister_app import BatchMatchWorker, TJAPlaylisterBridge


class BatchBridgeRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.qt_app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        with patch("tja_playlister_app.load_playlists_from_songs", return_value=[]):
            self.bridge = TJAPlaylisterBridge(Path(self.temp_dir.name))
        self.addCleanup(self.bridge.prepareForShutdown)

        self.rows = [
            {
                "identity": "identity-alpha", "hash": "a" * 32,
                "title": "Alpha Track", "subtitle": "Mapper A",
                "playlistable": True, "selected": False,
                "search_text": "alpha track mapper a",
                "ese_platforms": [], "ese_versions": [],
                "categories": ["Other"], "category": "Other",
            },
            {
                "identity": "identity-beta", "hash": "b" * 32,
                "title": "Beta Track", "subtitle": "Mapper B",
                "playlistable": True, "selected": False,
                "search_text": "beta track mapper b",
                "ese_platforms": [], "ese_versions": [],
                "categories": ["Other"], "category": "Other",
            },
        ]
        self.bridge._catalog_rows = self.rows
        self.bridge.songs_source.setRows(self.rows)
        self.bridge._current_entries = [
            {"hash": "existing-hash", "title": "Existing Playlist Song", "subtitle": ""}
        ]

    def test_batch_worker_matches_its_catalog_snapshot(self) -> None:
        source_rows = [dict(self.rows[0])]
        worker = BatchMatchWorker("Alpha Track", source_rows)
        source_rows[0]["title"] = "Changed After Worker Creation"
        results: list[list[dict]] = []
        errors: list[str] = []
        worker.finished.connect(results.append)
        worker.failed.connect(errors.append)
        worker.run()
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0][0]["status"], "auto")
        self.assertEqual(results[0][0]["candidates"][0]["title"], "Alpha Track")

    def test_batch_filter_selects_catalog_rows_without_editing_playlist(self) -> None:
        original_playlist = [dict(row) for row in self.bridge._current_entries]
        self.bridge._apply_batch_to_browser(["identity-alpha", "missing-identity", "identity-alpha"])
        self.assertTrue(self.rows[0]["selected"])
        self.assertFalse(self.rows[1]["selected"])
        self.assertEqual(self.bridge.selectedCount, 1)
        self.assertTrue(self.bridge.songs_proxy.batch_active)
        self.assertEqual(self.bridge.songs_proxy.batch_identities, {"identity-alpha"})
        self.assertEqual(self.bridge._current_entries, original_playlist)

    def test_reviewed_and_auto_matches_combine_before_browser_selection(self) -> None:
        original_playlist = [dict(row) for row in self.bridge._current_entries]
        self.bridge._batch_auto_identities = ["identity-alpha"]
        self.bridge.batch_review_model.setRows([
            {"kind": "header", "query": "Line 2: Beta Track"},
            {"kind": "candidate", "identity": "identity-beta", "selected": True, "selectable": True},
        ])
        completed: list[bool] = []
        self.bridge.batchImportCompleted.connect(lambda: completed.append(True))
        self.bridge.applyBatchImportSelections()
        self.assertTrue(self.rows[0]["selected"])
        self.assertTrue(self.rows[1]["selected"])
        self.assertEqual(self.bridge.songs_proxy.batch_identities, {"identity-alpha", "identity-beta"})
        self.assertEqual(self.bridge.selectedCount, 2)
        self.assertEqual(self.bridge._current_entries, original_playlist)
        self.assertEqual(completed, [True])

    def test_reset_search_and_batch_keeps_existing_selection(self) -> None:
        self.bridge.setSongSelected("identity-alpha", True)
        self.bridge.songs_proxy.set_search("alpha")
        self.bridge.songs_proxy.set_batch_filter(["identity-alpha"])
        self.bridge.resetSearchAndBatch()
        self.assertEqual(self.bridge.songs_proxy.query, "")
        self.assertFalse(self.bridge.songs_proxy.batch_active)
        self.assertEqual(self.bridge.songs_proxy.batch_identities, set())
        self.assertTrue(self.rows[0]["selected"])
        self.assertFalse(self.rows[1]["selected"])
        self.assertEqual(self.bridge.selectedCount, 1)

    def test_show_selected_overrides_search_and_batch_filters_without_changing_checks(self) -> None:
        self.bridge.setSongSelected("identity-alpha", True)
        self.bridge.songs_proxy.set_search("alpha")
        self.bridge.songs_proxy.set_batch_filter(["identity-beta"])
        self.assertEqual(self.bridge.songs_proxy.rowCount(), 0)

        self.bridge.toggleShowSelected()
        self.assertTrue(self.bridge.showSelected)
        self.assertEqual(self.bridge.songs_proxy.rowCount(), 1)
        source_index = self.bridge.songs_proxy.mapToSource(self.bridge.songs_proxy.index(0, 0))
        self.assertEqual(self.bridge.songs_source.rows[source_index.row()]["identity"], "identity-alpha")
        self.assertTrue(self.rows[0]["selected"])
        self.assertFalse(self.rows[1]["selected"])

        self.bridge.toggleShowSelected()
        self.assertFalse(self.bridge.showSelected)
        self.assertEqual(self.bridge.songs_proxy.rowCount(), 0)
        self.assertTrue(self.rows[0]["selected"])

    def test_reset_catalog_filters_restores_full_catalog_and_keeps_checks(self) -> None:
        self.bridge.setSongSelected("identity-alpha", True)
        self.bridge.songs_proxy.set_search("beta")
        self.bridge.songs_proxy.set_platform("Switch")
        self.bridge.songs_proxy.set_version("Taiko 2020")
        self.bridge.songs_proxy.set_category("Pop")
        self.bridge.songs_proxy.set_batch_filter(["identity-beta"])
        self.bridge.songs_proxy.set_show_selected(True)

        controls_reset: list[bool] = []
        self.bridge.filterControlsReset.connect(lambda: controls_reset.append(True))
        self.bridge.resetCatalogFilters()

        proxy = self.bridge.songs_proxy
        self.assertEqual(proxy.query, "")
        self.assertEqual(proxy.platform, "All platforms")
        self.assertEqual(proxy.version, "All versions")
        self.assertEqual(proxy.category, "All categories")
        self.assertFalse(proxy.batch_active)
        self.assertEqual(proxy.batch_identities, set())
        self.assertFalse(proxy.show_selected)
        self.assertEqual(proxy.rowCount(), 2)
        self.assertTrue(self.rows[0]["selected"])
        self.assertFalse(self.rows[1]["selected"])
        self.assertEqual(self.bridge.selectedCount, 1)
        self.assertEqual(controls_reset, [True])


if __name__ == "__main__":
    unittest.main(verbosity=2)
