#!/usr/bin/env python3
"""Fix Pattern Finder clipping, sizing, and readability after Sprint 8 UI Fix 1."""
from __future__ import annotations
import os
from pathlib import Path
ROOT = Path(__file__).resolve().parent
QML = ROOT / "qml" / "Main.qml"
TEST = ROOT / "tests" / "test_tja_playlister_pattern_finder_layout_ui_contract.py"
SCOPE_TEST = ROOT / "tests" / "test_tja_playlister_pattern_finder_scope_ui_contract.py"
START = "// SPRINT8_PATTERN_FINDER_LAYOUT_VERSION = 1"
END = "onOpened: { chooseDefaultScope(); refreshData() }"
REVISION = "// SPRINT8_PATTERN_FINDER_LAYOUT_REVISION = 2"
class PatchError(RuntimeError):
    pass
def write_atomic(path: Path, content: str) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    try:
        temp.write_text(content, encoding="utf-8", newline="")
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()
def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise PatchError(f"Expected exactly one {label} anchor, found {count}.")
    return source.replace(old, new, 1)
def update_region(block: str, start: str, end: str, edits: list[tuple[str, str, str]]) -> str:
    if block.count(start) != 1:
        raise PatchError(f"Could not uniquely locate Pattern Finder region: {start[:60]!r}.")
    start_at = block.index(start)
    end_at = block.find(end, start_at + len(start))
    if end_at < 0:
        raise PatchError(f"Could not find end of Pattern Finder region: {end[:60]!r}.")
    region = block[start_at:end_at]
    for edit in edits:
        old, new, label = edit[:3]
        expected = edit[3] if len(edit) > 3 else 1
        count = region.count(old)
        if count != expected:
            raise PatchError(f"Expected {expected} {label} anchors, found {count}.")
        region = region.replace(old, new, expected)
    return block[:start_at] + region + block[end_at:]
def patch_qml(source: str) -> tuple[str, bool]:
    if START not in source:
        raise PatchError("Sprint 8 Pattern Finder layout marker was not found in Main.qml.")
    marker_at = source.index(START)
    start_at = source.rfind("    Dialog {", 0, marker_at)
    if start_at < 0 or "id: patternFinderDialog" not in source[start_at:marker_at]:
        raise PatchError("Could not locate the Pattern Finder dialog start.")
    end_at = source.find(END, marker_at)
    if end_at < 0:
        raise PatchError("Could not locate the end of the Pattern Finder dialog.")
    block = source[start_at:end_at]
    if REVISION in block:
        return source, False
    top_edits = [
        ('width: Math.min(1240, window.width - 96)', 'width: Math.min(1200, window.width - 80)', "dialog width"),
        ('height: Math.min(900, window.height - 48)', 'height: Math.min(820, window.height - 96)', "dialog height"),
        ('            anchors.fill: parent\n            clip: true',
         '            anchors.fill: parent\n            anchors.topMargin: 44\n            clip: true', "title-bar inset"),
        ('                spacing: 14', '                spacing: 8', "main content spacing"),
    ]
    for old, new, label in top_edits:
        block = replace_once(block, old, new, label)
    block = replace_once(
        block,
        'text: "CROSS-CHART NOTE PATTERNS"\n                    color: window.taikoYellow\n                    font.pixelSize: Math.round(16 * window.baseFontScale)',
        'text: "CROSS-CHART NOTE PATTERNS"\n                    color: window.taikoYellow\n                    font.pixelSize: Math.round(19 * window.baseFontScale)',
        "main heading font",
    )
    # The scope row sits between the scope label and its progress bar.
    block = update_region(
        block,
        '            RowLayout {\n                Layout.fillWidth: true\n                spacing: 8\n                Text { text: "SCAN SCOPE"',
        '            Rectangle {\n                Layout.fillWidth: true\n                Layout.preferredHeight: 4',
        [
            ('Text { text: "SCAN SCOPE"; color: window.taikoYellow; font.bold: true; font.pixelSize: Math.round(13 * window.baseFontScale) }', 'Text { text: "SCAN SCOPE"; color: window.taikoYellow; font.bold: true; font.pixelSize: Math.round(15 * window.baseFontScale) }', "scope label font"),
            ('Layout.preferredHeight: 42\n                    font.pixelSize: Math.round(13 * window.baseFontScale)', 'Layout.preferredHeight: 44\n                    font.pixelSize: Math.round(15 * window.baseFontScale)', "scope combo height and font"),
            ('font.pixelSize: Math.round(11 * window.baseFontScale)', 'font.pixelSize: Math.round(13 * window.baseFontScale)', "scope badge font"),
        ],
    )
    # Status and error text are both deliberately enlarged.
    block = update_region(
        block,
        '            Text {\n                Layout.fillWidth: true\n                text: bridge.patternFinderStatus',
        '            RowLayout {\n                Layout.fillWidth: true\n                spacing: 10',
        [
            ('font.pixelSize: Math.round(12 * window.baseFontScale)', 'font.pixelSize: Math.round(14 * window.baseFontScale)', "status and error font", 2),
        ],
    )
    # Pattern kind selector and signature search field.
    block = update_region(
        block,
        '            RowLayout {\n                Layout.fillWidth: true\n                spacing: 10\n                ComboBox {',
        '            ColumnLayout {\n                id: patternFinderBody',
        [
            ('Layout.preferredWidth: 170', 'Layout.preferredWidth: 160', "pattern kind width"),
            ('Layout.preferredHeight: 42', 'Layout.preferredHeight: 44', "kind and search field heights", 2),
            ('font.pixelSize: Math.round(13 * window.baseFontScale)', 'font.pixelSize: Math.round(15 * window.baseFontScale)', "pattern kind font"),
            ('font.pixelSize: Math.round(14 * window.baseFontScale)', 'font.pixelSize: Math.round(16 * window.baseFontScale)', "signature field font"),
                    ],
    )
    # Signature panel.
    block = update_region(
        block,
        '                Rectangle {\n                    Layout.fillWidth: true\n                    Layout.minimumWidth: 0\n                    Layout.preferredHeight: 190',
        '                Rectangle {\n                    Layout.fillWidth: true\n                    Layout.minimumWidth: 0\n                    Layout.preferredHeight: 430',
        [
            ('Layout.preferredHeight: 190', 'Layout.preferredHeight: 145', "signature panel height"),
            ('font.pixelSize: Math.round(14 * window.baseFontScale)', 'font.pixelSize: Math.round(16 * window.baseFontScale)', "signature panel header font"),
            ('font.pixelSize: Math.round(12 * window.baseFontScale)', 'font.pixelSize: Math.round(14 * window.baseFontScale)', "signature count and empty-state fonts", 2),
            ('Layout.minimumHeight: 110', 'Layout.minimumHeight: 68', "signature list minimum height"),
            ('height: 54', 'height: 48', "signature row height"),
            ('font.pixelSize: Math.round(11 * window.baseFontScale)', 'font.pixelSize: Math.round(13 * window.baseFontScale)', "signature type and chart count fonts", 2),
            ('font.pixelSize: Math.round(16 * window.baseFontScale)', 'font.pixelSize: Math.round(18 * window.baseFontScale)', "signature panel headings and signature font", 2),
            ('font.pixelSize: Math.round(13 * window.baseFontScale)', 'font.pixelSize: Math.round(14 * window.baseFontScale)', "signature occurrence and row label fonts", 3),
        ],
    )
    # Matching chart panel. Its list remains scrollable but no longer forces
    # a large empty panel when there are no matches to show.
    block = update_region(
        block,
        '                Rectangle {\n                    Layout.fillWidth: true\n                    Layout.minimumWidth: 0\n                    Layout.preferredHeight: 430',
        '\n            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: window.line }',
        [
            ('Layout.preferredHeight: 430', 'Layout.preferredHeight: 320', "matching panel height"),
            ('font.pixelSize: Math.round(17 * window.baseFontScale)', 'font.pixelSize: Math.round(18 * window.baseFontScale)', "selected pattern title font"),
            ('font.pixelSize: Math.round(14 * window.baseFontScale)', 'font.pixelSize: Math.round(15 * window.baseFontScale)', "matching chart title font"),
            ('font.pixelSize: Math.round(13 * window.baseFontScale)', 'font.pixelSize: Math.round(14 * window.baseFontScale)', "pattern summaries and matching heading fonts", 3),
            ('Layout.minimumHeight: 250', 'Layout.minimumHeight: 110', "matching list minimum height"),
            ('font.pixelSize: Math.round(12 * window.baseFontScale)', 'font.pixelSize: Math.round(14 * window.baseFontScale)', "matching chart course and no-match fonts", 2),
            ('font.pixelSize: Math.round(11 * window.baseFontScale)', 'font.pixelSize: Math.round(13 * window.baseFontScale)', "matching chart path and sample position fonts", 2),
        ],
    )
    # Summary and footer copy were the smallest text in the screenshot.
    block = replace_once(
        block,
        '                font.pixelSize: 9\n                wrapMode: Text.WordWrap',
        '                font.pixelSize: Math.round(12 * window.baseFontScale)\n                wrapMode: Text.WordWrap',
        "density summary font",
    )
    block = update_region(
        block,
        '            RowLayout {\n                Layout.fillWidth: true\n                Text {\n                    Layout.fillWidth: true\n                    text: "Only the chosen scope is analyzed.',
        '                FlatButton { text: "DONE";',
        [
            ('font.pixelSize: Math.round(11 * window.baseFontScale)', 'font.pixelSize: Math.round(13 * window.baseFontScale)', "footer note font"),
        ],
    )
    block = block.replace(START, START + "\n        " + REVISION, 1)
    updated = source[:start_at] + block + source[end_at:]
    return updated, True
def patch_test(source: str) -> tuple[str, bool]:
    old_width = 'self.assertIn("width: Math.min(1240, window.width - 96)", self.qml)'
    new_width = 'self.assertIn("width: Math.min(1200, window.width - 80)", self.qml)'
    old_height = 'self.assertIn("height: Math.min(900, window.height - 48)", self.qml)'
    new_height = 'self.assertIn("height: Math.min(820, window.height - 96)", self.qml)'
    updated = source
    for old, new in ((old_width, new_width), (old_height, new_height)):
        old_count = updated.count(old)
        new_count = updated.count(new)
        if old_count == 1 and new_count == 0:
            updated = updated.replace(old, new, 1)
        elif old_count == 0 and new_count == 1:
            continue
        else:
            raise PatchError("Could not safely update the existing Pattern Finder layout contract expectations.")
    method_name = "test_pattern_finder_reserves_title_bar_and_uses_compact_panels"
    if method_name not in updated:
        anchor = "    def test_pattern_finder_disables_horizontal_scrolling(self):"
        if updated.count(anchor) != 1:
            raise PatchError("Could not find the layout test insertion point.")
        method = '''    def test_pattern_finder_reserves_title_bar_and_uses_compact_panels(self):
        self.assertIn("anchors.topMargin: 44", self.qml)
        self.assertIn("Layout.preferredHeight: 145", self.qml)
        self.assertIn("Layout.preferredHeight: 320", self.qml)
        self.assertIn("font.pixelSize: Math.round(18 * window.baseFontScale)", self.qml)
'''
        updated = updated.replace(anchor, method + anchor, 1)
    old_sizes = 'for size in ("14", "13", "12", "11"):'
    new_sizes = 'for size in ("18", "14", "13", "12"):'
    if old_sizes in updated:
        updated = updated.replace(old_sizes, new_sizes, 1)
    elif new_sizes not in updated:
        raise PatchError("Could not update the readable-typography test expectations.")
    return updated, updated != source
def patch_scope_test(source: str) -> tuple[str, bool]:
    expected = [
        ("self.assertIn('width: Math.min(1240, window.width - 96)', self.qml)",
         "self.assertIn('width: Math.min(1200, window.width - 80)', self.qml)"),
        ("self.assertIn('height: Math.min(900, window.height - 48)', self.qml)",
         "self.assertIn('height: Math.min(820, window.height - 96)', self.qml)"),
    ]
    updated = source
    for old, new in expected:
        if old in updated and new not in updated:
            updated = updated.replace(old, new, 1)
        elif old not in updated and new in updated:
            continue
        else:
            raise PatchError("Could not safely update the Pattern Finder scope UI contract.")
    return updated, updated != source


def main() -> int:
    if not QML.is_file():
        print("ERROR: Extract this ZIP directly into the TJAPlaylister project root.")
        return 1
    if not TEST.is_file() or not SCOPE_TEST.is_file():
        print("ERROR: A Pattern Finder UI layout contract test was not found.")
        return 1
    try:
        qml_source = QML.read_text(encoding="utf-8")
        test_source = TEST.read_text(encoding="utf-8")
        scope_test_source = SCOPE_TEST.read_text(encoding="utf-8")
        qml_updated, qml_changed = patch_qml(qml_source)
        test_updated, test_changed = patch_test(test_source)
        scope_test_updated, scope_test_changed = patch_scope_test(scope_test_source)
        if qml_changed:
            write_atomic(QML, qml_updated)
        if test_changed:
            write_atomic(TEST, test_updated)
        if scope_test_changed:
            write_atomic(SCOPE_TEST, scope_test_updated)
    except (OSError, UnicodeError, PatchError) as exc:
        print(f"ERROR: {exc}")
        return 1
    print("Pattern Finder UI Fix 2 applied.")
    print("- Reserved space below the title bar so the first controls are no longer clipped.")
    print("- Reduced dialog dimensions and oversized empty panels.")
    print("- Increased Pattern Finder typography and control heights.")
    print("- Preserved scan scopes, search, match selection, playlist actions, and analysis behavior.")
    print("- Added/updated UI layout regression checks.")
    print("No Python analysis or playlist logic was changed.")
    print("Run the test suite, then launch the app to visually verify the popup.")
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
