#!/usr/bin/env python3
"""Apply the CHART DNA Sprint 3 bridge and QML integration to TJAPlaylister."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

APP_IMPORT_ANCHOR = "from tja_playlister_catalog import CatalogScanner, DEFAULT_SONGS_ROOT\n"
APP_SIGNAL_ANCHOR = "    filterControlsReset = Signal()\n"
APP_INIT_ANCHOR = (
    "        self._scan_thread: QThread | None = None\n"
    "        self._scan_worker: QObject | None = None\n"
)
APP_PROPERTY_ANCHOR = (
    "    @Property(bool, notify=filtersChanged)\n"
    "    def showSelected(self) -> bool:  # noqa: N802 - QML API\n"
    "        return self.songs_proxy.show_selected\n"
)
APP_METHOD_ANCHOR = "    @Slot(int)\n    def openPlaylistSongFolder(self, index: int):  # noqa: N802 - QML API\n"
APP_SHUTDOWN_ANCHOR = '        thread = self._scan_thread\n        if thread is not None and thread.isRunning():\n            thread.requestInterruption()\n            # The current scanner is finite and read-only; let it finish before\n            # the application destroys its QObject tree.\n            thread.wait(5000)\n'

WORKER_CLASS = '''class ChartAnalysisWorker(QObject):
    finished = Signal(list)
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
            results = analyze_chart_paths(
                self.paths,
                self.songs_root,
                self.analysis_dir,
                progress_callback=self.progress.emit,
            )
            self.finished.emit(results)
        except Exception as exc:
            self.failed.emit(str(exc))


'''

APP_PROPERTIES = '''    @Property(bool, notify=chartAnalysisChanged)
    def chartAnalysisBusy(self) -> bool:  # noqa: N802 - QML API
        return self._chart_analysis_busy

    @Property(str, notify=chartAnalysisChanged)
    def chartAnalysisJson(self) -> str:  # noqa: N802 - QML API
        return self._chart_analysis_json

    @Property(str, notify=chartAnalysisChanged)
    def chartAnalysisStatus(self) -> str:  # noqa: N802 - QML API
        return self._chart_analysis_status

    @Property(str, notify=chartAnalysisChanged)
    def chartAnalysisError(self) -> str:  # noqa: N802 - QML API
        return self._chart_analysis_error

    @Property(int, notify=chartAnalysisChanged)
    def chartAnalysisProgress(self) -> int:  # noqa: N802 - QML API
        return self._chart_analysis_progress

    @Property(int, notify=chartAnalysisChanged)
    def chartAnalysisProgressTotal(self) -> int:  # noqa: N802 - QML API
        return self._chart_analysis_progress_total

'''

APP_METHODS = '''    @Slot(str)
    def analyzeChart(self, identity: str):  # noqa: N802 - QML API
        if self._chart_analysis_busy:
            self._set_status("A CHART DNA analysis is already running.")
            return
        row = self.songs_source.row_for_identity(str(identity))
        if not row:
            self._warn("CHART NOT IN CATALOG", "Refresh the Songs library and try analyzing this chart again.")
            return
        raw_paths = row.get("paths") or [row.get("path")]
        paths = []
        seen = set()
        for raw_path in raw_paths:
            if not raw_path:
                continue
            path = Path(str(raw_path)).expanduser()
            key = os.path.normcase(os.path.abspath(str(path))).casefold()
            if key not in seen:
                seen.add(key)
                paths.append(str(path))
        if not paths:
            self._warn("TJA FILE NOT FOUND", "This catalog entry does not have a physical TJA path to analyze.")
            return

        self._chart_analysis_busy = True
        self._chart_analysis_json = "[]"
        self._chart_analysis_error = ""
        self._chart_analysis_progress = 0
        self._chart_analysis_progress_total = len(paths)
        self._chart_analysis_status = "Preparing chart analysis…"
        self.chartAnalysisChanged.emit()
        self.chartAnalysisRequested.emit()

        thread = QThread(self)
        worker = ChartAnalysisWorker(
            paths,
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

    @Slot(int, int, str)
    def _on_chart_analysis_progress(self, current: int, total: int, source_path: str) -> None:
        self._chart_analysis_progress = int(current)
        self._chart_analysis_progress_total = int(total)
        self._chart_analysis_status = f"Analyzing {current:,} of {total:,}: {Path(source_path).name}"
        self.chartAnalysisChanged.emit()

    @Slot(list)
    def _on_chart_analysis_finished(self, results: list) -> None:
        self._chart_analysis_json = json.dumps(results, ensure_ascii=False, separators=(",", ":"))
        self._chart_analysis_busy = False
        errors = sum(bool(item.get("error")) for item in results)
        successful = len(results) - errors
        self._chart_analysis_status = (
            f"{successful:,} chart file(s) ready; {errors:,} error(s)."
            if errors else f"{successful:,} chart file(s) ready."
        )
        self.chartAnalysisChanged.emit()
        self._set_status("CHART DNA analysis ready." if not errors else "CHART DNA analysis completed with file errors.")

    @Slot(str)
    def _on_chart_analysis_failed(self, message: str) -> None:
        self._chart_analysis_error = str(message)
        self._chart_analysis_busy = False
        self._chart_analysis_status = "Chart analysis failed."
        self.chartAnalysisChanged.emit()
        self._set_status("CHART DNA analysis failed.")

    @Slot()
    def _on_chart_analysis_thread_finished(self) -> None:
        self._chart_analysis_worker = None
        self._chart_analysis_thread = None

'''

DIALOG_QML = '''    Dialog {
        id: chartAnalysisDialog
        modal: true
        title: "CHART DNA"
        anchors.centerIn: parent
        width: Math.min(1040, window.width - 48)
        height: Math.min(790, window.height - 48)
        property var records: []
        property int sourceIndex: 0
        property int courseIndex: 0
        property var selectedRecord: records.length > sourceIndex ? records[sourceIndex] : null
        property var courseList: selectedRecord && selectedRecord.analysis ? selectedRecord.analysis.courses : []
        property var selectedCourse: courseList.length > courseIndex ? courseList[courseIndex] : null
        property var emptyMetrics: ({
            notes: { total_hits: 0, small_don: 0, small_ka: 0, big_don: 0, big_ka: 0 },
            density: { average_nps: null, maximum_measure_nps: null },
            streams: { triples: 0, quads: 0, longest_run: 0, long_stream_count: 0, triple_patterns: ({}), quad_patterns: ({}) },
            timing: { measure_count: 0, base_bpm: null, final_bpm: null, bpm_changes: 0, scroll_changes: 0, gogo_blocks: 0 },
            special_notes: { rolls: 0, big_rolls: 0, balloons: 0, kusudama: 0 }
        })
        property var metrics: selectedCourse && selectedCourse.common ? selectedCourse.common : emptyMetrics

        function refreshData() {
            try {
                records = JSON.parse(bridge.chartAnalysisJson || "[]")
            } catch (error) {
                records = []
            }
            if (sourceIndex >= records.length)
                sourceIndex = 0
            const count = selectedRecord && selectedRecord.analysis ? selectedRecord.analysis.courses.length : 0
            if (courseIndex >= count)
                courseIndex = 0
        }
        function patternSummary(patterns) {
            if (!patterns)
                return "None recorded"
            const keys = Object.keys(patterns)
            keys.sort(function(a, b) { return Number(patterns[b]) - Number(patterns[a]) || a.localeCompare(b) })
            if (!keys.length)
                return "None recorded"
            return keys.slice(0, 14).map(function(key) { return key + "  × " + patterns[key] }).join("     ·     ")
        }
        onOpened: refreshData()
        background: Rectangle { color: "#050505"; border.color: window.taikoYellow; border.width: 2; radius: 0 }
        contentItem: ColumnLayout {
            spacing: 10
            RowLayout {
                Layout.fillWidth: true
                Text {
                    Layout.fillWidth: true
                    text: "CHART DNA / COURSE ANALYSIS"
                    color: window.taikoYellow
                    font.pixelSize: Math.round(17 * window.baseFontScale)
                    font.bold: true
                    font.letterSpacing: 1
                }
                FlatButton { text: "CLOSE"; accent: window.line; quiet: true; onClicked: chartAnalysisDialog.close() }
            }
            Text {
                Layout.fillWidth: true
                text: bridge.chartAnalysisStatus
                color: window.textSecondary
                font.pixelSize: Math.round(11 * window.baseFontScale)
                elide: Text.ElideRight
            }
            ProgressBar {
                Layout.fillWidth: true
                visible: bridge.chartAnalysisBusy
                from: 0
                to: Math.max(1, bridge.chartAnalysisProgressTotal)
                value: bridge.chartAnalysisProgress
            }
            Text {
                Layout.fillWidth: true
                visible: bridge.chartAnalysisError.length > 0
                text: bridge.chartAnalysisError
                color: window.taikoRed
                wrapMode: Text.Wrap
            }
            Text {
                Layout.fillWidth: true
                visible: chartAnalysisDialog.selectedRecord && chartAnalysisDialog.selectedRecord.error.length > 0
                text: chartAnalysisDialog.selectedRecord ? chartAnalysisDialog.selectedRecord.error : ""
                color: window.taikoRed
                wrapMode: Text.Wrap
            }
            RowLayout {
                Layout.fillWidth: true
                visible: chartAnalysisDialog.records.length > 0
                Text { text: "SOURCE FILE"; color: window.muted; font.pixelSize: 10; font.bold: true }
                ComboBox {
                    Layout.fillWidth: true
                    model: chartAnalysisDialog.records.map(function(item) { return item.source_path })
                    currentIndex: chartAnalysisDialog.sourceIndex
                    onActivated: function(index) { chartAnalysisDialog.sourceIndex = index; chartAnalysisDialog.courseIndex = 0 }
                }
                Text { text: "COURSE"; color: window.muted; font.pixelSize: 10; font.bold: true }
                ComboBox {
                    Layout.preferredWidth: 190
                    model: chartAnalysisDialog.courseList.map(function(item) {
                        return item.course + (item.level === null ? "" : " · Lv." + item.level)
                    })
                    currentIndex: chartAnalysisDialog.courseIndex
                    onActivated: function(index) { chartAnalysisDialog.courseIndex = index }
                }
            }
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: chartAnalysisDialog.metrics !== null
                color: "#101010"
                border.color: window.line
                border.width: 1
                ScrollView {
                    anchors.fill: parent
                    anchors.margins: 12
                    clip: true
                    ColumnLayout {
                        width: parent.width
                        spacing: 12
                        Text {
                            Layout.fillWidth: true
                            text: chartAnalysisDialog.selectedRecord && chartAnalysisDialog.selectedRecord.analysis
                                  ? (chartAnalysisDialog.selectedRecord.analysis.metadata.title || chartAnalysisDialog.selectedRecord.source_path)
                                  : ""
                            color: window.textBright
                            font.pixelSize: Math.round(19 * window.baseFontScale)
                            font.bold: true
                            elide: Text.ElideRight
                        }
                        Text {
                            Layout.fillWidth: true
                            text: chartAnalysisDialog.selectedCourse
                                  ? ("LEVEL " + (chartAnalysisDialog.selectedCourse.level === null ? "?" : chartAnalysisDialog.selectedCourse.level)
                                     + "     ·     " + (chartAnalysisDialog.selectedCourse.has_branches ? chartAnalysisDialog.selectedCourse.branch_sections.length + " BRANCH SECTION(S)" : "UNBRANCHED"))
                                  : "NO COURSE DATA"
                            color: window.textSecondary
                            font.pixelSize: Math.round(10 * window.baseFontScale)
                        }
                        GridLayout {
                            Layout.fillWidth: true
                            columns: 4
                            rowSpacing: 8
                            columnSpacing: 8
                            Repeater {
                                model: [
                                    {label: "TOTAL HITS", value: chartAnalysisDialog.metrics.notes.total_hits},
                                    {label: "AVERAGE NPS", value: chartAnalysisDialog.metrics.density.average_nps === null ? "—" : chartAnalysisDialog.metrics.density.average_nps},
                                    {label: "TRIPLES", value: chartAnalysisDialog.metrics.streams.triples},
                                    {label: "QUADS", value: chartAnalysisDialog.metrics.streams.quads}
                                ]
                                delegate: Rectangle {
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 72
                                    color: "#181818"
                                    border.color: window.line
                                    ColumnLayout {
                                        anchors.fill: parent
                                        anchors.margins: 9
                                        spacing: 2
                                        Text { text: modelData.value; color: window.textBright; font.pixelSize: 21; font.bold: true }
                                        Text { text: modelData.label; color: window.muted; font.pixelSize: 9; font.bold: true }
                                    }
                                }
                            }
                        }
                        Text { text: "NOTE BREAKDOWN"; color: window.taikoYellow; font.bold: true; font.pixelSize: 11 }
                        Text {
                            Layout.fillWidth: true
                            text: "Small Don  " + chartAnalysisDialog.metrics.notes.small_don
                                  + "     Small Ka  " + chartAnalysisDialog.metrics.notes.small_ka
                                  + "     Big Don  " + chartAnalysisDialog.metrics.notes.big_don
                                  + "     Big Ka  " + chartAnalysisDialog.metrics.notes.big_ka
                            color: window.textMain
                            font.pixelSize: 12
                            wrapMode: Text.Wrap
                        }
                        Text { text: "TRIPLE PATTERNS"; color: window.taikoYellow; font.bold: true; font.pixelSize: 11 }
                        Text {
                            Layout.fillWidth: true
                            text: chartAnalysisDialog.patternSummary(chartAnalysisDialog.metrics.streams.triple_patterns)
                            color: window.textMain
                            wrapMode: Text.Wrap
                            font.pixelSize: 12
                        }
                        Text { text: "QUAD PATTERNS"; color: window.taikoYellow; font.bold: true; font.pixelSize: 11 }
                        Text {
                            Layout.fillWidth: true
                            text: chartAnalysisDialog.patternSummary(chartAnalysisDialog.metrics.streams.quad_patterns)
                            color: window.textMain
                            wrapMode: Text.Wrap
                            font.pixelSize: 12
                        }
                        Text { text: "STREAMS & DENSITY"; color: window.taikoYellow; font.bold: true; font.pixelSize: 11 }
                        Text {
                            Layout.fillWidth: true
                            text: "Longest run  " + chartAnalysisDialog.metrics.streams.longest_run
                                  + "     Long streams  " + chartAnalysisDialog.metrics.streams.long_stream_count
                                  + "     Maximum measure NPS  " + (chartAnalysisDialog.metrics.density.maximum_measure_nps === null ? "—" : chartAnalysisDialog.metrics.density.maximum_measure_nps)
                                  + "     Measures  " + chartAnalysisDialog.metrics.timing.measure_count
                            color: window.textMain
                            wrapMode: Text.Wrap
                            font.pixelSize: 12
                        }
                        Text { text: "MECHANICS & TIMING"; color: window.taikoYellow; font.bold: true; font.pixelSize: 11 }
                        Text {
                            Layout.fillWidth: true
                            text: "BPM  " + (chartAnalysisDialog.metrics.timing.base_bpm === null ? "—" : chartAnalysisDialog.metrics.timing.base_bpm)
                                  + " → " + (chartAnalysisDialog.metrics.timing.final_bpm === null ? "—" : chartAnalysisDialog.metrics.timing.final_bpm)
                                  + "     BPM changes  " + chartAnalysisDialog.metrics.timing.bpm_changes
                                  + "     Scroll changes  " + chartAnalysisDialog.metrics.timing.scroll_changes
                                  + "     Go-Go blocks  " + chartAnalysisDialog.metrics.timing.gogo_blocks
                                  + "     Rolls  " + chartAnalysisDialog.metrics.special_notes.rolls
                                  + "     Big rolls  " + chartAnalysisDialog.metrics.special_notes.big_rolls
                                  + "     Balloons  " + chartAnalysisDialog.metrics.special_notes.balloons
                                  + "     Kusudama  " + chartAnalysisDialog.metrics.special_notes.kusudama
                            color: window.textMain
                            wrapMode: Text.Wrap
                            font.pixelSize: 12
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: chartAnalysisDialog.selectedCourse && chartAnalysisDialog.selectedCourse.warnings && chartAnalysisDialog.selectedCourse.warnings.length > 0
                            text: chartAnalysisDialog.selectedCourse ? ("PARSER NOTES\n" + chartAnalysisDialog.selectedCourse.warnings.join("\n")) : ""
                            color: window.muted
                            wrapMode: Text.Wrap
                            font.pixelSize: 10
                        }
                    }
                }
            }
            Text {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: !bridge.chartAnalysisBusy && chartAnalysisDialog.records.length === 0 && bridge.chartAnalysisError.length === 0
                text: "No analysis results were returned. Check that this card still has an installed TJA file."
                color: window.textSecondary
                wrapMode: Text.Wrap
            }
            RowLayout {
                Layout.fillWidth: true
                Text {
                    Layout.fillWidth: true
                    text: chartAnalysisDialog.records.length > 0
                          ? chartAnalysisDialog.records.filter(function(item) { return item.cached }).length + " cached · "
                            + chartAnalysisDialog.records.filter(function(item) { return !item.cached && !item.error }).length + " newly analyzed"
                          : "Analysis is read-only; source TJA files are never modified."
                    color: window.muted
                    font.pixelSize: 9
                }
                FlatButton { text: "DONE"; accent: window.taikoYellow; onClicked: chartAnalysisDialog.close() }
            }
        }
    }

'''

QML_ACTION_ANCHOR = '''                                                ToolTip.text: "Play this chart's associated WAV/OGG audio in your default Windows audio player"
                                                ToolTip.visible: playHover.hovered
                                            }
'''
QML_CONNECTION_ANCHOR = "                function onAudioSelectionRequested() { audioChoiceDialog.open() }\n"
QML_DIALOG_ANCHOR = "    FileDialog {\n        id: batchTextFileDialog\n"


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"Expected exactly one {label} anchor; found {count}. No files were written.")
    return text.replace(old, new, 1)


def patch_app_text(source: str) -> str:
    if "from tja_playlister_chart_dna import analyze_chart_paths" in source:
        raise RuntimeError("The CHART DNA app integration already appears to be installed.")
    updated = replace_once(
        source,
        APP_IMPORT_ANCHOR,
        APP_IMPORT_ANCHOR + "from tja_playlister_chart_dna import analyze_chart_paths\n",
        "analysis import",
    )
    updated = replace_once(
        updated,
        "class TJAPlaylisterBridge(QObject):\n",
        WORKER_CLASS + "class TJAPlaylisterBridge(QObject):\n",
        "worker class insertion",
    )
    updated = replace_once(updated, APP_SIGNAL_ANCHOR,
        APP_SIGNAL_ANCHOR + "    chartAnalysisChanged = Signal()\n    chartAnalysisRequested = Signal()\n",
        "bridge signal",
    )
    updated = replace_once(updated, APP_INIT_ANCHOR,
        APP_INIT_ANCHOR +
        "        self._chart_analysis_thread: QThread | None = None\n"
        "        self._chart_analysis_worker: QObject | None = None\n"
        "        self._chart_analysis_busy = False\n"
        "        self._chart_analysis_json = \"[]\"\n"
        "        self._chart_analysis_status = \"No chart analyzed yet.\"\n"
        "        self._chart_analysis_error = \"\"\n"
        "        self._chart_analysis_progress = 0\n"
        "        self._chart_analysis_progress_total = 0\n",
        "bridge initialization",
    )
    updated = replace_once(updated, APP_PROPERTY_ANCHOR, APP_PROPERTY_ANCHOR + "\n" + APP_PROPERTIES,
                           "bridge properties and methods")
    updated = replace_once(updated, APP_METHOD_ANCHOR, APP_METHODS + APP_METHOD_ANCHOR,
                           "bridge analysis methods")
    updated = replace_once(updated, APP_SHUTDOWN_ANCHOR, APP_SHUTDOWN_ANCHOR +
                           "        chart_thread = self._chart_analysis_thread\n"
                           "        if chart_thread is not None and chart_thread.isRunning():\n"
                           "            chart_thread.requestInterruption()\n"
                           "            # Chart analysis is read-only and must finish before Qt teardown.\n"
                           "            chart_thread.wait(5000)\n",
                           "shutdown wait")
    return updated


def patch_qml_text(source: str) -> str:
    if "id: chartAnalysisDialog" in source or "bridge.analyzeChart(model.identity)" in source:
        raise RuntimeError("The CHART DNA QML integration already appears to be installed.")
    updated = replace_once(source, QML_DIALOG_ANCHOR, DIALOG_QML + QML_DIALOG_ANCHOR,
                           "Chart DNA dialog")
    updated = replace_once(updated, QML_ACTION_ANCHOR,
        QML_ACTION_ANCHOR +
        '''                                            SongActionButton {
                                                glyph: "◎"
                                                accent: window.taikoYellow
                                                ToolTip.text: "Analyze this chart's courses, note patterns and timing"
                                                onClicked: bridge.analyzeChart(model.identity)
                                            }
''',
        "Song Target action",
    )
    updated = replace_once(updated, QML_CONNECTION_ANCHOR,
        QML_CONNECTION_ANCHOR +
        "                function onChartAnalysisRequested() { chartAnalysisDialog.refreshData(); chartAnalysisDialog.open() }\n"
        "                function onChartAnalysisChanged() { chartAnalysisDialog.refreshData() }\n",
        "Chart DNA dialog connections",
    )
    # The card's action stack gains a third vertical icon. Reserve enough height
    # so it does not overflow into the neighboring row.
    updated = replace_once(updated,
        "                                    height: Math.max(84, songInfoColumn.implicitHeight + 14)\n",
        "                                    height: Math.max(118, songInfoColumn.implicitHeight + 14)\n",
        "Song Target card height",
    )
    return updated


def atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=path.parent,
                                         prefix=f".{path.name}.", suffix=".tmp", delete=False) as stream:
            temp_name = stream.name
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
        temp_name = None
    finally:
        if temp_name and os.path.exists(temp_name):
            os.unlink(temp_name)


def main() -> int:
    root = Path(__file__).resolve().parent
    app_path = root / "tja_playlister_app.py"
    qml_path = root / "qml" / "Main.qml"
    if not app_path.is_file() or not qml_path.is_file():
        print("ERROR: Run this script from the TJAPlaylister project root.", file=sys.stderr)
        return 2

    app_source = app_path.read_text(encoding="utf-8")
    qml_source = qml_path.read_text(encoding="utf-8")
    # Build both complete outputs before changing either file. Anchor mismatches
    # therefore leave the checkout untouched.
    try:
        patched_app = patch_app_text(app_source)
        patched_qml = patch_qml_text(qml_source)
    except RuntimeError as exc:
        print(f"PATCH ABORTED: {exc}", file=sys.stderr)
        return 3

    atomic_write(app_path, patched_app)
    atomic_write(qml_path, patched_qml)
    print("CHART DNA Sprint 3 integration applied.")
    print("Updated: tja_playlister_app.py, qml/Main.qml")
    print("New analyses will be saved under: tja_analysis/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
