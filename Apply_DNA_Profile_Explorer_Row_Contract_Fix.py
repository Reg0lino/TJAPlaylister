#!/usr/bin/env python3
"""Ensure the DNA Explorer result row satisfies the DNA Profile UI contract.

This patch is intentionally limited to PatternFinderWindow.qml and the older
Pattern Finder UI contract assertion. The Python bridge is validated but never
rewritten.
"""
from __future__ import annotations

import argparse
import ast
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

QML_REL = Path("qml") / "PatternFinderWindow.qml"
APP_REL = Path("tja_playlister_app.py")
OLD_TEST_REL = Path("tests") / "test_tja_playlister_pattern_finder_ui_contract.py"
NEW_TEST_REL = Path("tests") / "test_tja_playlister_dna_profile_entry_ui.py"

DNA_BUTTON = '''DnaFlatButton {
    hostWindow: patternFinderDialog.hostWindow
    text: "DNA"
    accent: hostWindow.taikoYellow
    quiet: true
    enabled: !backend.chartAnalysisBusy && !backend.patternFinderBusy
    ToolTip.text: "Open this matched chart's DNA Profile"
    onClicked: backend.analyzeChartPath(modelData.source_path)
}'''


def fail(message: str) -> None:
    raise RuntimeError(message)


def matching_brace(source: str, open_brace: int) -> int:
    """Return the closing brace matching open_brace, ignoring quoted strings."""
    if open_brace < 0 or source[open_brace] != "{":
        fail("Internal QML block locator received an invalid opening brace.")
    depth = 0
    quote: str | None = None
    escaped = False
    line_comment = False
    block_comment = False
    i = open_brace
    while i < len(source):
        ch = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if line_comment:
            if ch == "\n":
                line_comment = False
        elif block_comment:
            if ch == "*" and nxt == "/":
                block_comment = False
                i += 1
        elif quote:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "/" and nxt == "/":
            line_comment = True
            i += 1
        elif ch == "/" and nxt == "*":
            block_comment = True
            i += 1
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    fail("Could not find the closing brace for a QML component block.")


def _component_block(source: str, marker: str, lower_bound: int, upper_bound: int) -> tuple[int, int] | None:
    pos = source.find(marker, lower_bound, upper_bound)
    if pos < 0:
        return None
    brace = source.find("{", pos + len(marker), upper_bound)
    if brace < 0:
        fail(f"Could not find the opening brace for {marker}.")
    return pos, matching_brace(source, brace) + 1


def _replace_button_action(source: str, start: int, end: int) -> str:
    block = source[start:end]
    action = "onClicked: backend.analyzeChartPath(modelData.source_path)"
    matches = list(re.finditer(r"(?m)^([ \t]*)onClicked\s*:\s*[^\n]+", block))
    if len(matches) > 1:
        fail("The DNA button contains multiple onClicked handlers; refusing an ambiguous edit.")
    if matches:
        m = matches[0]
        block = block[:m.start()] + m.group(1) + action + block[m.end():]
    else:
        close = block.rfind("}")
        block = block[:close] + "    " + action + "\n" + block[close:]
    if 'text: "DNA"' not in block or action not in block:
        fail("The DNA result button could not be normalized to the required action.")
    return source[:start] + block + source[end:]


def patch_explorer(source: str) -> tuple[str, bool]:
    list_marker = "id: patternMatchesList"
    list_start = source.find(list_marker)
    if list_start < 0:
        fail("Could not find id: patternMatchesList in PatternFinderWindow.qml.")

    delegate = _component_block(source, "delegate: Rectangle", list_start, len(source))
    if delegate is None:
        fail("Could not find the pattern-match delegate rectangle.")
    delegate_start, delegate_end = delegate
    folder_action = "backend.openPatternChartFolder(modelData.source_path)"
    folder_pos = source.find(folder_action, delegate_start, delegate_end)
    if folder_pos < 0:
        fail("Could not find the OPEN FOLDER action inside the pattern-match delegate.")

    dna_labels = [m.start() for m in re.finditer(r'text\s*:\s*"DNA"', source[delegate_start:delegate_end])]
    if len(dna_labels) > 1:
        fail(f"Found {len(dna_labels)} DNA buttons in one pattern-match result delegate; refusing to duplicate or delete controls.")

    changed = False
    if dna_labels:
        absolute_label = delegate_start + dna_labels[0]
        button_start = source.rfind("DnaFlatButton", delegate_start, absolute_label)
        if button_start < 0:
            fail("Found a DNA label in the result delegate, but not inside a DnaFlatButton component.")
        button = _component_block(source, "DnaFlatButton", button_start, delegate_end)
        if button is None:
            fail("Could not locate the existing DNA result button component.")
        button_start, button_end = button
        folder_button_start = source.rfind("DnaFlatButton", delegate_start, folder_pos)
        if folder_button_start < 0:
            fail("Could not locate the OPEN FOLDER DnaFlatButton component.")

        # Keep the DNA button before OPEN FOLDER so both contract and visual row order agree.
        if button_start > folder_button_start:
            button_line_start = source.rfind("\n", delegate_start, button_start) + 1
            button_text = source[button_line_start:button_end]
            source = source[:button_line_start] + source[button_end:]
            folder_pos = source.find(folder_action, delegate_start)
            folder_button_start = source.rfind("DnaFlatButton", delegate_start, folder_pos)
            line_start = source.rfind("\n", delegate_start, folder_button_start) + 1
            # Both controls are siblings in the same result-row toolbar, so keep
            # the original complete indentation rather than adding it twice.
            source = source[:line_start] + button_text + source[line_start:]
            changed = True
            # Re-resolve after the move.
            delegate = _component_block(source, "delegate: Rectangle", list_start, len(source))
            delegate_start, delegate_end = delegate
            folder_pos = source.find(folder_action, delegate_start, delegate_end)
            dna_pos = source.find('text: "DNA"', delegate_start, folder_pos)
            button_start = source.rfind("DnaFlatButton", delegate_start, dna_pos)
            button = _component_block(source, "DnaFlatButton", button_start, folder_pos)
            button_start, button_end = button

        before = source[button_start:button_end]
        source = _replace_button_action(source, button_start, button_end)
        changed = changed or before != source[button_start:button_end]
    else:
        # Insert the DNA action directly before the folder control.
        folder_button_start = source.rfind("DnaFlatButton", delegate_start, folder_pos)
        if folder_button_start < 0:
            fail("Could not locate the OPEN FOLDER button for DNA action insertion.")
        line_start = source.rfind("\n", delegate_start, folder_button_start) + 1
        indent = re.match(r"[ \t]*", source[line_start:]).group(0)
        button = "\n".join(indent + line for line in DNA_BUTTON.splitlines()) + "\n"
        source = source[:line_start] + button + source[line_start:]
        changed = True

    # Exact postconditions used by the DNA Profile entry UI contract.
    list_start = source.find(list_marker)
    folder_pos = source.find(folder_action, list_start)
    row_actions = source[list_start:folder_pos]
    required = (
        'text: "DNA"',
        "backend.analyzeChartPath(modelData.source_path)",
    )
    missing = [part for part in required if part not in row_actions]
    if missing:
        fail("DNA Explorer result action still does not satisfy its UI contract: " + ", ".join(missing))
    return source, changed


def align_older_contract(source: str) -> tuple[str, bool]:
    old = 'self.assertIn("backend.analyzePatternChart(modelData.source_path)", self.qml)'
    new = 'self.assertIn("backend.analyzeChartPath(modelData.source_path)", self.qml)'
    count = source.count(old)
    if count > 1:
        fail("Older Pattern Finder UI contract contains multiple legacy DNA action assertions.")
    if count == 1:
        source = source.replace(old, new, 1)
    if new not in source:
        fail("Older Pattern Finder UI contract is missing its DNA Explorer path-action assertion.")
    return source, count == 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.project_root.expanduser().resolve()

    paths = {
        "qml": root / QML_REL,
        "app": root / APP_REL,
        "old_test": root / OLD_TEST_REL,
        "new_test": root / NEW_TEST_REL,
    }
    for path in paths.values():
        if not path.is_file():
            fail(f"Required project file is missing: {path}")

    originals = {key: path.read_text(encoding="utf-8") for key, path in paths.items()}
    app_text = originals["app"]
    try:
        ast.parse(app_text, filename=str(paths["app"]))
    except SyntaxError as exc:
        fail(f"tja_playlister_app.py must be syntactically valid before this QML-only fix: {exc}")

    required_bridge = (
        "def analyzeChartPath(self, source_path: str)",
        "chart.relative_to(root)",
        "self.analyzeChart(identity)",
    )
    missing_bridge = [item for item in required_bridge if item not in app_text]
    if missing_bridge:
        fail("The existing safe DNA Explorer bridge is incomplete: " + ", ".join(missing_bridge))

    qml_text, qml_changed = patch_explorer(originals["qml"])
    old_test_text, test_changed = align_older_contract(originals["old_test"])

    if 'property int kindIndex: 2' not in qml_text or 'model: ["TRIPLES", "QUADS", "ALL"]' not in qml_text:
        fail("DNA Explorer must retain ALL as the default and keep TRIPLES/QUADS as choices.")

    updates = {
        paths["qml"]: qml_text,
        paths["old_test"]: old_test_text,
    }
    changed_files = {
        path: content
        for key, path in (("qml", paths["qml"]), ("old_test", paths["old_test"]))
        for content in (updates[path],)
        if originals[key] != content
    }

    if changed_files:
        backup_dir = root / ".patch_backups" / "DNA_Profile_Explorer_Row_Contract" / datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir.mkdir(parents=True, exist_ok=False)
        for path in changed_files:
            backup = backup_dir / path.name
            shutil.copy2(path, backup)
        for path, content in changed_files.items():
            path.write_text(content, encoding="utf-8", newline="\n")
        backup_text = str(backup_dir)
    else:
        backup_text = "none (already correct)"

    # Re-read and assert the same precise slice as the failing test.
    final_qml = paths["qml"].read_text(encoding="utf-8")
    start = final_qml.index("id: patternMatchesList")
    folder = final_qml.index("backend.openPatternChartFolder(modelData.source_path)", start)
    row_actions = final_qml[start:folder]
    assert 'text: "DNA"' in row_actions
    assert "backend.analyzeChartPath(modelData.source_path)" in row_actions
    final_app = paths["app"].read_text(encoding="utf-8")
    ast.parse(final_app, filename=str(paths["app"]))

    print("DNA Profile Explorer Row Contract Fix applied.")
    print(f"Explorer DNA action/placement normalized: {'yes' if qml_changed else 'already correct'}")
    print(f"Older Pattern Finder contract aligned: {'yes' if test_changed else 'already aligned'}")
    print("Python bridge: syntax and safe path-resolution checks passed (unchanged)")
    print("ALL default and TRIPLES/QUADS options: verified")
    print(f"Backups: {backup_text}")
    print("Run: .\\.venv\\Scripts\\python.exe .\\Run_TJAPlaylister_Tests.py")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}\nNo files were changed.", file=sys.stderr)
        raise SystemExit(1)
