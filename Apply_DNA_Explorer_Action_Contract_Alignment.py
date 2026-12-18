#!/usr/bin/env python3
"""Align the DNA Explorer action and its UI contract on analyzeChartPath."""
from __future__ import annotations

import argparse
import ast
import shutil
import sys
from datetime import datetime
from pathlib import Path


QML_REL = Path("qml") / "PatternFinderWindow.qml"
TEST_REL = Path("tests") / "test_tja_playlister_pattern_finder_ui_contract.py"
APP_REL = Path("tja_playlister_app.py")
OLD_QML_CALL = "backend.analyzePatternChart(modelData.source_path)"
NEW_QML_CALL = "backend.analyzeChartPath(modelData.source_path)"
OLD_TEST_CALL = 'self.assertIn("backend.analyzePatternChart(modelData.source_path)", self.qml)'
NEW_TEST_CALL = 'self.assertIn("backend.analyzeChartPath(modelData.source_path)", self.qml)'
OLD_TEST_METHOD = 'self.assertIn("def analyzePatternChart(self, source_path: str)", self.app)'
NEW_TEST_METHOD = 'self.assertIn("def analyzeChartPath(self, source_path: str)", self.app)'


def fail(message: str) -> "NoReturn":
    raise RuntimeError(message)


def replace_exact(text: str, old: str, new: str, label: str) -> tuple[str, int]:
    count = text.count(old)
    if count > 1:
        fail(f"Found {count} occurrences of the {label}; refusing an ambiguous edit.")
    if count == 1:
        return text.replace(old, new), 1
    return text, 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.project_root.resolve()

    qml_path = root / QML_REL
    test_path = root / TEST_REL
    app_path = root / APP_REL
    for path in (qml_path, test_path, app_path):
        if not path.is_file():
            fail(f"Required project file is missing: {path}")

    qml_text = qml_path.read_text(encoding="utf-8")
    test_text = test_path.read_text(encoding="utf-8")
    app_text = app_path.read_text(encoding="utf-8")

    # The button should use the path-resolving bridge method required by the
    # newer DNA Profile contract. Accept either state left by prior patch runs.
    qml_text, qml_changes = replace_exact(
        qml_text, OLD_QML_CALL, NEW_QML_CALL, "legacy Explorer DNA action call"
    )
    if qml_text.count(NEW_QML_CALL) != 1:
        fail(
            "PatternFinderWindow.qml must contain exactly one DNA action call to "
            "backend.analyzeChartPath(modelData.source_path)."
        )

    # The older contract had the previous method name. Align its assertions
    # with the canonical path action so the two contracts no longer conflict.
    test_text, test_call_changes = replace_exact(
        test_text, OLD_TEST_CALL, NEW_TEST_CALL, "legacy UI contract assertion"
    )
    test_text, test_method_changes = replace_exact(
        test_text, OLD_TEST_METHOD, NEW_TEST_METHOD, "legacy bridge method assertion"
    )
    if NEW_TEST_CALL not in test_text or NEW_TEST_METHOD not in test_text:
        fail("The existing Pattern Finder UI contract did not contain the expected assertions.")

    # Confirm the implementation exists and remains a safe path-to-catalog
    # resolution route. This patch deliberately does not rewrite Python code.
    ast.parse(app_text, filename=str(app_path))
    required_app_fragments = (
        "def analyzeChartPath(self, source_path: str)",
        "chart.relative_to(root)",
        "self.analyzeChart(identity)",
        "def _start_chart_analysis_paths(self, paths: list[str])",
    )
    missing = [fragment for fragment in required_app_fragments if fragment not in app_text]
    if missing:
        fail("Python bridge is missing required path-analysis implementation: " + ", ".join(missing))

    if "property int kindIndex: 2" not in qml_text or 'model: ["TRIPLES", "QUADS", "ALL"]' not in qml_text:
        fail("DNA Explorer ALL filter default or TRIPLES/QUADS options are missing.")

    changed = []
    if qml_text != qml_path.read_text(encoding="utf-8"):
        changed.append((qml_path, qml_text))
    if test_text != test_path.read_text(encoding="utf-8"):
        changed.append((test_path, test_text))

    if changed:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir = root / ".patch_backups" / "DNA_Explorer_Action_Contract_Alignment" / stamp
        backup_dir.mkdir(parents=True, exist_ok=False)
        for path, content in changed:
            rel = path.relative_to(root)
            backup = backup_dir / rel
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup)
        for path, content in changed:
            path.write_text(content, encoding="utf-8", newline="\n")
        backup_display = str(backup_dir)
    else:
        backup_display = "none (already aligned)"

    # Re-read and verify the final state before reporting success.
    final_qml = qml_path.read_text(encoding="utf-8")
    final_test = test_path.read_text(encoding="utf-8")
    final_app = app_path.read_text(encoding="utf-8")
    ast.parse(final_app, filename=str(app_path))
    assert NEW_QML_CALL in final_qml and OLD_QML_CALL not in final_qml
    assert NEW_TEST_CALL in final_test and NEW_TEST_METHOD in final_test
    assert "def analyzeChartPath(self, source_path: str)" in final_app

    print("DNA Explorer Action Contract Alignment applied.")
    print(f"Explorer QML action updated: {'yes' if qml_changes else 'already aligned'}")
    print(f"Older UI contract aligned: {'yes' if (test_call_changes or test_method_changes) else 'already aligned'}")
    print("Python bridge: syntax and safe path-resolution checks passed (unchanged)")
    print("ALL filter default and TRIPLES/QUADS options: verified")
    print(f"Backups: {backup_display}")
    print("Run: .\\.venv\\Scripts\\python.exe .\\Run_TJAPlaylister_Tests.py")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}\nNo files were changed.", file=sys.stderr)
        raise SystemExit(1)
