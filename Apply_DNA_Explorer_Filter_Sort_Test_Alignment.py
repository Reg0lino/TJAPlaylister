#!/usr/bin/env python3
"""Align two regression-test expectations with DNA Explorer sorting/filtering.

No application code or analysis data is changed. Creates backups for the two
updated test files. Safe to run repeatedly.
"""
from __future__ import annotations

import argparse
import ast
import shutil
import sys
from datetime import datetime
from pathlib import Path

PATCH_NAME = "DNA_Explorer_Filter_Sort_Test_Alignment"


def update_once(source: str, old: str, new: str, label: str) -> tuple[str, bool]:
    count = source.count(old)
    if count == 0:
        if new in source:
            return source, False
        raise RuntimeError(f"Could not find the expected assertion for {label}.")
    if count != 1:
        raise RuntimeError(f"Expected one assertion for {label}; found {count}.")
    return source.replace(old, new, 1), True


def backup_and_write(root: Path, relative: str, original: str, updated: str, backup_root: Path) -> bool:
    if original == updated:
        return False
    target = root / relative
    backup = backup_root / relative
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target, backup)
    target.write_text(updated, encoding="utf-8", newline="\n")
    return True


def apply(root: Path) -> None:
    ui_relative = "tests/test_tja_playlister_pattern_finder_ui_contract.py"
    tag_relative = "tests/test_tja_playlister_tag_finder.py"
    qml_relative = "qml/PatternFinderWindow.qml"
    index_relative = "tja_playlister_pattern_finder.py"

    for relative in (ui_relative, tag_relative, qml_relative, index_relative):
        if not (root / relative).is_file():
            raise RuntimeError(f"Required project file is missing: {relative}")

    qml = (root / qml_relative).read_text(encoding="utf-8")
    index_source = (root / index_relative).read_text(encoding="utf-8")
    if "function visibleMatches()" not in qml or "model: patternFinderDialog.visibleMatches()" not in qml:
        raise RuntimeError("DNA Explorer does not contain the expected filtered result ListView model.")
    if "INDEX_SCHEMA_VERSION = 3" not in index_source:
        raise RuntimeError("Expected pattern-index schema version 3 was not found; refusing to rewrite tests.")

    ui_path = root / ui_relative
    tag_path = root / tag_relative
    ui_original = ui_path.read_text(encoding="utf-8")
    tag_original = tag_path.read_text(encoding="utf-8")

    ui_updated, ui_changed = update_once(
        ui_original,
        'self.assertIn("model: patternFinderDialog.selectedPattern() ? patternFinderDialog.selectedPattern().charts : []", self.qml)',
        'self.assertIn("model: patternFinderDialog.visibleMatches()", self.qml)\n        self.assertIn("function visibleMatches()", self.qml)',
        "virtualized filtered-result ListView model",
    )
    tag_updated, tag_changed = update_once(
        tag_original,
        'self.assertEqual(index["schema_version"], 2)',
        'self.assertEqual(index["schema_version"], 3)',
        "pattern-index schema version",
    )

    # Parse all modified Python sources before any write.
    ast.parse(ui_updated, filename=str(ui_path))
    ast.parse(tag_updated, filename=str(tag_path))

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_root = root / ".patch_backups" / PATCH_NAME / stamp
    changed_files: list[str] = []
    if backup_and_write(root, ui_relative, ui_original, ui_updated, backup_root):
        changed_files.append(ui_relative)
    if backup_and_write(root, tag_relative, tag_original, tag_updated, backup_root):
        changed_files.append(tag_relative)

    # Post-write syntax guard.
    ast.parse(ui_path.read_text(encoding="utf-8"), filename=str(ui_path))
    ast.parse(tag_path.read_text(encoding="utf-8"), filename=str(tag_path))

    print("DNA Explorer Filter/Sort Test Alignment applied.")
    print(f"  Filtered virtualized-list contract: {'updated' if ui_changed else 'already aligned'}")
    print(f"  Pattern-index schema expectation: {'updated to 3' if tag_changed else 'already aligned'}")
    if changed_files:
        print("  Changed files: " + ", ".join(changed_files))
        print(f"  Backups: {backup_root}")
    else:
        print("  No file changes were necessary.")
    print("Application code, analyzer cache, and TJA files were not modified.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.project_root.expanduser().resolve()
    try:
        apply(root)
    except (OSError, RuntimeError, SyntaxError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
