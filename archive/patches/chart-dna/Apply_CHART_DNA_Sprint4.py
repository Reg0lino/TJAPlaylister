#!/usr/bin/env python3
"""Install CHART DNA Sprint 4 branch, occurrence and tag inspection in QML."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

DIALOG_START = '    Dialog {\n        id: chartAnalysisDialog\n'
DIALOG_END = '    FileDialog {\n        id: batchTextFileDialog\n'
DIALOG_MARKER = 'id: chartAnalysisBranchScopeCombo'

DIALOG_QML = r'''    Dialog {
        id: chartAnalysisDialog
        modal: true
        title: "CHART DNA"
        anchors.centerIn: parent
        width: Math.min(1120, window.width - 48)
        height: Math.min(840, window.height - 48)
        property var records: []
        property int sourceIndex: 0
        property int courseIndex: 0
        property int scopeIndex: 0
        property int patternKindIndex: 0
        property string selectedPatternSignature: ""
        property var selectedRecord: records.length > sourceIndex ? records[sourceIndex] : null
        property var courseList: selectedRecord && selectedRecord.analysis ? selectedRecord.analysis.courses : []
        property var selectedCourse: courseList.length > courseIndex ? courseList[courseIndex] : null
        property var emptyMetrics: ({
            notes: { total_hits: 0, small_don: 0, small_ka: 0, big_don: 0, big_ka: 0, don_ratio: 0, ka_ratio: 0, big_ratio: 0 },
            density: { average_nps: null, average_measure_nps: null, maximum_measure_nps: null },
            streams: { triples: 0, quads: 0, longest_run: 0, long_stream_count: 0, triple_patterns: ({}), quad_patterns: ({}), triple_occurrences: [], quad_occurrences: [] },
            timing: { measure_count: 0, base_bpm: null, final_bpm: null, bpm_changes: 0, scroll_changes: 0, gogo_blocks: 0 },
            special_notes: { rolls: 0, big_rolls: 0, balloons: 0, kusudama: 0 }
        })

        function buildScopeChoices() {
            if (!selectedCourse)
                return []
            const sections = selectedCourse.branch_sections || []
            let continuation = []
            for (let i = 0; i < sections.length; i++) {
                const branch = String(sections[i].continuation_clock_branch || "M")
                if (continuation.indexOf(branch) < 0)
                    continuation.push(branch)
            }
            const commonLabel = sections.length
                ? "SHARED + " + continuation.join(" / ") + " CONTINUATION"
                : "FULL COURSE"
            const choices = [{
                label: commonLabel,
                metrics: selectedCourse.common || emptyMetrics,
                tags: selectedCourse.tags || [],
                warnings: selectedCourse.warnings || []
            }]
            const order = ["N", "E", "M"]
            for (let i = 0; i < sections.length; i++) {
                const section = sections[i]
                const branches = section.branches || ({})
                for (let j = 0; j < order.length; j++) {
                    const branchName = order[j]
                    const branch = branches[branchName]
                    if (!branch)
                        continue
                    const branchLabel = branchName === "N" ? "NORMAL" : branchName === "E" ? "EXPERT" : "MASTER"
                    choices.push({
                        label: "SECTION " + section.index + " · " + branchLabel,
                        metrics: branch.metrics || emptyMetrics,
                        tags: branch.tags || [],
                        warnings: branch.warnings || []
                    })
                }
            }
            return choices
        }

        property var scopeChoices: buildScopeChoices()
        property var selectedScope: scopeChoices.length > scopeIndex ? scopeChoices[scopeIndex] : (scopeChoices.length > 0 ? scopeChoices[0] : null)
        property var metrics: selectedScope ? selectedScope.metrics : emptyMetrics
        property var tagList: selectedScope ? (selectedScope.tags || []) : []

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
            if (scopeIndex >= scopeChoices.length)
                scopeIndex = 0
            selectedPatternSignature = ""
        }

        function patternRows() {
            const streams = metrics.streams || ({})
            const patterns = patternKindIndex === 0 ? (streams.triple_patterns || ({})) : (streams.quad_patterns || ({}))
            const keys = Object.keys(patterns)
            keys.sort(function(a, b) {
                return Number(patterns[b]) - Number(patterns[a]) || a.localeCompare(b)
            })
            return keys.slice(0, 24).map(function(key) {
                return { signature: key, count: Number(patterns[key]) }
            })
        }

        function activePatternSignature() {
            const rows = patternRows()
            if (rows.some(function(row) { return row.signature === selectedPatternSignature }))
                return selectedPatternSignature
            return rows.length ? rows[0].signature : ""
        }

        function occurrenceRows() {
            const streams = metrics.streams || ({})
            const occurrences = patternKindIndex === 0
                ? (streams.triple_occurrences || [])
                : (streams.quad_occurrences || [])
            const signature = activePatternSignature()
            return occurrences.filter(function(item) { return item.signature === signature }).slice(0, 50)
        }

        function locationText(measure, slot) {
            return "M" + String(measure || 0).padStart(2, "0") + " · SLOT " + (Number(slot || 0) + 1)
        }

        function intervalText(occurrence) {
            const beats = (occurrence.intervals_beats || []).map(function(value) { return Number(value).toFixed(3).replace(/0+$/, "").replace(/\.$/, "") })
            const seconds = (occurrence.intervals_seconds || []).map(function(value) { return Number(value).toFixed(3).replace(/0+$/, "").replace(/\.$/, "") + "s" })
            return "Beat gaps: " + beats.join(" · ") + "    Time gaps: " + seconds.join(" · ")
        }

        function contextText(occurrence) {
            const before = (occurrence.context_before || []).join(" ")
            const after = (occurrence.context_after || []).join(" ")
            return (before ? before + "  " : "") + "[ " + occurrence.signature + " ]" + (after ? "  " + after : "")
        }

        onOpened: refreshData()
        background: Rectangle { color: "#050505"; border.color: window.taikoYellow; border.width: 2; radius: 0 }
        contentItem: ColumnLayout {
            spacing: 9
            RowLayout {
                Layout.fillWidth: true
                Text {
                    Layout.fillWidth: true
                    text: "CHART DNA / PATTERN INSPECTOR"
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
                    onActivated: function(index) {
                        chartAnalysisDialog.sourceIndex = index
                        chartAnalysisDialog.courseIndex = 0
                        chartAnalysisDialog.scopeIndex = 0
                        chartAnalysisDialog.selectedPatternSignature = ""
                    }
                }
                Text { text: "COURSE"; color: window.muted; font.pixelSize: 10; font.bold: true }
                ComboBox {
                    Layout.preferredWidth: 190
                    model: chartAnalysisDialog.courseList.map(function(item) {
                        return item.course + (item.level === null ? "" : " · Lv." + item.level)
                    })
                    currentIndex: chartAnalysisDialog.courseIndex
                    onActivated: function(index) {
                        chartAnalysisDialog.courseIndex = index
                        chartAnalysisDialog.scopeIndex = 0
                        chartAnalysisDialog.selectedPatternSignature = ""
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                visible: chartAnalysisDialog.scopeChoices.length > 1
                Text { text: "CHART PATH"; color: window.muted; font.pixelSize: 10; font.bold: true }
                ComboBox {
                    id: chartAnalysisBranchScopeCombo
                    Layout.fillWidth: true
                    model: chartAnalysisDialog.scopeChoices.map(function(item) { return item.label })
                    currentIndex: chartAnalysisDialog.scopeIndex
                    onActivated: function(index) {
                        chartAnalysisDialog.scopeIndex = index
                        chartAnalysisDialog.selectedPatternSignature = ""
                    }
                }
            }
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: chartAnalysisDialog.selectedCourse !== null
                color: "#101010"
                border.color: window.line
                border.width: 1
                ScrollView {
                    anchors.fill: parent
                    anchors.margins: 12
                    clip: true
                    ColumnLayout {
                        width: parent.width
                        spacing: 11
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
                                     + "     ·     " + (chartAnalysisDialog.selectedCourse.has_branches ? chartAnalysisDialog.selectedCourse.branch_sections.length + " BRANCH SECTION(S)" : "UNBRANCHED")
                                     + "     ·     " + (chartAnalysisDialog.selectedScope ? chartAnalysisDialog.selectedScope.label : ""))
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
                                    Layout.preferredHeight: 68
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
                        Text { text: "AUTOMATIC CHART TAGS"; color: window.taikoYellow; font.bold: true; font.pixelSize: 11 }
                        Flow {
                            id: chartAnalysisTagList
                            Layout.fillWidth: true
                            spacing: 5
                            Repeater {
                                model: chartAnalysisDialog.tagList
                                delegate: Rectangle {
                                    width: tagText.implicitWidth + 18
                                    height: 26
                                    color: "#202020"
                                    border.color: window.taikoYellow
                                    border.width: 1
                                    Text {
                                        id: tagText
                                        anchors.centerIn: parent
                                        text: modelData.label
                                        color: window.textMain
                                        font.pixelSize: 10
                                        font.bold: true
                                    }
                                    HoverHandler { id: tagHover }
                                    ToolTip.text: modelData.group + " · " + modelData.reason
                                    ToolTip.visible: tagHover.hovered
                                    ToolTip.delay: 250
                                }
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 3
                            Repeater {
                                model: chartAnalysisDialog.tagList
                                delegate: Text {
                                    Layout.fillWidth: true
                                    text: modelData.group + " / " + modelData.label + " — " + modelData.reason
                                    color: window.textSecondary
                                    wrapMode: Text.WordWrap
                                    font.pixelSize: 10
                                }
                            }
                            Text {
                                Layout.fillWidth: true
                                text: "Low / Medium / High density bands will be calibrated against the installed library before being assigned. Density Peaks is measured relative to this chart's own average."
                                color: window.muted
                                wrapMode: Text.WordWrap
                                font.pixelSize: 9
                            }
                            Text {
                                Layout.fillWidth: true
                                visible: chartAnalysisDialog.tagList.length === 0
                                text: "No descriptive tags meet the current evidence rules for this path."
                                color: window.muted
                                font.pixelSize: 10
                            }
                        }
                        Text { text: "NOTE BREAKDOWN"; color: window.taikoYellow; font.bold: true; font.pixelSize: 11 }
                        Text {
                            Layout.fillWidth: true
                            text: "Small Don  " + chartAnalysisDialog.metrics.notes.small_don
                                  + "     Small Ka  " + chartAnalysisDialog.metrics.notes.small_ka
                                  + "     Big Don  " + chartAnalysisDialog.metrics.notes.big_don
                                  + "     Big Ka  " + chartAnalysisDialog.metrics.notes.big_ka
                                  + "     Don share  " + Math.round((chartAnalysisDialog.metrics.notes.don_ratio || 0) * 100) + "%"
                                  + "     Ka share  " + Math.round((chartAnalysisDialog.metrics.notes.ka_ratio || 0) * 100) + "%"
                            color: window.textMain
                            font.pixelSize: 12
                            wrapMode: Text.Wrap
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Text { Layout.fillWidth: true; text: "PATTERN EXPLORER"; color: window.taikoYellow; font.bold: true; font.pixelSize: 11 }
                            ComboBox {
                                id: chartAnalysisPatternKindCombo
                                Layout.preferredWidth: 145
                                model: ["Triples", "Quads"]
                                currentIndex: chartAnalysisDialog.patternKindIndex
                                onActivated: function(index) {
                                    chartAnalysisDialog.patternKindIndex = index
                                    chartAnalysisDialog.selectedPatternSignature = ""
                                }
                            }
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 5
                            Repeater {
                                model: chartAnalysisDialog.patternRows()
                                delegate: Rectangle {
                                    property bool activePattern: modelData.signature === chartAnalysisDialog.activePatternSignature()
                                    width: patternLabel.implicitWidth + patternCount.implicitWidth + 27
                                    height: 29
                                    color: activePattern ? "#3A3020" : "#1A1A1A"
                                    border.color: activePattern ? window.taikoYellow : window.line
                                    border.width: 1
                                    Row {
                                        anchors.centerIn: parent
                                        spacing: 6
                                        Text { id: patternLabel; text: modelData.signature; color: window.textMain; font.pixelSize: 11; font.bold: true }
                                        Text { id: patternCount; text: "× " + modelData.count; color: window.taikoYellow; font.pixelSize: 10 }
                                    }
                                    TapHandler {
                                        acceptedButtons: Qt.LeftButton
                                        onTapped: chartAnalysisDialog.selectedPatternSignature = modelData.signature
                                    }
                                }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: chartAnalysisDialog.patternRows().length === 0
                            text: "No overlapping patterns of this length were detected in the selected path."
                            color: window.muted
                            font.pixelSize: 10
                        }
                        Text {
                            Layout.fillWidth: true
                            text: "PATTERN OCCURRENCES  ·  " + chartAnalysisDialog.activePatternSignature()
                            color: window.taikoYellow
                            font.bold: true
                            font.pixelSize: 11
                        }
                        Repeater {
                            model: chartAnalysisDialog.occurrenceRows()
                            delegate: Rectangle {
                                Layout.fillWidth: true
                                implicitHeight: occurrenceColumn.implicitHeight + 14
                                color: "#181818"
                                border.color: window.line
                                ColumnLayout {
                                    id: occurrenceColumn
                                    anchors.fill: parent
                                    anchors.margins: 7
                                    spacing: 3
                                    Text {
                                        Layout.fillWidth: true
                                        text: chartAnalysisDialog.locationText(modelData.start_measure, modelData.start_slot)
                                              + "  →  " + chartAnalysisDialog.locationText(modelData.end_measure, modelData.end_slot)
                                        color: window.textBright
                                        font.pixelSize: 11
                                        font.bold: true
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        text: "Beat " + modelData.start_beat + "–" + modelData.end_beat
                                              + "     ·     " + chartAnalysisDialog.intervalText(modelData)
                                        color: window.textSecondary
                                        wrapMode: Text.Wrap
                                        font.pixelSize: 9
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        text: "Context  " + chartAnalysisDialog.contextText(modelData)
                                        color: window.muted
                                        font.pixelSize: 9
                                        wrapMode: Text.Wrap
                                    }
                                }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: chartAnalysisDialog.occurrenceRows().length === 0 && chartAnalysisDialog.patternRows().length > 0
                            text: "No occurrence locations are available for this pattern in the selected chart path."
                            color: window.muted
                            font.pixelSize: 10
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: chartAnalysisDialog.occurrenceRows().length >= 50
                            text: "Showing the first 50 occurrences for this pattern. The JSON record retains the full list."
                            color: window.muted
                            font.pixelSize: 9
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
                            visible: chartAnalysisDialog.selectedScope && chartAnalysisDialog.selectedScope.warnings && chartAnalysisDialog.selectedScope.warnings.length > 0
                            text: chartAnalysisDialog.selectedScope ? ("PARSER NOTES\n" + chartAnalysisDialog.selectedScope.warnings.join("\n")) : ""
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


def patch_qml(source: str) -> str:
    if DIALOG_MARKER in source:
        raise RuntimeError("CHART DNA Sprint 4 already appears to be installed.")
    if source.count(DIALOG_START) != 1:
        raise RuntimeError("Could not identify exactly one Sprint 3 CHART DNA dialog. No files were written.")
    start = source.index(DIALOG_START)
    end = source.find(DIALOG_END, start)
    if end < 0:
        raise RuntimeError("Could not find the dialog end anchor. No files were written.")
    old_dialog = source[start:end]
    if "id: chartAnalysisDialog" not in old_dialog or "patternSummary" not in old_dialog:
        raise RuntimeError("The existing CHART DNA dialog does not match the expected Sprint 3 layout. No files were written.")
    return source[:start] + DIALOG_QML + source[end:]


def atomic_write(path: Path, content: str) -> None:
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as stream:
            temporary = stream.name
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def main() -> int:
    root = Path(__file__).resolve().parent
    qml_path = root / "qml" / "Main.qml"
    if not qml_path.is_file():
        print("ERROR: Run this script from the TJAPlaylister project root.", file=sys.stderr)
        return 2
    try:
        source = qml_path.read_text(encoding="utf-8")
        updated = patch_qml(source)
    except (OSError, RuntimeError) as exc:
        print(f"PATCH ABORTED: {exc}", file=sys.stderr)
        return 3
    try:
        atomic_write(qml_path, updated)
    except OSError as exc:
        print(f"WRITE FAILED: {exc}", file=sys.stderr)
        return 4
    print("CHART DNA Sprint 4 UI integration applied.")
    print("Updated: qml/Main.qml")
    print("Added branch/path selection, explainable descriptive tags and pattern occurrence inspection.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
