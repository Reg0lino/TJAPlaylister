#!/usr/bin/env python3
"""Wire DNA Explorer result buttons to the existing Chart DNA profile action.

This is intentionally a QML-only patch. The current bridge has both
analyzeChartPath() and analyzePatternChart(); they serve different paths and
must not be treated as duplicate methods.
"""
from __future__ import annotations

import argparse
import ast
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

PATCH_NAME = "DNA Explorer Profile Action Fix"
OLD_CALL = "backend.analyzeChartPath(modelData.source_path)"
NEW_CALL = "backend.analyzePatternChart(modelData.source_path)"


def fail(message: str) -> None:
    raise RuntimeError(message)


def validate_app(source: str) -> None:
    """Validate the existing bridge contract without modifying Python code."""
    try:
        ast.parse(source, filename="tja_playlister_app.py")
    except SyntaxError as exc:
        fail(f"tja_playlister_app.py has a syntax error; no files were changed: {exc}")

    required_methods = (
        r"(?m)^    def analyzePatternChart\(self, source_path: str\)",
        r"(?m)^    def _start_chart_analysis_paths\(self, paths: list\[str\]\)",
    )
    for pattern in required_methods:
        if not re.search(pattern, source):
            fail(f"The existing Python bridge is missing required DNA Profile method: {pattern}")


def patch_qml(source: str) -> tuple[str, int]:
    required = (
        "property int kindIndex: 2",
        'model: ["TRIPLES", "QUADS", "ALL"]',
        'text: "DNA"',
    )
    for marker in required:
        if marker not in source:
            fail(f"PatternFinderWindow.qml is missing expected DNA Explorer UI marker: {marker}")

    old_count = source.count(OLD_CALL)
    new_count = source.count(NEW_CALL)
    if old_count:
        source = source.replace(OLD_CALL, NEW_CALL)
    elif not new_count:
        fail("Could not find the DNA result action call to update or verify.")

    if NEW_CALL not in source:
        fail("DNA Explorer result buttons are not wired to analyzePatternChart().")
    return source, old_count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project-root",
        default=".",
        help="TJAPlaylister project directory (default: current directory).",
    )
    args = parser.parse_args()

    root = Path(args.project_root).expanduser().resolve()
    app_path = root / "tja_playlister_app.py"
    qml_path = root / "qml" / "PatternFinderWindow.qml"
    if not app_path.is_file() or not qml_path.is_file():
        print(f"ERROR: {root} does not look like a TJAPlaylister project root. No files were changed.", file=sys.stderr)
        return 2

    app_source = app_path.read_text(encoding="utf-8")
    qml_source = qml_path.read_text(encoding="utf-8")

    # Confirm that this QML-only patch targets a valid bridge implementation.
    validate_app(app_source)
    qml_new, replaced = patch_qml(qml_source)

    if qml_new == qml_source:
        print(f"{PATCH_NAME}: already applied; no files changed.")
        print("  Python bridge: verified (left unchanged)")
        print("  DNA Explorer filter default: ALL")
        print("  Result DNA action: analyzePatternChart")
        return 0

    backup_dir = (
        root
        / ".patch_backups"
        / "DNA_Explorer_Profile_Action"
        / datetime.now().strftime("%Y%m%d_%H%M%S")
    )
    backup_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(qml_path, backup_dir / qml_path.name)
    qml_path.write_text(qml_new, encoding="utf-8")

    # Verify the exact post-write content. Roll back on an unexpected mismatch.
    written = qml_path.read_text(encoding="utf-8")
    if OLD_CALL in written or NEW_CALL not in written:
        shutil.copy2(backup_dir / qml_path.name, qml_path)
        fail("Post-write QML verification failed; the original file was restored.")

    print(f"{PATCH_NAME} applied.")
    print(f"  Updated Explorer DNA action call(s): {replaced}")
    print("  Python bridge: verified (left unchanged)")
    print("  ALL filter default: verified")
    print(f"  Backup: {backup_dir / qml_path.name}")
    print("Run: .\\.venv\\Scripts\\python.exe .\\Run_TJAPlaylister_Tests.py")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        print("No files were changed.", file=sys.stderr)
        raise SystemExit(2)
