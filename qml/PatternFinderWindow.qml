import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Window {
        id: patternFinderDialog
        property var backend
        property var hostWindow
        property int playlistCount: 0
        property bool allowClose: false
        visible: false
        title: "DNA Explorer"
        transientParent: hostWindow
        modality: Qt.NonModal
        flags: Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint | Qt.WindowCloseButtonHint | Qt.WindowMinMaxButtonsHint
        color: "#080808"
        width: hostWindow ? Math.min(1180, Math.max(920, hostWindow.width - 176)) : 1080
        height: hostWindow ? Math.min(760, Math.max(620, hostWindow.height - 120)) : 700
        minimumWidth: 900
        minimumHeight: 620
        x: hostWindow ? Math.round(hostWindow.x + (hostWindow.width - width) / 2) : 80
        y: hostWindow ? Math.round(hostWindow.y + (hostWindow.height - height) / 2) : 80

        property var indexData: ({})
        property string selectedPatternKey: ""
        property int kindIndex: 2
        property int scopeIndex: 0
        property var selectedMatchPaths: []

        function scopeCode() {
            return ["playlist_selected", "playlist_all", "catalog_selected", "library"][scopeIndex] || "playlist_selected"
        }

        function chooseDefaultScope() {
            if (backend.playlistSelectedCount > 0)
                scopeIndex = 0
            else if (playlistCount > 0)
                scopeIndex = 1
            else if (backend.selectedCount > 0)
                scopeIndex = 2
            else
                scopeIndex = 0
        }

        function scopeHasTracks() {
            if (scopeIndex === 0) return backend.playlistSelectedCount > 0
            if (scopeIndex === 1) return playlistCount > 0
            if (scopeIndex === 2) return backend.selectedCount > 0
            return backend.songCount > 0
        }

        function patternKey(item) {
            return String(item.kind || "") + "|" + String(item.signature || "")
        }

        function refreshData() {
            try {
                indexData = JSON.parse(backend.patternFinderJson || "{}")
            } catch (error) {
                indexData = ({})
            }
            const rows = visiblePatterns()
            if (!rows.some(function(item) { return patternKey(item) === selectedPatternKey }))
                setSelectedPattern(rows.length ? patternKey(rows[0]) : "")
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

        function setSelectedPattern(key) {
            const next = String(key || "")
            if (next !== selectedPatternKey)
                selectedMatchPaths = []
            selectedPatternKey = next
        }

        function isMatchSelected(sourcePath) {
            return selectedMatchPaths.indexOf(String(sourcePath || "")) >= 0
        }

        function toggleMatch(sourcePath) {
            const path = String(sourcePath || "")
            if (!path)
                return
            const next = selectedMatchPaths.slice(0)
            const index = next.indexOf(path)
            if (index >= 0)
                next.splice(index, 1)
            else
                next.push(path)
            selectedMatchPaths = next
        }

        function visibleMatchPaths() {
            const pattern = selectedPattern()
            const charts = pattern && pattern.charts ? pattern.charts : []
            const paths = []
            for (let i = 0; i < charts.length; i++) {
                const path = String(charts[i].source_path || "")
                if (path && paths.indexOf(path) < 0)
                    paths.push(path)
            }
            return paths
        }

        function selectAllVisibleMatches() {
            selectedMatchPaths = visibleMatchPaths()
        }

        function clearMatchSelection() {
            selectedMatchPaths = []
        }

        function requestClose() {
            if (backend.patternFinderBusy) {
                if (!patternFinderCloseConfirm.visible)
                    patternFinderCloseConfirm.open()
            } else {
                allowClose = true
                close()
            }
        }





        Rectangle {
            anchors.fill: parent
            color: "#080808"
            border.color: hostWindow ? hostWindow.taikoYellow : "#E5BC71"
            border.width: 1
            z: -1
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 18
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Text {
                        text: "DNA EXPLORER"
                        color: hostWindow.taikoYellow
                        font.pixelSize: Math.round(22 * hostWindow.baseFontScale)
                        font.bold: true
                        font.letterSpacing: 1.0
                    }
                    Text {
                        text: "CROSS-CHART RHYTHM DNA"
                        color: hostWindow.textSecondary
                        font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                        font.bold: true
                    }
                }
                DnaFlatButton {
                    hostWindow: patternFinderDialog.hostWindow
                    text: backend.patternFinderBusy ? "ANALYZING…" : (patternFinderDialog.scopeIndex === 3 ? "ANALYZE FULL LIBRARY" : "RUN ANALYSIS")
                    accent: hostWindow.taikoYellow
                    implicitHeight: 40
                    enabled: !backend.patternFinderBusy && !backend.chartAnalysisBusy && !backend.isBusy && patternFinderDialog.scopeHasTracks()
                    ToolTip.text: "Analyze only the selected scope. Unchanged charts reuse their saved JSON analysis."
                    onClicked: {
                        patternFinderDialog.clearMatchSelection()
                        backend.runPatternFinder(patternFinderDialog.scopeCode())
                    }
                }

            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Text {
                    text: "SCAN SCOPE"
                    color: hostWindow.taikoYellow
                    font.pixelSize: Math.round(14 * hostWindow.baseFontScale)
                    font.bold: true
                }
                ComboBox {
                    id: patternScopeCombo
                    Layout.fillWidth: true
                    Layout.minimumWidth: 320
                    Layout.preferredHeight: 40
                    font.pixelSize: Math.round(14 * hostWindow.baseFontScale)
                    model: [
                        "SELECTED PLAYLIST TRACKS · " + backend.playlistSelectedCount,
                        "CURRENT PLAYLIST · " + playlistCount,
                        "SELECTED CATALOG TRACKS · " + backend.selectedCount,
                        "ENTIRE LIBRARY · " + backend.songCount
                    ]
                    currentIndex: patternFinderDialog.scopeIndex
                    enabled: !backend.patternFinderBusy
                    onActivated: function(index) {
                        patternFinderDialog.scopeIndex = index
                        patternFinderDialog.clearMatchSelection()
                    }
                }
                Text {
                    text: patternFinderDialog.scopeIndex === 3 ? "FULL LIBRARY" : "FOCUSED SCOPE"
                    color: patternFinderDialog.scopeIndex === 3 ? hostWindow.taikoRed : hostWindow.blue
                    font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                    font.bold: true
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 4
                color: "#252525"
                Rectangle {
                    height: parent.height
                    width: backend.patternFinderProgressTotal > 0
                           ? parent.width * Math.min(1, backend.patternFinderProgress / backend.patternFinderProgressTotal) : 0
                    color: hostWindow.taikoYellow
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Text {
                    Layout.fillWidth: true
                    text: backend.patternFinderStatus
                    color: hostWindow.textSecondary
                    font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                    elide: Text.ElideRight
                }
                Text {
                    visible: backend.patternFinderError.length > 0
                    text: backend.patternFinderError
                    color: hostWindow.taikoRed
                    font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                    elide: Text.ElideRight
                    Layout.maximumWidth: parent.width * 0.45
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                ComboBox {
                    id: patternKindCombo
                    Layout.preferredWidth: 150
                    Layout.preferredHeight: 40
                    font.pixelSize: Math.round(14 * hostWindow.baseFontScale)
                    model: ["TRIPLES", "QUADS", "ALL"]
                    currentIndex: patternFinderDialog.kindIndex
                    onActivated: function(index) {
                        patternFinderDialog.kindIndex = index
                        patternFinderDialog.clearMatchSelection()
                        patternFinderDialog.setSelectedPattern("")
                        patternFinderDialog.refreshData()
                    }
                }
                TextField {
                    id: patternSearchField
                    Layout.fillWidth: true
                    placeholderText: "Filter signatures (examples: DKD, DKKD, D-BD-K)…"
                    color: hostWindow.textMain
                    selectionColor: hostWindow.taikoRed
                    selectedTextColor: "#FFFFFF"
                    font.pixelSize: Math.round(15 * hostWindow.baseFontScale)
                    padding: 10
                    Layout.preferredHeight: 40
                    selectByMouse: true
                    background: Rectangle { color: "#101010"; border.color: hostWindow.line; border.width: 1 }
                    onTextChanged: {
                        const rows = patternFinderDialog.visiblePatterns()
                        if (!rows.some(function(item) { return patternFinderDialog.patternKey(item) === patternFinderDialog.selectedPatternKey }))
                            patternFinderDialog.setSelectedPattern(rows.length ? patternFinderDialog.patternKey(rows[0]) : "")
                    }
                }
            }

            RowLayout {
                id: patternFinderBody
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 250
                spacing: 12

                Rectangle {
                    Layout.preferredWidth: 390
                    Layout.minimumWidth: 320
                    Layout.fillHeight: true
                    color: "#0D0D0D"
                    border.color: hostWindow.line
                    border.width: 1
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 12
                        spacing: 8
                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                Layout.fillWidth: true
                                text: "RHYTHM SIGNATURES"
                                color: hostWindow.taikoYellow
                                font.bold: true
                                font.pixelSize: Math.round(17 * hostWindow.baseFontScale)
                            }
                            Text {
                                text: patternFinderDialog.visiblePatterns().length.toLocaleString(Qt.locale(), 'f', 0) + " FOUND"
                                color: hostWindow.textSecondary
                                font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                            }
                        }
                        ListView {
                            id: patternFinderList
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            Layout.minimumHeight: 0
                            clip: true
                            spacing: 5
                            model: patternFinderDialog.visiblePatterns()
                            ScrollBar.vertical: ScrollBar {
                                width: 8
                                policy: ScrollBar.AsNeeded
                                background: Rectangle { color: "#080808" }
                                contentItem: Rectangle { color: parent.pressed ? hostWindow.taikoRed : parent.hovered ? "#777777" : "#444444" }
                            }
                            delegate: Rectangle {
                                width: patternFinderList.width
                                height: 54
                                color: patternFinderDialog.patternKey(modelData) === patternFinderDialog.selectedPatternKey ? "#292217" : "#141414"
                                border.color: patternFinderDialog.patternKey(modelData) === patternFinderDialog.selectedPatternKey ? hostWindow.taikoYellow : hostWindow.line
                                border.width: 1
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 12
                                    anchors.rightMargin: 12
                                    spacing: 10
                                    Text {
                                        text: modelData.kind === "Triples" ? "TRI" : "QUAD"
                                        color: hostWindow.textSecondary
                                        font.bold: true
                                        font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        text: modelData.signature
                                        color: hostWindow.textMain
                                        font.bold: true
                                        font.pixelSize: Math.round(17 * hostWindow.baseFontScale)
                                        elide: Text.ElideRight
                                    }
                                    Column {
                                        spacing: 2
                                        Text {
                                            text: "× " + Number(modelData.count || 0).toLocaleString(Qt.locale(), 'f', 0)
                                            color: hostWindow.taikoYellow
                                            font.bold: true
                                            font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                                            horizontalAlignment: Text.AlignRight
                                        }
                                        Text {
                                            text: modelData.chart_count + " charts"
                                            color: hostWindow.textSecondary
                                            font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                                            horizontalAlignment: Text.AlignRight
                                        }
                                    }
                                }
                                TapHandler {
                                    acceptedButtons: Qt.LeftButton
                                    onTapped: patternFinderDialog.setSelectedPattern(patternFinderDialog.patternKey(modelData))
                                }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: patternFinderDialog.visiblePatterns().length === 0
                            text: backend.patternFinderBusy ? "Building the pattern index…" : "No signatures match this filter. Choose a scope and run analysis."
                            color: hostWindow.textSecondary
                            wrapMode: Text.WordWrap
                            font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.fillHeight: true
                    color: "#0D0D0D"
                    border.color: hostWindow.line
                    border.width: 1
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 12
                        spacing: 8
                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                text: patternFinderDialog.selectedPattern()
                                      ? patternFinderDialog.selectedPattern().kind.toUpperCase() + "  ·  " + patternFinderDialog.selectedPattern().signature
                                      : "MATCHING CHART PATHS"
                                color: hostWindow.taikoYellow
                                font.bold: true
                                font.pixelSize: Math.round(17 * hostWindow.baseFontScale)
                                elide: Text.ElideRight
                            }
                            Text {
                                text: patternFinderDialog.selectedPattern() ? String(patternFinderDialog.selectedPattern().charts.length) + " MATCHES" : "0 MATCHES"
                                color: hostWindow.textSecondary
                                font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            Layout.minimumHeight: 28
                            visible: patternFinderDialog.selectedPattern() !== null
                            text: patternFinderDialog.selectedPattern()
                                  ? Number(patternFinderDialog.selectedPattern().count || 0).toLocaleString(Qt.locale(), 'f', 0) + " total occurrences across "
                                    + patternFinderDialog.selectedPattern().chart_count + " physical chart file(s) · "
                                    + patternFinderDialog.selectedPattern().match_count + " course/path match(es)"
                                  : "Choose a signature to inspect its matching charts."
                            color: hostWindow.textSecondary
                            font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                            wrapMode: Text.WordWrap
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 7
                            DnaFlatButton {
                                hostWindow: patternFinderDialog.hostWindow
                    text: "SELECT ALL"
                                accent: hostWindow.taikoYellow
                                quiet: true
                                enabled: patternFinderDialog.visibleMatchPaths().length > 0
                                onClicked: patternFinderDialog.selectAllVisibleMatches()
                            }
                            DnaFlatButton {
                                hostWindow: patternFinderDialog.hostWindow
                    text: "CLEAR"
                                accent: hostWindow.line
                                quiet: true
                                enabled: patternFinderDialog.selectedMatchPaths.length > 0
                                onClicked: patternFinderDialog.clearMatchSelection()
                            }
                            DnaFlatButton {
                                hostWindow: patternFinderDialog.hostWindow
                    text: "ADD " + patternFinderDialog.selectedMatchPaths.length + " TO PLAYLIST"
                                accent: hostWindow.taikoYellow
                                enabled: patternFinderDialog.selectedMatchPaths.length > 0
                                         && !backend.patternFinderBusy && !backend.chartAnalysisBusy && !backend.isBusy
                                onClicked: {
                                    const completed = backend.addPatternFinderMatches(JSON.stringify(patternFinderDialog.selectedMatchPaths))
                                    if (completed)
                                        patternFinderDialog.clearMatchSelection()
                                }
                            }
                        }
                        ListView {
                            id: patternMatchesList
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            Layout.minimumHeight: 0
                            clip: true
                            spacing: 7
                            model: patternFinderDialog.selectedPattern() ? patternFinderDialog.selectedPattern().charts : []
                            ScrollBar.vertical: ScrollBar {
                                width: 8
                                policy: ScrollBar.AsNeeded
                                background: Rectangle { color: "#080808" }
                                contentItem: Rectangle { color: parent.pressed ? hostWindow.taikoRed : parent.hovered ? "#777777" : "#444444" }
                            }
                            delegate: Rectangle {
                                width: patternMatchesList.width
                                height: matchColumn.implicitHeight + 18
                                color: patternFinderDialog.isMatchSelected(modelData.source_path) ? "#211c10" : "#151515"
                                border.color: patternFinderDialog.isMatchSelected(modelData.source_path) ? hostWindow.taikoYellow : hostWindow.line
                                border.width: 1
                                ColumnLayout {
                                    id: matchColumn
                                    anchors.fill: parent
                                    anchors.margins: 10
                                    spacing: 4
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 0
                                            text: modelData.title + (modelData.artist ? "  ·  " + modelData.artist : "")
                                            color: hostWindow.textBright
                                            font.bold: true
                                            font.pixelSize: Math.round(14 * hostWindow.baseFontScale)
                                            elide: Text.ElideRight
                                        }
                                        Text {
                                            text: "× " + Number(modelData.count || 0).toLocaleString(Qt.locale(), 'f', 0)
                                            color: hostWindow.taikoYellow
                                            font.bold: true
                                            font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                                        }
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        text: String(modelData.course || "Unknown") + (modelData.level === null || modelData.level === undefined ? "" : "  LV " + modelData.level)
                                              + "  ·  " + modelData.scope
                                        color: hostWindow.textSecondary
                                        font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                                        wrapMode: Text.WordWrap
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        text: modelData.source_path
                                        color: hostWindow.muted
                                        font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                                        wrapMode: Text.WrapAnywhere
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 0
                                            text: "SAMPLE POSITIONS  " + (modelData.sample_occurrences || []).map(function(item) {
                                                return "M" + item.start_measure + " · S" + item.start_slot
                                            }).join("   ")
                                            color: hostWindow.textSecondary
                                            font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                                            wrapMode: Text.WordWrap
                                        }
                                        DnaFlatButton {
                                            hostWindow: patternFinderDialog.hostWindow
                                            text: "DNA"
                                            accent: hostWindow.taikoYellow
                                            quiet: true
                                            enabled: !backend.chartAnalysisBusy && !backend.patternFinderBusy
                                            ToolTip.text: "Open this matched chart's DNA Profile"
                                            onClicked: backend.analyzePatternChart(modelData.source_path)
                                        }
                                        DnaFlatButton {
                                            hostWindow: patternFinderDialog.hostWindow
                    text: patternFinderDialog.isMatchSelected(modelData.source_path) ? "SELECTED" : "SELECT"
                                            accent: hostWindow.taikoYellow
                                            quiet: true
                                            onClicked: patternFinderDialog.toggleMatch(modelData.source_path)
                                        }
                                        DnaFlatButton {
                                            hostWindow: patternFinderDialog.hostWindow
                    text: "OPEN FOLDER"
                                            accent: hostWindow.blue
                                            quiet: true
                                            onClicked: backend.openPatternChartFolder(modelData.source_path)
                                        }
                                    }
                                }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: patternFinderDialog.selectedPattern() !== null && patternFinderDialog.selectedPattern().charts.length === 0
                            text: "No chart-path matches are available for this signature."
                            color: hostWindow.textSecondary
                            font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                        }
                    }
                }
            }

            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: hostWindow.line }
            Text {
                Layout.fillWidth: true
                text: {
                    const summary = patternFinderDialog.indexData.summary || ({})
                    const calibration = patternFinderDialog.indexData.density_calibration || ({})
                    const persisted = patternFinderDialog.indexData.density_calibration_persisted === true
                    const density = calibration.enabled
                        ? (persisted ? "LIBRARY CUT-OFFS  LOW ≤ " : "SCOPE PREVIEW ONLY  LOW ≤ ") + calibration.low_upper_nps
                          + " NPS  ·  MEDIUM ≤ " + calibration.medium_upper_nps + " NPS  ·  HIGH ABOVE"
                        : "DENSITY BANDS INACTIVE  ·  " + (calibration.reason || "Not enough distinct density samples.")
                    return summary.chart_files
                        ? (summary.scope_label || "Selected scope") + "  ·  "
                          + Number(summary.logical_song_count || 0).toLocaleString(Qt.locale(), 'f', 0) + " logical track(s)  ·  "
                          + Number(summary.analyzed_files || 0).toLocaleString(Qt.locale(), 'f', 0) + " / " + Number(summary.chart_files || 0).toLocaleString(Qt.locale(), 'f', 0)
                          + " physical files analyzed  ·  " + Number(summary.course_count || 0).toLocaleString(Qt.locale(), 'f', 0) + " courses  ·  " + density
                        : "No saved cross-chart index is loaded yet. Choose a scope and run analysis; cached per-chart JSON will be reused."
                }
                color: hostWindow.textSecondary
                font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                wrapMode: Text.WordWrap
                Layout.maximumHeight: 38
                elide: Text.ElideRight
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Text {
                    Layout.fillWidth: true
                    text: "Focused scans never overwrite the saved library density cut-offs. Closing this window does not cancel a running scan."
                    color: hostWindow.textSecondary
                    font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                    wrapMode: Text.WordWrap
                }
                DnaFlatButton {
                    hostWindow: patternFinderDialog.hostWindow
                    text: "DONE"
                    accent: hostWindow.taikoYellow
                    implicitWidth: 92
                    implicitHeight: 38
                    onClicked: patternFinderDialog.requestClose()
                }
            }
        }
        onClosing: function(closeEvent) {
            if (allowClose) {
                allowClose = false
                return
            }
            if (backend.patternFinderBusy) {
                closeEvent.accepted = false
                if (!patternFinderCloseConfirm.visible)
                    patternFinderCloseConfirm.open()
            }
        }
        onVisibleChanged: if (visible) { chooseDefaultScope(); refreshData() }
        Dialog {
        id: patternFinderCloseConfirm
        modal: true
        title: ""
        anchors.centerIn: parent
        width: Math.min(520, hostWindow.width - 48)
        padding: 18
        background: Rectangle { color: "#080808"; border.color: hostWindow.taikoYellow; border.width: 2; radius: 0 }
        contentItem: ColumnLayout {
            spacing: 12
            Text { text: "ANALYSIS IN PROGRESS"; color: hostWindow.taikoYellow; font.pixelSize: Math.round(19 * hostWindow.baseFontScale); font.bold: true }
            Text {
                Layout.fillWidth: true
                text: "A DNA Explorer scan is still running. Closing this window will not cancel the scan; it will continue in the background and its results will be available when you reopen DNA Explorer."
                color: hostWindow.textMain
                font.pixelSize: Math.round(14 * hostWindow.baseFontScale)
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                DnaFlatButton {
                    hostWindow: patternFinderDialog.hostWindow
                    text: "KEEP OPEN"; accent: hostWindow.blue; onClicked: patternFinderCloseConfirm.close() }
                DnaFlatButton {
                    hostWindow: patternFinderDialog.hostWindow
                    text: "CLOSE WINDOW"; accent: hostWindow.taikoYellow; onClicked: { patternFinderCloseConfirm.close(); patternFinderDialog.allowClose = true; patternFinderDialog.close() } }
            }
        }
    }

    Shortcut {
        sequence: "Escape"
        context: Qt.WindowShortcut
        enabled: !patternFinderCloseConfirm.visible
        onActivated: patternFinderDialog.requestClose()
    }
}
