#!/usr/bin/env python3
"""Update the legacy Pattern Finder UI contract for Sprint 7's wrapped scan action."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEST = ROOT / "tests" / "test_tja_playlister_pattern_finder_ui_contract.py"
OLD = '        self.assertIn("onClicked: bridge.runPatternFinder(patternFinderDialog.scopeCode())", self.qml)\n'
NEW = '        self.assertIn("bridge.runPatternFinder(patternFinderDialog.scopeCode())", self.qml)\n'


def main() -> int:
    if not TEST.is_file():
        print(f"ERROR: Could not find {TEST.relative_to(ROOT)}.")
        return 1

    source = TEST.read_text(encoding="utf-8")
    if NEW in source:
        print("Sprint 7 Fix 1 is already applied; no changes made.")
        return 0

    count = source.count(OLD)
    if count != 1:
        print(f"ERROR: Expected exactly one outdated assertion, found {count}.")
        print("No changes made; the test file may differ from the expected Sprint 6 version.")
        return 1

    updated = source.replace(OLD, NEW, 1)
    try:
        compile(updated, str(TEST), "exec")
    except SyntaxError as exc:
        print(f"ERROR: Proposed test edit does not compile: {exc}")
        return 1

    temp = TEST.with_suffix(TEST.suffix + ".tmp")
    try:
        temp.write_text(updated, encoding="utf-8", newline="")
        os.replace(temp, TEST)
    finally:
        if temp.exists():
            temp.unlink()

    print("Updated the legacy Pattern Finder header contract assertion.")
    print("It now checks for the runPatternFinder call regardless of the surrounding QML handler block.")
    print("Sprint 7's separate UI contract still verifies that stale selections are cleared before a scan.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
