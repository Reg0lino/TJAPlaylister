#!/usr/bin/env python3
"""Align DNA Explorer's Profile action with the current Chart DNA bridge contract."""
from __future__ import annotations

import argparse
import ast
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

PATCH_NAME = "DNA Explorer Profile Contract Fix"
PROGRESS_MARKER = (
    "    @Slot(int, int, str)\n"
    "    def _on_chart_analysis_progress(self, current: int, total: int, source_path: str) -> None:\n"
)

PATH_ACTION_METHOD = '''    @Slot(str)
    def analyzePatternChart(self, source_path: str):  # noqa: N802 - QML API
        """Open the DNA Profile for a relative chart path returned by DNA Explorer."""
        try:
            root = self._songs_root.resolve(strict=True)
            chart = (root / Path(str(source_path or ""))).resolve(strict=True)
            chart.relative_to(root)
        except (OSError, RuntimeError, ValueError):
            self._warn("CHART FILE NOT FOUND", "This DNA Explorer result no longer points to a chart inside the configured Songs folder.")
            return
        if not chart.is_file() or chart.suffix.casefold() != ".tja":
            self._warn("CHART FILE NOT FOUND", "This DNA Explorer result no longer points to an available TJA file.")
            return
        self._start_chart_analysis_paths([str(chart)])

'''

START_PATHS_HELPER = '''    def _start_chart_analysis_paths(self, paths: list[str]) -> None:
        """Run read-only DNA analysis for already-resolved physical TJA paths."""
        if self._chart_analysis_busy:
            self._set_status("A CHART DNA analysis is already running.")
            return
        normalized: list[str] = []
        seen: set[str] = set()
        for raw_path in paths:
            path = Path(str(raw_path or "")).expanduser()
            try:
                path = path.resolve(strict=True)
            except (OSError, RuntimeError):
                continue
            if not path.is_file() or path.suffix.casefold() != ".tja":
                continue
            key = os.path.normcase(os.path.abspath(str(path))).casefold()
            if key not in seen:
                seen.add(key)
                normalized.append(str(path))
        if not normalized:
            self._warn("TJA FILE NOT FOUND", "No available physical TJA chart was found for DNA analysis.")
            return

        self._chart_analysis_busy = True
        self._chart_analysis_json = "[]"
        self._chart_analysis_error = ""
        self._chart_analysis_progress = 0
        self._chart_analysis_progress_total = len(normalized)
        self._chart_analysis_status = "Preparing chart analysis…"
        self.chartAnalysisChanged.emit()
        self.chartAnalysisRequested.emit()

        thread = QThread(self)
        worker = ChartAnalysisWorker(
            normalized,
            self._songs_root,
            Path(__file__).resolve().parent / "tja_analysis",
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_chart_analysis_progress)
        worker.finished.connect(self._on_chart_analysis_finished)
        worker.failed.connect(self._on_chart_analysis_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_chart_analysis_thread_finished)
        self._chart_analysis_thread = thread
        self._chart_analysis_worker = worker
        thread.start()

'''


def fail(message: str) -> None:
    raise RuntimeError(message)


def repair_duplicate_slot_pairs(source: str) -> tuple[str, list[str]]:
    """Remove only immediately repeated, byte-identical @Slot/def header pairs."""
    lines = source.splitlines(keepends=True)
    out: list[str] = []
    repaired: list[str] = []
    i = 0
    while i < len(lines):
        if i + 3 < len(lines):
            decorator, definition, decorator2, definition2 = lines[i:i + 4]
            indent = decorator[:len(decorator) - len(decorator.lstrip())]
            if (
                indent == "    "
                and decorator.lstrip().startswith("@Slot(")
                and definition.startswith(indent + "def ")
                and decorator == decorator2
                and definition == definition2
            ):
                match = re.match(r"\s*def\s+([A-Za-z_]\w*)\s*\(", definition)
                repaired.append(match.group(1) if match else "<unknown>")
                out.extend((decorator, definition))
                i += 4
                continue
        out.append(lines[i])
        i += 1
    return "".join(out), repaired


def replace_bridge_method(source: str) -> str:
    """Replace the earlier analyzeChartPath/analyzePatternChart method with the canonical one."""
    pattern = re.compile(
        r"(?m)^    @Slot\(str\)\n"
        r"    def (?:analyzeChartPath|analyzePatternChart)\([^\n]*\n"
    )
    matches = list(pattern.finditer(source))
    if len(matches) > 1:
        fail("Found multiple DNA Explorer path-analysis methods; refusing an ambiguous edit.")
    if matches:
        start = matches[0].start()
        body_start = matches[0].end()
        following = re.search(r"(?m)^    (?:@Slot|def )", source[body_start:])
        if not following:
            fail("Could not find the next bridge method after the DNA Explorer path action.")
        end = body_start + following.start()
        return source[:start] + PATH_ACTION_METHOD + source[end:]

    if source.count(PROGRESS_MARKER) != 1:
        fail("Could not find one chart-analysis progress handler to anchor the DNA Explorer path action.")
    return source.replace(PROGRESS_MARKER, PATH_ACTION_METHOD + PROGRESS_MARKER, 1)


def patch_app(source: str) -> tuple[str, list[str], bool]:
    source, repaired = repair_duplicate_slot_pairs(source)
    source = replace_bridge_method(source)
    helper_added = False
    if not re.search(r"(?m)^    def _start_chart_analysis_paths\(", source):
        if source.count(PROGRESS_MARKER) != 1:
            fail("Could not find one chart-analysis progress handler to add the shared path worker.")
        source = source.replace(PROGRESS_MARKER, START_PATHS_HELPER + PROGRESS_MARKER, 1)
        helper_added = True

    try:
        ast.parse(source, filename="tja_playlister_app.py")
    except SyntaxError as exc:
        fail(f"tja_playlister_app.py is still syntactically invalid after this focused repair: {exc}")

    required = (
        "def analyzePatternChart(self, source_path: str)",
        "def _start_chart_analysis_paths(self, paths: list[str])",
        "self._start_chart_analysis_paths([str(chart)])",
    )
    for marker in required:
        if marker not in source:
            fail(f"Python bridge is missing required DNA Explorer contract marker: {marker}")
    return source, repaired, helper_added


def patch_explorer(source: str) -> tuple[str, bool]:
    old_call = "backend.analyzeChartPath(modelData.source_path)"
    new_call = "backend.analyzePatternChart(modelData.source_path)"
    changed = old_call in source
    source = source.replace(old_call, new_call)
    if new_call not in source:
        fail("PatternFinderWindow.qml has no DNA result action wired to analyzePatternChart(modelData.source_path).")
    return source, changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", default=".", help="TJAPlaylister project directory (default: current directory).")
    args = parser.parse_args()
    root = Path(args.project_root).expanduser().resolve()
    app_path = root / "tja_playlister_app.py"
    explorer_path = root / "qml" / "PatternFinderWindow.qml"
    if not app_path.is_file() or not explorer_path.is_file():
        print(f"ERROR: {root} does not look like a TJAPlaylister project root. No files were changed.", file=sys.stderr)
        return 2

    originals = {
        app_path: app_path.read_text(encoding="utf-8"),
        explorer_path: explorer_path.read_text(encoding="utf-8"),
    }
    app_new, repaired, helper_added = patch_app(originals[app_path])
    explorer_new, qml_changed = patch_explorer(originals[explorer_path])
    updates = {app_path: app_new, explorer_path: explorer_new}
    changed = {path: content for path, content in updates.items() if originals[path] != content}
    if not changed:
        print(f"{PATCH_NAME}: already applied; no changes needed.")
        return 0

    backup_dir = root / ".patch_backups" / "DNA_Explorer_Profile_Contract" / datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir.mkdir(parents=True, exist_ok=True)
    for path in changed:
        shutil.copy2(path, backup_dir / path.name)

    for path, content in changed.items():
        path.write_text(content, encoding="utf-8")

    try:
        ast.parse(app_path.read_text(encoding="utf-8"), filename=str(app_path))
    except SyntaxError as exc:
        print(f"ERROR: Final syntax check failed: {exc}", file=sys.stderr)
        print(f"Backups: {backup_dir}", file=sys.stderr)
        return 1

    print(f"{PATCH_NAME} applied.")
    print("  Canonical bridge method: analyzePatternChart")
    print(f"  Added shared path worker helper: {'yes' if helper_added else 'already present'}")
    print(f"  Updated Explorer result action: {'yes' if qml_changed else 'already correct'}")
    print("  Repaired duplicate method headers: " + (", ".join(repaired) if repaired else "none"))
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
