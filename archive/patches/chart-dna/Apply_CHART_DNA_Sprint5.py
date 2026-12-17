#!/usr/bin/env python3
"""Install CHART DNA Sprint 5: whole-library analysis and Pattern Finder."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path


class PatchError(RuntimeError):
    pass


WORKER_BLOCK = '''\n\nclass PatternFinderWorker(QObject):
    finished = Signal(dict)
    failed = Signal(str)
    progress = Signal(int, int, str)

    def __init__(self, paths: list[str], songs_root: Path, analysis_dir: Path):
        super().__init__()
        self.paths = list(paths)
        self.songs_root = Path(songs_root)
        self.analysis_dir = Path(analysis_dir)

    @Slot()
    def run(self):
        try:
            result = analyze_library_patterns(
                self.paths,
                self.songs_root,
                self.analysis_dir,
                iter_analyzed_chart_paths,
                progress_callback=self.progress.emit,
            )
            self.finished.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))
'''

BRIDGE_PROPERTIES = '''    @Property(bool, notify=patternFinderChanged)
    def patternFinderBusy(self) -> bool:  # noqa: N802 - QML API
        return self._pattern_finder_busy

    @Property(str, notify=patternFinderChanged)
    def patternFinderJson(self) -> str:  # noqa: N802 - QML API
        return self._pattern_finder_json

    @Property(str, notify=patternFinderChanged)
    def patternFinderStatus(self) -> str:  # noqa: N802 - QML API
        return self._pattern_finder_status

    @Property(str, notify=patternFinderChanged)
    def patternFinderError(self) -> str:  # noqa: N802 - QML API
        return self._pattern_finder_error

    @Property(int, notify=patternFinderChanged)
    def patternFinderProgress(self) -> int:  # noqa: N802 - QML API
        return self._pattern_finder_progress

    @Property(int, notify=patternFinderChanged)
    def patternFinderProgressTotal(self) -> int:  # noqa: N802 - QML API
        return self._pattern_finder_progress_total


'''

BRIDGE_METHODS = '''    @Slot()
    def analyzeEntireLibrary(self):  # noqa: N802 - QML API
        if self._pattern_finder_busy or self._chart_analysis_busy:
            self._set_status("A CHART DNA analysis is already running.")
            return
        if self._busy:
            self._set_status("Wait for the Songs catalog scan to finish before analyzing the library.")
            return
        if not self._songs_root.is_dir():
            self._warn("SONGS FOLDER NOT FOUND", f"The configured Songs folder does not exist: {self._songs_root}")
            return

        paths: list[str] = []
        seen: set[str] = set()
        for row in self._catalog_rows:
            raw_paths = row.get("paths") or [row.get("path")]
            for raw_path in raw_paths:
                if not raw_path:
                    continue
                candidate = Path(str(raw_path)).expanduser()
                if candidate.suffix.casefold() != ".tja":
                    continue
                key = os.path.normcase(os.path.abspath(str(candidate))).casefold()
                if key not in seen:
                    seen.add(key)
                    paths.append(str(candidate))
        paths.sort(key=str.casefold)
        if not paths:
            self._warn("NO TJA CHARTS FOUND", "Refresh the Songs catalog and confirm that the configured folder contains .tja files.")
            return

        self._pattern_finder_busy = True
        self._pattern_finder_json = "{}"
        self._pattern_finder_error = ""
        self._pattern_finder_progress = 0
        self._pattern_finder_progress_total = len(paths)
        self._pattern_finder_status = f"Preparing whole-library analysis for {len(paths):,} physical TJA files…"
        self.patternFinderChanged.emit()

        thread = QThread(self)
        worker = PatternFinderWorker(
            paths,
            self._songs_root,
            Path(__file__).resolve().parent / "tja_analysis",
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_pattern_finder_progress)
        worker.finished.connect(self._on_pattern_finder_finished)
        worker.failed.connect(self._on_pattern_finder_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_pattern_finder_thread_finished)
        self._pattern_finder_thread = thread
        self._pattern_finder_worker = worker
        thread.start()

    @Slot(int, int, str)
    def _on_pattern_finder_progress(self, current: int, total: int, source_path: str) -> None:
        self._pattern_finder_progress = int(current)
        self._pattern_finder_progress_total = int(total)
        self._pattern_finder_status = f"Analyzing library {current:,} of {total:,}: {Path(source_path).name}"
        self.patternFinderChanged.emit()

    @Slot(dict)
    def _on_pattern_finder_finished(self, result: dict) -> None:
        self._pattern_finder_json = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        self._pattern_finder_busy = False
        summary = result.get("summary") or {}
        analyzed = int(summary.get("analyzed_files") or 0)
        errors = int(summary.get("error_files") or 0)
        calibration = result.get("density_calibration") or {}
        density_status = (
            f"Density bands calibrated at {calibration.get('low_upper_nps'):.2f} / {calibration.get('medium_upper_nps'):.2f} NPS."
            if calibration.get("enabled") else "Density bands not activated: " + str(calibration.get("reason") or "insufficient samples.")
        )
        self._pattern_finder_status = (
            f"{analyzed:,} physical chart(s) indexed; {summary.get('pattern_count', 0):,} pattern signatures; "
            f"{errors:,} error(s). {density_status}"
        )
        self.patternFinderChanged.emit()
        self._set_status("Whole-library CHART DNA analysis ready." if not errors else "Whole-library CHART DNA analysis completed with file errors.")

    @Slot(str)
    def _on_pattern_finder_failed(self, message: str) -> None:
        self._pattern_finder_error = str(message)
        self._pattern_finder_busy = False
        self._pattern_finder_status = "Whole-library analysis failed."
        self.patternFinderChanged.emit()
        self._set_status("Pattern Finder analysis failed.")

    @Slot()
    def _on_pattern_finder_thread_finished(self) -> None:
        self._pattern_finder_worker = None
        self._pattern_finder_thread = None

    @Slot(str)
    def openPatternChartFolder(self, source_path: str):  # noqa: N802 - QML API
        """Open the folder for a relative chart path from a Pattern Finder result."""
        try:
            root = self._songs_root.resolve(strict=True)
            chart = (root / Path(str(source_path))).resolve(strict=True)
            chart.relative_to(root)
        except (OSError, RuntimeError, ValueError):
            self._warn("CHART FOLDER NOT FOUND", "This Pattern Finder result no longer points to a chart inside the configured Songs folder.")
            return
        if not chart.is_file() or chart.suffix.casefold() != ".tja":
            self._warn("CHART FILE NOT FOUND", "This Pattern Finder result no longer points to an available TJA file.")
            return
        self._open_chart_folder(str(chart))


'''

PATTERN_FINDER_DIALOG = r'''    Dialog {
        id: patternFinderDialog
        modal: true
        title: "PATTERN FINDER · FULL LIBRARY"
        anchors.centerIn: parent
        width: Math.min(1160, window.width - 44)
        height: Math.min(830, window.height - 44)
        property var indexData: ({})
        property string selectedPatternKey: ""
        property int kindIndex: 0

        function patternKey(item) {
            return String(item.kind || "") + "|" + String(item.signature || "")
        }

        function refreshData() {
            try {
                indexData = JSON.parse(bridge.patternFinderJson || "{}")
            } catch (error) {
                indexData = ({})
            }
            const rows = visiblePatterns()
            if (!rows.some(function(item) { return patternKey(item) === selectedPatternKey }))
                selectedPatternKey = rows.length ? patternKey(rows[0]) : ""
        }

        function visiblePatterns() {
            const all = indexData.patterns || []
            const query = patternSearchField.text.trim().toUpperCase()
            return all.filter(function(item) {
                const kindMatches = kindIndex === 2 || (kindIndex === 0 ? item.kind === "Triples" : item.kind === "Quads")
                const textMatches = !query || String(item.signature || "").toUpperCase().indexOf(query) >= 0
                return kindMatches && textMatches
            })
        }

        function selectedPattern() {
            const rows = visiblePatterns()
            for (let i = 0; i < rows.length; i++) {
                if (patternKey(rows[i]) === selectedPatternKey)
                    return rows[i]
            }
            return rows.length ? rows[0] : null
        }

        background: Rectangle { color: "#050505"; border.color: window.taikoYellow; border.width: 1; radius: 0 }

        contentItem: ColumnLayout {
            anchors.fill: parent
            spacing: 9

            RowLayout {
                Layout.fillWidth: true
                Text {
                    Layout.fillWidth: true
                    text: "CROSS-CHART NOTE PATTERNS"
                    color: window.taikoYellow
                    font.pixelSize: 13
                    font.bold: true
                    font.letterSpacing: 1
                }
                FlatButton {
                    text: bridge.patternFinderBusy ? "ANALYZING…" : "ANALYZE LIBRARY"
                    accent: window.taikoYellow
                    enabled: !bridge.patternFinderBusy && !bridge.chartAnalysisBusy && !bridge.isBusy
                    ToolTip.text: "Analyze every physical TJA file in the current Songs catalog; unchanged charts reuse their cached JSON"
                    onClicked: bridge.analyzeEntireLibrary()
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 4
                color: "#202020"
                Rectangle {
                    height: parent.height
                    width: bridge.patternFinderProgressTotal > 0
                           ? parent.width * Math.min(1, bridge.patternFinderProgress / bridge.patternFinderProgressTotal) : 0
                    color: window.taikoYellow
                }
            }

            Text {
                Layout.fillWidth: true
                text: bridge.patternFinderStatus
                color: window.textSecondary
                font.pixelSize: 10
                wrapMode: Text.WordWrap
            }
            Text {
                Layout.fillWidth: true
                visible: bridge.patternFinderError.length > 0
                text: bridge.patternFinderError
                color: window.taikoRed
                font.pixelSize: 10
                wrapMode: Text.WordWrap
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                ComboBox {
                    Layout.preferredWidth: 150
                    model: ["TRIPLES", "QUADS", "ALL"]
                    currentIndex: patternFinderDialog.kindIndex
                    onActivated: function(index) {
                        patternFinderDialog.kindIndex = index
                        patternFinderDialog.selectedPatternKey = ""
                        patternFinderDialog.refreshData()
                    }
                }
                TextField {
                    id: patternSearchField
                    Layout.fillWidth: true
                    placeholderText: "Filter signatures (examples: DKD, DKKD, D-BD-K)…"
                    color: window.textMain
                    selectionColor: window.taikoRed
                    selectedTextColor: "#FFFFFF"
                    font.pixelSize: 12
                    padding: 9
                    background: Rectangle { color: "#101010"; border.color: window.line; border.width: 1 }
                    onTextChanged: {
                        const rows = patternFinderDialog.visiblePatterns()
                        if (!rows.some(function(item) { return patternFinderDialog.patternKey(item) === patternFinderDialog.selectedPatternKey }))
                            patternFinderDialog.selectedPatternKey = rows.length ? patternFinderDialog.patternKey(rows[0]) : ""
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 10

                Rectangle {
                    Layout.preferredWidth: 315
                    Layout.minimumWidth: 250
                    Layout.fillHeight: true
                    color: "#090909"
                    border.color: window.line
                    border.width: 1
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 8
                        spacing: 6
                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: "PATTERN SIGNATURES"; color: window.taikoYellow; font.bold: true; font.pixelSize: 10 }
                            Item { Layout.fillWidth: true }
                            Text { text: patternFinderDialog.visiblePatterns().length.toLocaleString(Qt.locale(), 'f', 0); color: window.muted; font.pixelSize: 9 }
                        }
                        ListView {
                            id: patternFinderList
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            spacing: 3
                            model: patternFinderDialog.visiblePatterns()
                            delegate: Rectangle {
                                width: patternFinderList.width
                                height: 48
                                color: patternFinderDialog.patternKey(modelData) === patternFinderDialog.selectedPatternKey ? "#292217" : "#141414"
                                border.color: patternFinderDialog.patternKey(modelData) === patternFinderDialog.selectedPatternKey ? window.taikoYellow : window.line
                                border.width: 1
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 9
                                    anchors.rightMargin: 8
                                    Text { text: modelData.kind === "Triples" ? "TRI" : "QUAD"; color: window.muted; font.bold: true; font.pixelSize: 9 }
                                    Text { Layout.fillWidth: true; text: modelData.signature; color: window.textMain; font.bold: true; font.pixelSize: 13 }
                                    Column {
                                        spacing: 1
                                        Text { text: "× " + Number(modelData.count || 0).toLocaleString(Qt.locale(), 'f', 0); color: window.taikoYellow; font.bold: true; font.pixelSize: 11; horizontalAlignment: Text.AlignRight }
                                        Text { text: modelData.chart_count + " charts"; color: window.muted; font.pixelSize: 9; horizontalAlignment: Text.AlignRight }
                                    }
                                }
                                TapHandler {
                                    acceptedButtons: Qt.LeftButton
                                    onTapped: patternFinderDialog.selectedPatternKey = patternFinderDialog.patternKey(modelData)
                                }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: patternFinderDialog.visiblePatterns().length === 0
                            text: bridge.patternFinderBusy ? "Building the pattern index…" : "No signatures match this filter. Run ANALYZE LIBRARY first."
                            color: window.muted
                            wrapMode: Text.WordWrap
                            font.pixelSize: 10
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    color: "#090909"
                    border.color: window.line
                    border.width: 1
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 10
                        spacing: 7
                        Text {
                            Layout.fillWidth: true
                            text: patternFinderDialog.selectedPattern()
                                  ? patternFinderDialog.selectedPattern().kind.toUpperCase() + "  ·  " + patternFinderDialog.selectedPattern().signature
                                  : "SELECT A PATTERN"
                            color: window.taikoYellow
                            font.bold: true
                            font.pixelSize: 14
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: patternFinderDialog.selectedPattern() !== null
                            text: patternFinderDialog.selectedPattern()
                                  ? Number(patternFinderDialog.selectedPattern().count || 0).toLocaleString(Qt.locale(), 'f', 0) + " total occurrences across "
                                    + patternFinderDialog.selectedPattern().chart_count + " physical chart file(s) · "
                                    + patternFinderDialog.selectedPattern().match_count + " course/path match(es)"
                                  : "The full library pattern index is created by ANALYZE LIBRARY."
                            color: window.textSecondary
                            font.pixelSize: 10
                            wrapMode: Text.WordWrap
                        }
                        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: window.line }
                        Text { text: "MATCHING CHART PATHS"; color: window.taikoYellow; font.bold: true; font.pixelSize: 10 }
                        ListView {
                            id: patternMatchesList
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            spacing: 6
                            model: patternFinderDialog.selectedPattern() ? patternFinderDialog.selectedPattern().charts : []
                            delegate: Rectangle {
                                width: patternMatchesList.width
                                height: matchColumn.implicitHeight + 16
                                        color: "#151515"
                                        border.color: window.line
                                        border.width: 1
                                        ColumnLayout {
                                            id: matchColumn
                                            anchors.fill: parent
                                            anchors.margins: 8
                                            spacing: 3
                                            RowLayout {
                                                Layout.fillWidth: true
                                                Text {
                                                    Layout.fillWidth: true
                                                    text: modelData.title + (modelData.artist ? "  ·  " + modelData.artist : "")
                                                    color: window.textBright
                                                    font.bold: true
                                                    font.pixelSize: 11
                                                    elide: Text.ElideRight
                                                }
                                                Text {
                                                    text: "× " + Number(modelData.count || 0).toLocaleString(Qt.locale(), 'f', 0)
                                                    color: window.taikoYellow
                                                    font.bold: true
                                                    font.pixelSize: 11
                                                }
                                            }
                                            Text {
                                                Layout.fillWidth: true
                                                text: String(modelData.course || "Unknown") + (modelData.level === null || modelData.level === undefined ? "" : "  LV " + modelData.level)
                                                      + "  ·  " + modelData.scope
                                                color: window.textSecondary
                                                font.pixelSize: 9
                                                wrapMode: Text.WordWrap
                                            }
                                            Text {
                                                Layout.fillWidth: true
                                                text: modelData.source_path
                                                color: window.muted
                                                font.pixelSize: 9
                                                wrapMode: Text.WrapAnywhere
                                            }
                                            RowLayout {
                                                Layout.fillWidth: true
                                                Text {
                                                    Layout.fillWidth: true
                                                    text: "SAMPLE POSITIONS  " + (modelData.sample_occurrences || []).map(function(item) {
                                                        return "M" + item.start_measure + " · S" + item.start_slot
                                                    }).join("   ")
                                                    color: window.textSecondary
                                                    font.pixelSize: 9
                                                    wrapMode: Text.WordWrap
                                                }
                                                FlatButton {
                                                    text: "OPEN FOLDER"
                                                    accent: window.blue
                                                    quiet: true
                                                    onClicked: bridge.openPatternChartFolder(modelData.source_path)
                                                }
                                            }
                                        }
                                    }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: patternFinderDialog.selectedPattern() !== null && patternFinderDialog.selectedPattern().charts.length === 0
                            text: "No chart-path matches are available for this signature."
                            color: window.muted
                            font.pixelSize: 10
                        }
                    }
                }

            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: window.line }
            Text {
                Layout.fillWidth: true
                text: {
                    const summary = patternFinderDialog.indexData.summary || ({})
                    const calibration = patternFinderDialog.indexData.density_calibration || ({})
                    const density = calibration.enabled
                        ? "DENSITY CUT-OFFS  LOW ≤ " + calibration.low_upper_nps + " NPS  ·  MEDIUM ≤ " + calibration.medium_upper_nps + " NPS  ·  HIGH ABOVE"
                        : "DENSITY BANDS INACTIVE  ·  " + (calibration.reason || "Run whole-library analysis to calibrate the installed chart collection.")
                    return summary.chart_files
                        ? Number(summary.analyzed_files || 0).toLocaleString(Qt.locale(), 'f', 0) + " / " + Number(summary.chart_files || 0).toLocaleString(Qt.locale(), 'f', 0)
                          + " physical files analyzed  ·  " + Number(summary.course_count || 0).toLocaleString(Qt.locale(), 'f', 0) + " courses  ·  " + density
                        : density
                }
                color: window.muted
                font.pixelSize: 9
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.fillWidth: true
                Text {
                    Layout.fillWidth: true
                    text: "Analysis is read-only. Every physical TJA copy remains a separate result; complete occurrence lists stay in the per-chart cache."
                    color: window.muted
                    font.pixelSize: 9
                    wrapMode: Text.WordWrap
                }
                FlatButton { text: "DONE"; accent: window.taikoYellow; onClicked: patternFinderDialog.close() }
            }
        }
        onOpened: refreshData()
    }

'''


def _replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise PatchError(f"Expected exactly one {label} marker; found {count}.")
    return text.replace(old, new, 1)


def _atomic_write(path: Path, content: str) -> None:
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n",
            prefix=f".{path.name}.", suffix=".tmp", dir=path.parent, delete=False,
        ) as stream:
            temp_path = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, path)
        temp_path = None
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def apply_patch(root: Path) -> tuple[Path, Path]:
    root = Path(root).resolve()
    app_path = root / "tja_playlister_app.py"
    qml_path = root / "qml" / "Main.qml"
    if not app_path.is_file() or not qml_path.is_file():
        raise PatchError("Could not find tja_playlister_app.py and qml/Main.qml. Extract the ZIP into the TJAPlaylister root folder.")

    app = app_path.read_text(encoding="utf-8")
    qml = qml_path.read_text(encoding="utf-8")
    if "class PatternFinderWorker(QObject):" in app or "id: patternFinderDialog" in qml or "patternFinderChanged = Signal()" in app:
        raise PatchError("CHART DNA Sprint 5 already appears to be installed; no files were changed.")

    # Prepare both edited files in memory before writing either one.
    app_new = _replace_once(
        app,
        "from tja_playlister_chart_dna import analyze_chart_paths\n",
        "from tja_playlister_chart_dna import analyze_chart_paths, iter_analyzed_chart_paths\nfrom tja_playlister_pattern_finder import analyze_library_patterns\n",
        "Pattern Finder import",
    )
    app_new = _replace_once(app_new, "\n\nclass TJAPlaylisterBridge(QObject):", WORKER_BLOCK + "\n\nclass TJAPlaylisterBridge(QObject):", "worker insertion")
    app_new = _replace_once(
        app_new,
        "    chartAnalysisRequested = Signal()\n",
        "    chartAnalysisRequested = Signal()\n    patternFinderChanged = Signal()\n",
        "bridge signal",
    )
    app_new = _replace_once(
        app_new,
        "        self._chart_analysis_progress_total = 0\n",
        "        self._chart_analysis_progress_total = 0\n"
        "        self._pattern_finder_thread: QThread | None = None\n"
        "        self._pattern_finder_worker: QObject | None = None\n"
        "        self._pattern_finder_busy = False\n"
        "        self._pattern_finder_json = \"{}\"\n"
        "        self._pattern_finder_status = \"Whole-library analysis has not been run yet.\"\n"
        "        self._pattern_finder_error = \"\"\n"
        "        self._pattern_finder_progress = 0\n"
        "        self._pattern_finder_progress_total = 0\n",
        "bridge state",
    )
    property_anchor = (
        "    @Property(int, notify=batchFilterChanged)\n"
        "    def batchMatchTotalCount(self) -> int:  # noqa: N802 - QML API\n"
    )
    app_new = _replace_once(app_new, property_anchor, BRIDGE_PROPERTIES + property_anchor, "bridge properties")
    method_anchor = "    @Slot(int)\n    def openPlaylistSongFolder(self, index: int):  # noqa: N802 - QML API\n"
    app_new = _replace_once(app_new, method_anchor, BRIDGE_METHODS + method_anchor, "bridge methods")
    refresh_anchor = "    def refreshLibrary(self):  # noqa: N802 - QML API\n        if self._busy:\n"
    app_new = _replace_once(
        app_new,
        refresh_anchor,
        "    def refreshLibrary(self):  # noqa: N802 - QML API\n"
        "        if self._pattern_finder_busy:\n"
        "            self._set_status(\"Wait for whole-library Pattern Finder analysis to finish before refreshing Songs.\")\n"
        "            return\n"
        "        if self._busy:\n",
        "refresh guard",
    )
    choose_root_anchor = "    def chooseSongsRoot(self, path: str):  # noqa: N802 - QML API\n        candidate = Path(str(path or \"\")).expanduser()\n"
    app_new = _replace_once(
        app_new,
        choose_root_anchor,
        choose_root_anchor +
        "        if self._pattern_finder_busy:\n"
        "            self._warn(\"ANALYSIS IN PROGRESS\", \"Wait for whole-library Pattern Finder analysis to finish before changing the Songs folder.\")\n"
        "            return\n",
        "Songs-root change guard",
    )
    shutdown_anchor = "            chart_thread.wait(5000)\n"
    app_new = _replace_once(
        app_new,
        shutdown_anchor,
        shutdown_anchor +
        "        pattern_thread = self._pattern_finder_thread\n"
        "        if pattern_thread is not None and pattern_thread.isRunning():\n"
        "            pattern_thread.wait()\n",
        "shutdown worker wait",
    )

    qml_new = _replace_once(
        qml,
        "\n\n    Dialog {\n        id: chartAnalysisDialog\n",
        "\n\n" + PATTERN_FINDER_DIALOG + "    Dialog {\n        id: chartAnalysisDialog\n",
        "Pattern Finder dialog insertion",
    )
    refresh_anchor = (
        "                    FlatButton {\n"
        "                        text: bridge.isBusy ? \"SCANNING…\" : \"↻ REFRESH\"\n"
        "                        enabled: !bridge.isBusy\n"
        "                        accent: window.taikoRed\n"
        "                        ToolTip.text: \"Re-scan the complete Songs tree; unchanged TJA headers use the local cache\"\n"
        "                        onClicked: bridge.refreshLibrary()\n"
        "                    }\n"
    )
    browse_anchor = (
        "                    FlatButton {\n"
        "                        text: \"BROWSE\"\n"
        "                        accent: window.blue\n"
        "                        ToolTip.text: \"Choose the YataiDON Songs root folder\"\n"
        "                        onClicked: songsFolderDialog.open()\n"
        "                    }\n"
    )
    qml_new = _replace_once(
        qml_new,
        browse_anchor,
        browse_anchor.replace("                        accent: window.blue\n", "                        accent: window.blue\n                        enabled: !bridge.patternFinderBusy\n"),
        "Browse button lock during library analysis",
    )
    refresh_locked = refresh_anchor.replace(
        "                        enabled: !bridge.isBusy\n",
        "                        enabled: !bridge.isBusy && !bridge.patternFinderBusy\n",
    )
    qml_new = _replace_once(
        qml_new,
        refresh_anchor,
        refresh_locked +
        "                    FlatButton {\n"
        "                        text: \"◎ PATTERN FINDER\"\n"
        "                        accent: window.taikoYellow\n"
        "                        enabled: !bridge.isBusy && !bridge.patternFinderBusy\n"
        "                        ToolTip.text: \"Search overlapping note patterns across the complete installed Songs library\"\n"
        "                        onClicked: { patternFinderDialog.refreshData(); patternFinderDialog.open() }\n"
        "                    }\n",
        "Pattern Finder top-bar button",
    )
    connection_anchor = "                function onChartAnalysisChanged() { chartAnalysisDialog.refreshData() }\n"
    qml_new = _replace_once(
        qml_new,
        connection_anchor,
        connection_anchor + "                function onPatternFinderChanged() { patternFinderDialog.refreshData() }\n",
        "Pattern Finder signal connection",
    )

    _atomic_write(app_path, app_new)
    _atomic_write(qml_path, qml_new)
    return app_path, qml_path


def main() -> int:
    root = Path(__file__).resolve().parent
    try:
        app_path, qml_path = apply_patch(root)
    except PatchError as exc:
        print(f"PATCH ABORTED: {exc}")
        return 2
    except Exception as exc:
        print(f"PATCH FAILED: {exc}")
        return 1
    print("CHART DNA Sprint 5 applied successfully.")
    print(f"Updated: {app_path}")
    print(f"Updated: {qml_path}")
    print("The patch is application-only; it does not modify any TJA source files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
