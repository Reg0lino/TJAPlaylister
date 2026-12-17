#!/usr/bin/env python3
"""Repair the stale Pattern Finder QML block left by Sprint 8 UI Fix 1."""
from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QML = ROOT / "qml" / "Main.qml"
TEST = ROOT / "tests" / "test_tja_playlister_pattern_finder_layout_ui_contract.py"

MARKER = "// SPRINT8_PATTERN_FINDER_LAYOUT_VERSION = 1"
DIALOG_END = "onOpened: { chooseDefaultScope(); refreshData() }"
DIVIDER = "            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: window.line }\n"
TEST_METHOD = '''    def test_pattern_finder_has_only_one_matching_chart_panel(self):
        start = self.qml.index("// SPRINT8_PATTERN_FINDER_LAYOUT_VERSION = 1")
        end = self.qml.index("onOpened: { chooseDefaultScope(); refreshData() }", start)
        dialog_body = self.qml[start:end]
        self.assertEqual(dialog_body.count('text: "MATCHING CHART PATHS · "'), 1)
        self.assertNotIn("height: matchColumn.implicitHeight + 16", dialog_body)


'''


class RepairError(RuntimeError):
    pass


def write_atomic(path: Path, content: str) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    try:
        temp.write_text(content, encoding="utf-8", newline="")
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def repair_qml(source: str) -> tuple[str, bool]:
    if MARKER not in source:
        raise RepairError("Sprint 8 UI Fix 1 marker was not found in Main.qml.")
    marker_at = source.index(MARKER)
    dialog_end = source.find(DIALOG_END, marker_at)
    if dialog_end < 0:
        raise RepairError("Could not locate the end of the Pattern Finder dialog.")

    region = source[marker_at:dialog_end]
    exact_divider = "            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: window.line }"
    offsets = []
    position = 0
    for line in region.splitlines(keepends=True):
        if line.rstrip(chr(13) + chr(10)) == exact_divider:
            offsets.append(position)
        position += len(line)
    count = len(offsets)
    if count == 1:
        return source, False
    if count != 2:
        raise RepairError(
            f"Expected the two Pattern Finder divider anchors from the affected patch, found {count}. "
            "Main.qml was not changed."
        )

    first = marker_at + offsets[0]
    second = marker_at + offsets[1]
    repaired = source[:first] + source[second:]
    return repaired, True


def update_regression_test() -> bool:
    if not TEST.is_file():
        raise RepairError("The Sprint 8 UI layout contract test was not found.")
    source = TEST.read_text(encoding="utf-8")
    if "test_pattern_finder_has_only_one_matching_chart_panel" in source:
        return False
    anchor = "\n\nif __name__ == \"__main__\":"
    if source.count(anchor) != 1:
        raise RepairError("Could not safely add the QML regression test.")
    updated = source.replace(anchor, "\n\n" + TEST_METHOD.rstrip() + anchor, 1)
    write_atomic(TEST, updated)
    return True


def main() -> int:
    if not QML.is_file():
        print("ERROR: Extract this ZIP into the TJAPlaylister project root.")
        return 1
    try:
        source = QML.read_text(encoding="utf-8")
        repaired, changed = repair_qml(source)
        if changed:
            write_atomic(QML, repaired)
        test_added = update_regression_test()
    except (OSError, UnicodeError, RepairError) as exc:
        print(f"ERROR: {exc}")
        return 1

    print("Pattern Finder QML repair complete.")
    print("Removed the stale duplicate matching-chart panel." if changed else "QML already repaired; no QML changes needed.")
    print("Added the duplicate-panel regression test." if test_added else "Regression test already present.")
    print("Please launch the app and run the test suite.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
