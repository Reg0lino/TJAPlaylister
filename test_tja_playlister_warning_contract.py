"""Static regression checks for the high-visibility blocking-warning UI."""
from __future__ import annotations

import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent
APP_PATH = ROOT / "tja_playlister_app.py"
QML_PATH = ROOT / "qml" / "Main.qml"


def _bridge_methods() -> dict[str, ast.FunctionDef]:
    tree = ast.parse(APP_PATH.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "TJAPlaylisterBridge":
            return {
                child.name: child
                for child in node.body
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            }
    raise AssertionError("TJAPlaylisterBridge class not found")


def _calls_warning(method: ast.FunctionDef) -> bool:
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "self"
        and node.func.attr == "_warn"
        for node in ast.walk(method)
    )


class TestBlockingWarningContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.methods = _bridge_methods()
        cls.qml = QML_PATH.read_text(encoding="utf-8")

    def test_warning_signal_exists_and_is_emitted_only_during_normal_lifetime(self):
        tree = ast.parse(APP_PATH.read_text(encoding="utf-8"))
        bridge = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "TJAPlaylisterBridge")
        signal = next(
            n for n in bridge.body
            if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "warningRequested" for t in n.targets)
        )
        self.assertIsNotNone(signal)
        self.assertIn("warningRequested.emit", ast.unparse(self.methods["_warn"]))
        self.assertIn("_shutting_down", ast.unparse(self.methods["_warn"]))

    def test_blocked_playlist_navigation_uses_modal_warning(self):
        for method_name in ("newPlaylist", "selectPlaylist", "deletePlaylist", "chooseSongsRoot"):
            with self.subTest(method=method_name):
                self.assertTrue(_calls_warning(self.methods[method_name]))

    def test_prevented_save_and_add_operations_use_modal_warning(self):
        for method_name in ("savePlaylist", "addSelectedSongs", "_on_scan_failed"):
            with self.subTest(method=method_name):
                self.assertTrue(_calls_warning(self.methods[method_name]))

    def test_audio_failure_paths_use_modal_warning(self):
        for method_name in ("playSong", "playPlaylistSong", "_play_chart_audio", "_open_path"):
            with self.subTest(method=method_name):
                self.assertTrue(_calls_warning(self.methods[method_name]))

    def test_qml_receives_warning_signal_and_opens_high_visibility_dialog(self):
        self.assertIn("function onWarningRequested(heading, message)", self.qml)
        self.assertIn("restrictionWarning.open()", self.qml)
        self.assertIn('text: "ACTION BLOCKED"', self.qml)
        self.assertIn('color: "#17090b"', self.qml)
        self.assertIn("UNDERSTOOD", self.qml)

    def test_playlist_arrangement_has_large_list_confirmation_and_remains_editable(self):
        self.assertIn('id: playlistArrangeCombo', self.qml)
        self.assertIn('if (playlistList.count > 20)', self.qml)
        self.assertIn('playlistSortWarning.open()', self.qml)
        self.assertIn('onAccepted: bridge.arrangePlaylist(window.pendingPlaylistSortKey)', self.qml)
        self.assertIn('bridge.reorderPlaylistSong(source, target)', self.qml)

    def test_manual_reordering_returns_arrange_control_to_manual_mode(self):
        self.assertIn("arrangePlaylist", self.methods)
        self.assertIn("sort_playlist_entries", ast.unparse(self.methods["arrangePlaylist"]))
        self.assertIn("_set_playlist_arrange_index(0)", ast.unparse(self.methods["reorderPlaylistSong"]))

    def test_bulk_unload_warning_appears_above_five_tracks(self):
        self.assertIn('if (playlistList.count > 5)', self.qml)
        self.assertIn('bulkUnloadWarning.open()', self.qml)

    def test_routine_status_messages_remain_footer_only(self):
        self.assertIn('self._set_status("Scanning the full Songs library', APP_PATH.read_text(encoding="utf-8"))
        self.assertIn('self._set_status("New playlist draft.', APP_PATH.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
