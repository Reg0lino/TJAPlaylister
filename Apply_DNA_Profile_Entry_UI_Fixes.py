#!/usr/bin/env python3
"""Apply the Chart DNA Profile entry UI fixes to TJAPlaylister.

Targets the current Reg0lino/TJAPlaylister main-branch layout. The patcher
also repairs adjacent duplicate @Slot/method headers left by the previous local
patch attempt. It refuses unexpected source layouts rather than making speculative edits.
"""
from __future__ import annotations

import argparse
import ast
import re
import shutil
import sys
import uuid
from datetime import datetime
from pathlib import Path


PATCH_NAME = "DNA Profile Entry UI Fixes"
PROGRESS_HEADER = (
    "    @Slot(int, int, str)\n"
    "    def _on_chart_analysis_progress(self, current: int, total: int, source_path: str) -> None:\n"
)

ANALYZE_CHART_PATH_METHOD = '''    @Slot(str)
    def analyzeChartPath(self, source_path: str):  # noqa: N802 - QML API
        """Open the DNA Profile for a chart path returned by DNA Explorer."""
        if self._chart_analysis_busy:
            self._set_status("A CHART DNA analysis is already running.")
            return

        try:
            root = self._songs_root.resolve(strict=True)
            chart = (root / Path(str(source_path or ""))).resolve(strict=True)
            chart.relative_to(root)
        except (OSError, RuntimeError, ValueError):
            self._warn(
                "CHART FILE NOT FOUND",
                "This DNA Explorer result no longer points to a chart inside the configured Songs folder.",
            )
            return

        if not chart.is_file() or chart.suffix.casefold() != ".tja":
            self._warn(
                "CHART FILE NOT FOUND",
                "This DNA Explorer result no longer points to an available TJA file.",
            )
            return

        target_key = os.path.normcase(os.path.abspath(str(chart))).casefold()
        for row in self.songs_source.rows:
            raw_paths = row.get("paths") or [row.get("path")]
            for raw_path in raw_paths:
                if not raw_path:
                    continue
                candidate = Path(str(raw_path)).expanduser()
                if not candidate.is_absolute():
                    candidate = root / candidate
                candidate_key = os.path.normcase(
                    os.path.abspath(str(candidate.resolve(strict=False)))
                ).casefold()
                if candidate_key == target_key:
                    identity = str(row.get("identity") or "")
                    if identity:
                        self.analyzeChart(identity)
                        return

        self._warn(
            "CHART NOT IN CATALOG",
            "This DNA Explorer result is no longer represented in the current Songs catalog. Refresh the library and try again.",
        )

'''

PLAYLIST_DNA_BUTTON = '''DnaFlatButton {
    hostWindow: window
    text: "DNA"
    accent: window.taikoYellow
    quiet: true
    padding: 4
    Layout.preferredWidth: 42
    Layout.preferredHeight: 30
    enabled: model.available && model.identity.length > 0 && !bridge.chartAnalysisBusy
    ToolTip.text: "Open this song's DNA Profile"
    onClicked: bridge.analyzeChart(model.identity)
}'''

EXPLORER_DNA_BUTTON = '''DnaFlatButton {
    hostWindow: patternFinderDialog.hostWindow
    text: "DNA"
    accent: hostWindow.taikoYellow
    quiet: true
    enabled: String(modelData.source_path || "").length > 0 && !backend.chartAnalysisBusy
    ToolTip.text: "Open this chart's DNA Profile"
    onClicked: backend.analyzeChartPath(modelData.source_path)
}'''

TEST_FILE = '''from __future__ import annotations

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class DnaProfileEntryUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        cls.explorer = (ROOT / "qml" / "PatternFinderWindow.qml").read_text(encoding="utf-8")
        cls.app = (ROOT / "tja_playlister_app.py").read_text(encoding="utf-8")
        ast.parse(cls.app)

    def test_playlist_entries_have_a_dna_profile_action(self):
        start = self.main.index("id: playlistList")
        folder = self.main.index("bridge.openPlaylistSongFolder(index)", start)
        play = self.main.index("bridge.playPlaylistSong(index)", folder)
        row_actions = self.main[start:play]
        self.assertIn('text: "DNA"', row_actions)
        self.assertIn("onClicked: bridge.analyzeChart(model.identity)", row_actions)
        self.assertIn("model.available && model.identity.length > 0", row_actions)

    def test_explorer_chart_results_have_a_dna_profile_action(self):
        start = self.explorer.index("id: patternMatchesList")
        folder = self.explorer.index("backend.openPatternChartFolder(modelData.source_path)", start)
        row_actions = self.explorer[start:folder]
        self.assertIn('text: "DNA"', row_actions)
        self.assertIn("backend.analyzeChartPath(modelData.source_path)", row_actions)

    def test_explorer_pattern_filter_defaults_to_all(self):
        self.assertIn('model: ["TRIPLES", "QUADS", "ALL"]', self.explorer)
        self.assertIn("property int kindIndex: 2", self.explorer)

    def test_path_action_is_contained_and_resolves_to_a_catalog_identity(self):
        self.assertIn("def analyzeChartPath(self, source_path: str)", self.app)
        self.assertIn("chart.relative_to(root)", self.app)
        self.assertIn("self.analyzeChart(identity)", self.app)
        self.assertEqual(self.app.count("def _on_chart_analysis_progress("), 1)


if __name__ == "__main__":
    unittest.main()
'''


def fail(message: str) -> None:
    raise RuntimeError(message)


def repair_adjacent_duplicate_method_headers(app_text: str) -> tuple[str, list[str]]:
    """Remove repeated adjacent @Slot + def header pairs, keeping one copy.

    A previous patch run could duplicate more than one method declaration. The
    duplicate pair contains no executable body, so retaining its first copy and
    dropping the immediately repeated pair restores the original method body.
    This deliberately requires the two decorator lines and two def lines to be
    byte-for-byte identical; unrelated or non-adjacent definitions are untouched.
    """
    lines = app_text.splitlines(keepends=True)
    repaired_methods: list[str] = []
    output: list[str] = []
    index = 0

    while index < len(lines):
        if index + 3 < len(lines):
            decorator = lines[index]
            definition = lines[index + 1]
            duplicate_decorator = lines[index + 2]
            duplicate_definition = lines[index + 3]
            indentation = decorator[:len(decorator) - len(decorator.lstrip())]
            is_slot = decorator.lstrip().startswith("@Slot(")
            is_definition = definition.startswith(indentation + "def ")
            exact_duplicate = decorator == duplicate_decorator and definition == duplicate_definition
            if indentation == "    " and is_slot and is_definition and exact_duplicate:
                method_match = re.match(r"\s*def\s+([A-Za-z_]\w*)\s*\(", definition)
                method_name = method_match.group(1) if method_match else "<unknown>"
                repaired_methods.append(method_name)
                output.extend((decorator, definition))
                index += 4
                continue

        output.append(lines[index])
        index += 1

    repaired_text = "".join(output)
    return repaired_text, repaired_methods


def patch_app(app_text: str) -> tuple[str, list[str], bool]:
    app_text, repaired_methods = repair_adjacent_duplicate_method_headers(app_text)
    method_marker = re.search(r"(?m)^    def analyzeChartPath\(", app_text)
    added_method = False
    if method_marker:
        # Replace a previously inserted version of this slot with the validated
        # implementation below. This avoids retaining an incomplete/unsafe local
        # attempt while preserving every surrounding bridge method.
        method_match = re.search(
            r"(?m)^    @Slot\(str\)\n    def analyzeChartPath\([^\n]*\n",
            app_text,
        )
        if not method_match:
            fail("analyzeChartPath exists but is not declared as the expected @Slot(str) method.")
        next_method = re.search(r"(?m)^    (?:@Slot|def )", app_text[method_match.end():])
        if not next_method:
            fail("Could not find the next bridge method after analyzeChartPath.")
        method_end = method_match.end() + next_method.start()
        app_text = app_text[:method_match.start()] + ANALYZE_CHART_PATH_METHOD + app_text[method_end:]
    else:
        if app_text.count(PROGRESS_HEADER) != 1:
            fail("Expected exactly one chart-analysis progress handler before adding the path action.")
        app_text = app_text.replace(PROGRESS_HEADER, ANALYZE_CHART_PATH_METHOD + PROGRESS_HEADER, 1)
        added_method = True
    try:
        ast.parse(app_text, filename="tja_playlister_app.py")
    except SyntaxError as exc:
        fail(f"tja_playlister_app.py still has a syntax error after the targeted repair: {exc}")
    return app_text, repaired_methods, added_method


def insert_before_action(text: str, action_marker: str, button_source: str, label: str,
                         search_start: int = 0) -> tuple[str, bool]:
    action_pos = text.find(action_marker, search_start)
    if action_pos < 0:
        fail(f"Could not find the {label} action anchor in the expected QML file.")
    block_start = text.rfind("{", search_start, action_pos)
    component_start = text.rfind("DnaFlatButton", search_start, action_pos)
    if component_start >= 0 and component_start > text.rfind("}", search_start, action_pos):
        # The target action is already inside a DnaFlatButton; step back to its declaration.
        line_start = text.rfind("\n", search_start, component_start) + 1
    else:
        # Use the nearest component declaration immediately preceding the action.
        component_candidates = [
            text.rfind("SongActionButton {", search_start, action_pos),
            text.rfind("DnaFlatButton {", search_start, action_pos),
        ]
        component_start = max(component_candidates)
        if component_start < 0:
            fail(f"Could not identify the {label} button block for insertion.")
        line_start = text.rfind("\n", search_start, component_start) + 1
    indent_match = re.match(r"[ \t]*", text[line_start:])
    indent = indent_match.group(0) if indent_match else ""
    button = "\n".join(indent + line for line in button_source.splitlines()) + "\n"
    return text[:line_start] + button + text[line_start:], True


def _replace_existing_dna_action(text: str, label_pos: int, action: str, label: str) -> str:
    button_end = text.find("}", label_pos)
    if button_end < 0:
        fail(f"Could not locate the end of the existing {label} DNA button.")
    button_block = text[label_pos:button_end]
    updated, count = re.subn(r"onClicked:\s*[^\n}]+", f"onClicked: {action}", button_block, count=1)
    if count != 1:
        fail(f"The existing {label} DNA button has no recognizable onClicked action.")
    return text[:label_pos] + updated + text[button_end:]


def patch_main(main_text: str) -> tuple[str, bool]:
    list_start = main_text.find("id: playlistList")
    if list_start < 0:
        fail("Could not find the playlist ListView in qml/Main.qml.")
    folder_action = "bridge.openPlaylistSongFolder(index)"
    play_action = "bridge.playPlaylistSong(index)"
    folder_pos = main_text.find(folder_action, list_start)
    play_pos = main_text.find(play_action, folder_pos + len(folder_action)) if folder_pos >= 0 else -1
    if folder_pos < 0 or play_pos < 0:
        fail("Could not locate the playlist folder/play actions in qml/Main.qml.")
    region = main_text[list_start:play_pos]
    expected_call = "onClicked: bridge.analyzeChart(model.identity)"
    if expected_call in region:
        return main_text, False
    dna_label = region.find('text: "DNA"')
    if dna_label >= 0:
        # Reconcile an earlier local DNA button rather than inserting a duplicate.
        absolute_label = list_start + dna_label
        return _replace_existing_dna_action(
            main_text, absolute_label, "bridge.analyzeChart(model.identity)", "playlist"
        ), False
    return insert_before_action(
        main_text,
        folder_action,
        PLAYLIST_DNA_BUTTON,
        "playlist DNA Profile",
        search_start=list_start,
    )


def patch_explorer(explorer_text: str) -> tuple[str, bool, bool]:
    kind_marker = "property int kindIndex:"
    kind_pos = explorer_text.find(kind_marker)
    if kind_pos < 0:
        fail("Could not find the pattern-kind filter in qml/PatternFinderWindow.qml.")
    kind_line_end = explorer_text.find("\n", kind_pos)
    kind_line = explorer_text[kind_pos:kind_line_end]
    changed_filter = False
    if kind_line.strip() != "property int kindIndex: 2":
        if kind_line.strip() != "property int kindIndex: 0":
            fail(f"Unexpected pattern-kind default: {kind_line.strip()!r}")
        explorer_text = explorer_text[:kind_pos] + "property int kindIndex: 2" + explorer_text[kind_line_end:]
        changed_filter = True

    list_marker = "id: patternMatchesList"
    list_start = explorer_text.find(list_marker)
    if list_start < 0:
        fail("Could not find the DNA Explorer result list in PatternFinderWindow.qml.")
    folder_action = "backend.openPatternChartFolder(modelData.source_path)"
    folder_pos = explorer_text.find(folder_action, list_start)
    if folder_pos < 0:
        fail("Could not find the DNA Explorer result folder action.")
    result_actions = explorer_text[list_start:folder_pos]
    expected_call = "onClicked: backend.analyzeChartPath(modelData.source_path)"
    if expected_call in result_actions:
        return explorer_text, changed_filter, False
    dna_label = result_actions.find('text: "DNA"')
    if dna_label >= 0:
        absolute_label = list_start + dna_label
        return _replace_existing_dna_action(
            explorer_text, absolute_label,
            "backend.analyzeChartPath(modelData.source_path)",
            "DNA Explorer result",
        ), changed_filter, False
    explorer_text, inserted = insert_before_action(
        explorer_text,
        folder_action,
        EXPLORER_DNA_BUTTON,
        "DNA Explorer result DNA Profile",
        search_start=list_start,
    )
    return explorer_text, changed_filter, inserted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", default=".", help="TJAPlaylister project directory (default: current directory).")
    args = parser.parse_args()
    root = Path(args.project_root).expanduser().resolve()
    if not (root / "tja_playlister_app.py").is_file() or not (root / "qml").is_dir():
        print(f"ERROR: {root} does not look like a TJAPlaylister project root.", file=sys.stderr)
        return 2

    paths = {
        "app": root / "tja_playlister_app.py",
        "main": root / "qml" / "Main.qml",
        "explorer": root / "qml" / "PatternFinderWindow.qml",
        "test": root / "tests" / "test_tja_playlister_dna_profile_entry_ui.py",
    }
    if not paths["main"].is_file() or not paths["explorer"].is_file() or not (root / "tests").is_dir():
        print("ERROR: Expected QML and tests files were not found. No files were changed.", file=sys.stderr)
        return 2

    originals = {key: path.read_text(encoding="utf-8") for key, path in paths.items() if key != "test"}
    app_new, repaired_methods, app_added_path_action = patch_app(originals["app"])
    main_new, main_added_button = patch_main(originals["main"])
    explorer_new, filter_changed, explorer_added_button = patch_explorer(originals["explorer"])
    test_new = TEST_FILE
    if paths["test"].exists():
        existing_test = paths["test"].read_text(encoding="utf-8")
        if existing_test != test_new:
            print("ERROR: The DNA Profile UI contract test already exists with different contents. No files were changed.", file=sys.stderr)
            return 2
        test_new = existing_test

    updates = {
        paths["app"]: app_new,
        paths["main"]: main_new,
        paths["explorer"]: explorer_new,
        paths["test"]: test_new,
    }
    changed = {path: content for path, content in updates.items()
               if not path.exists() or path.read_text(encoding="utf-8") != content}
    if not changed:
        print(f"{PATCH_NAME}: already applied; no changes needed.")
        return 0

    backup_dir = root / ".patch_backups" / "DNA_Profile_Entry_UI" / datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir.mkdir(parents=True, exist_ok=True)
    for path in changed:
        if path.exists():
            shutil.copy2(path, backup_dir / path.name)
    for path, content in changed.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    # Final syntax gate after writes; backups remain available for rollback.
    try:
        ast.parse(paths["app"].read_text(encoding="utf-8"), filename=str(paths["app"]))
    except SyntaxError as exc:
        print(f"ERROR: Final Python syntax check failed: {exc}", file=sys.stderr)
        print(f"Backups: {backup_dir}", file=sys.stderr)
        return 1

    print(f"{PATCH_NAME} applied.")
    print(
        "  Repaired duplicate method headers: "
        + (", ".join(repaired_methods) if repaired_methods else "none")
    )
    print(f"  Added safe DNA Explorer path action: {'yes' if app_added_path_action else 'already present'}")
    print(f"  Added playlist DNA button: {'yes' if main_added_button else 'already present'}")
    print(f"  Added Explorer result DNA button: {'yes' if explorer_added_button else 'already present'}")
    print(f"  Set Explorer filter default to ALL: {'yes' if filter_changed else 'already set'}")
    print(f"  Backups: {backup_dir}")
    print("Run: .\\.venv\\Scripts\\python.exe .\\Run_TJAPlaylister_Tests.py")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        print("No files were changed.", file=sys.stderr)
        raise SystemExit(2)
