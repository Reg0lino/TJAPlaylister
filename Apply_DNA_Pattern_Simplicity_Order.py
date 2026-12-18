#!/usr/bin/env python3
"""Apply the explicit simplest-first rhythm-signature ordering in DNA Explorer."""
from __future__ import annotations
import argparse
import shutil
from datetime import datetime
from pathlib import Path

OLD = '''        function visiblePatterns() {
            const all = indexData.patterns || []
            const query = patternSearchField.text.trim().toUpperCase()
            const rows = all.filter(function(item) {
                const kindMatches = kindIndex === 2 || (kindIndex === 0 ? item.kind === "Triples" : item.kind === "Quads")
                const textMatches = !query || String(item.signature || "").toUpperCase().indexOf(query) >= 0
                return kindMatches && textMatches
            })
            if (patternSortIndex === 1)
                rows.sort(function(a, b) { return compareMetric(a, b, "average_complexity", true) || Number(b.count || 0) - Number(a.count || 0) })
            else if (patternSortIndex === 2)
                rows.sort(function(a, b) { return compareMetric(a, b, "average_complexity", false) || Number(b.count || 0) - Number(a.count || 0) })
            else if (patternSortIndex === 3)
                rows.sort(function(a, b) { return compareMetric(a, b, "average_don_ratio", true) || Number(b.count || 0) - Number(a.count || 0) })
            else if (patternSortIndex === 4)
                rows.sort(function(a, b) { return compareMetric(a, b, "average_don_ratio", false) || Number(b.count || 0) - Number(a.count || 0) })
            return rows
        }
'''
NEW = '''        function patternSimplicityRank(item) {
            // Strip visual separators; rhythm signatures normalize big/small notes to D/K.
            const signature = String(item && item.signature || "").toUpperCase().replace(/[^DK]/g, "")
            if (signature === "DDD" || signature === "KKK") return 0
            if (signature === "DDDD" || signature === "KKKK") return 1
            if (signature === "DDKK" || signature === "KKDD") return 2
            if (signature === "DDK" || signature === "KKD") return 3
            return 4
        }

        function visiblePatterns() {
            const all = indexData.patterns || []
            const query = patternSearchField.text.trim().toUpperCase()
            const rows = all.filter(function(item) {
                const kindMatches = kindIndex === 2 || (kindIndex === 0 ? item.kind === "Triples" : item.kind === "Quads")
                const textMatches = !query || String(item.signature || "").toUpperCase().indexOf(query) >= 0
                return kindMatches && textMatches
            })
            if (patternSortIndex === 1) {
                rows.sort(function(a, b) {
                    return patternSimplicityRank(a) - patternSimplicityRank(b)
                        || Number(b.count || 0) - Number(a.count || 0)
                        || String(a.signature || "").localeCompare(String(b.signature || ""))
                })
            } else if (patternSortIndex === 2) {
                rows.sort(function(a, b) {
                    return patternSimplicityRank(b) - patternSimplicityRank(a)
                        || Number(b.count || 0) - Number(a.count || 0)
                        || String(a.signature || "").localeCompare(String(b.signature || ""))
                })
            } else if (patternSortIndex === 3)
                rows.sort(function(a, b) { return compareMetric(a, b, "average_don_ratio", true) || Number(b.count || 0) - Number(a.count || 0) })
            else if (patternSortIndex === 4)
                rows.sort(function(a, b) { return compareMetric(a, b, "average_don_ratio", false) || Number(b.count || 0) - Number(a.count || 0) })
            return rows
        }
'''
OLD_TOOLTIP = 'ToolTip.text: "Complexity sorting uses the TJA course level; charts without a level sort last."'
NEW_TOOLTIP = 'ToolTip.text: "Complexity sorts by rhythm shape: DDD/KKK, DDDD/KKKK, DDKK/KKDD, DDK/KKD, then all other signatures. Reverse to see the most complex tier first."'
TEST_NEEDLE = '    def test_density_calibration_and_progress_are_visible(self):\n'
TEST_INSERT = '''    def test_pattern_complexity_sort_uses_explicit_simplest_first_tiers(self):
        self.assertIn("function patternSimplicityRank(item)", self.qml)
        for signature in (
            'signature === "DDD" || signature === "KKK"',
            'signature === "DDDD" || signature === "KKKK"',
            'signature === "DDKK" || signature === "KKDD"',
            'signature === "DDK" || signature === "KKD"',
        ):
            self.assertIn(signature, self.qml)
        self.assertIn("patternSimplicityRank(a) - patternSimplicityRank(b)", self.qml)
        self.assertIn("patternSimplicityRank(b) - patternSimplicityRank(a)", self.qml)

'''

def apply(root: Path) -> None:
    qml_path = root / "qml" / "PatternFinderWindow.qml"
    test_path = root / "tests" / "test_tja_playlister_pattern_finder_ui_contract.py"
    if not qml_path.is_file() or not test_path.is_file():
        raise SystemExit("Expected QML and UI contract test files were not found.")
    qml = qml_path.read_text(encoding="utf-8")
    tests = test_path.read_text(encoding="utf-8")
    if "function patternSimplicityRank(item)" in qml:
        qml_new = qml
    elif OLD in qml:
        qml_new = qml.replace(OLD, NEW, 1)
    else:
        raise SystemExit("Could not find the expected visiblePatterns() implementation; no files changed.")
    if NEW_TOOLTIP in qml_new:
        pass
    elif OLD_TOOLTIP in qml_new:
        qml_new = qml_new.replace(OLD_TOOLTIP, NEW_TOOLTIP, 1)
    elif "ToolTip.text: \"Complexity sorts by rhythm shape:" not in qml_new:
        raise SystemExit("Could not find the expected complexity tooltip; no files changed.")
    if TEST_INSERT.strip() in tests:
        tests_new = tests
    elif TEST_NEEDLE in tests:
        tests_new = tests.replace(TEST_NEEDLE, TEST_INSERT + TEST_NEEDLE, 1)
    else:
        raise SystemExit("Could not find the UI test insertion point; no files changed.")
    if qml_new == qml and tests_new == tests:
        print("Pattern simplicity ordering already applied; no changes needed.")
        return
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = root / ".patch_backups" / f"DNA_Pattern_Simplicity_Order_{stamp}"
    backup.mkdir(parents=True, exist_ok=True)
    shutil.copy2(qml_path, backup / qml_path.name)
    shutil.copy2(test_path, backup / test_path.name)
    qml_path.write_text(qml_new, encoding="utf-8", newline="\n")
    test_path.write_text(tests_new, encoding="utf-8", newline="\n")
    print("Applied explicit DNA pattern simplicity ordering.")
    print(f"Backups: {backup}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", default=".")
    args = parser.parse_args()
    apply(Path(args.project_root).resolve())
