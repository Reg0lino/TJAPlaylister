from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication

from tja_playlister_app import TJAPlaylisterBridge


class BatchImportFlowTests(unittest.TestCase):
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
                "title": "Alpha Track", "subtitle": "Artist A",
                "playlistable": True, "selected": False,
                "search_text": "alpha track artist a", "ese_platforms": [],
                "ese_versions": [], "categories": ["Other"], "category": "Other",
            },
            {
                "identity": "identity-beta", "hash": "b" * 32,
                "title": "Beta Track", "subtitle": "Artist B",
                "playlistable": True, "selected": False,
                "search_text": "beta track artist b", "ese_platforms": [],
                "ese_versions": [], "categories": ["Other"], "category": "Other",
            },
        ]
        self.bridge._catalog_rows = self.rows
        self.bridge.songs_source.setRows(self.rows)

    def test_unique_exact_is_accepted_even_when_fuzzy_alternatives_exist(self) -> None:
        ready: list[bool] = []
        self.bridge.batchImportReady.connect(lambda: ready.append(True))
        groups = [{
            "line_number": 1,
            "query": "Alpha Track",
            "status": "review",
            "exact_count": 1,
            "candidates": [
                {
                    "identity": "identity-alpha", "hash": "a" * 32,
                    "title": "Alpha Track", "subtitle": "Artist A",
                    "playlistable": True, "selected": True, "exact": True,
                    "match_label": "Exact catalog title", "match_score": 100,
                },
                {
                    "identity": "identity-beta", "hash": "b" * 32,
                    "title": "Beta Track", "subtitle": "Artist B",
                    "playlistable": True, "selected": False, "exact": False,
                    "match_label": "Similar title", "match_score": 74,
                },
            ],
        }]

        self.bridge._on_batch_match_finished(groups)

        self.assertEqual(ready, [])
        self.assertEqual(self.bridge.batch_review_model.rows, [])
        self.assertEqual(self.bridge.songs_proxy.batch_identities, {"identity-alpha"})
        self.assertTrue(self.rows[0]["selected"])
        self.assertFalse(self.rows[1]["selected"])
        self.assertEqual(self.bridge.songs_proxy.rowCount(), 1)

    def test_populate_browser_clears_previous_filters_and_keeps_auto_matches(self) -> None:
        self.bridge.songs_proxy.set_search("not present")
        self.bridge.songs_proxy.set_platform("Switch")
        self.bridge.songs_proxy.set_version("Taiko 2020")
        self.bridge.songs_proxy.set_category("Pop")
        self.bridge._batch_auto_identities = ["identity-alpha"]
        self.bridge.batch_review_model.setRows([
            {"kind": "header", "query": "Line 2: Beta Track"},
            {
                "kind": "candidate", "identity": "identity-beta",
                "selected": True, "selectable": True,
            },
        ])
        completed: list[bool] = []
        self.bridge.batchImportCompleted.connect(lambda: completed.append(True))

        self.bridge.applyBatchImportSelections()

        self.assertEqual(completed, [True])
        self.assertEqual(self.bridge.songs_proxy.query, "")
        self.assertEqual(self.bridge.songs_proxy.platform, "All platforms")
        self.assertEqual(self.bridge.songs_proxy.version, "All versions")
        self.assertEqual(self.bridge.songs_proxy.category, "All categories")
        self.assertFalse(self.bridge.songs_proxy.show_selected)
        self.assertEqual(self.bridge.songs_proxy.batch_identities, {"identity-alpha", "identity-beta"})
        self.assertEqual(self.bridge.songs_proxy.rowCount(), 2)
        self.assertTrue(all(row["selected"] for row in self.rows))


if __name__ == "__main__":
    unittest.main(verbosity=2)
