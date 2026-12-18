import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
// SPRINT8_TAG_FINDER_VERSION = 1
import QtQuick.Dialogs

ApplicationWindow {
    // CHART_DNA_NATIVE_WINDOWS_VERSION = 1
    id: window
    width: 1540
    height: 940
    minimumWidth: 1120
    minimumHeight: 720
    visible: true
    title: "TJAPlaylister"
    color: "#000000"

    // Taiko suite dark palette
    property color panel: "#050505"
    property color panelAlt: "#151515"
    property color surface: "#151515"

    property color line: "#292929"
    property color borderSubtle: "#343434"

    property color textMain: "#EEEEEE"
    property color textBright: "#FFFFFF"
    property color textSecondary: "#A0A0A0"
    property color muted: "#777777"

    property color taikoRed: "#EF451A"
    property color blue: "#40A7FF"
    property color coral: "#EF451A"
    property color taikoYellow: "#E5BC71"
    property real baseFontScale: 1.12
    property real uiZoom: bridge.uiZoom
    property string pendingPlaylistSortKey: "title"

    function listText(values, fallback) {
        if (values === undefined || values === null || values.length === 0)
            return fallback
        return values.join(" · ")
    }

    function escapeRichText(value) {
        return String(value || "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/\"/g, "&quot;")
    }

    function statusWithHighlightedLibraryCount(value) {
        return escapeRichText(value).replace(
            /(Library ready\.\s*)([\d,]+)/i,
            '$1<font color="#40A7FF"><b>$2</b></font>'
        )
    }

    function summaryWithHighlightedTjaCount(value) {
        return escapeRichText(value).replace(
            /^([\d,]+)(?=\s+TJA files\b)/i,
            '<font color="#EF451A"><b>$1</b></font>'
        )
    }

    function categoryDisplayName(value) {
        const name = String(value || "Other")
        return name === "Children & Folk" ? "Kids/Folk" : name
    }

    // Palette is inspired by the in-game category menu. Fills are deliberately
    // deepened from the supplied swatches so pale outlined text remains readable.
    function categoryFillColor(value) {
        switch (categoryDisplayName(value)) {
        case "Pop": return "#216069"
        case "Anime": return "#804768"
        case "Vocaloid": return "#676A78"
        case "Kids/Folk": return "#806000"
        case "Variety": return "#0C631E"
        case "Classical": return "#635F00"
        case "Game Music": return "#275A7E"
        case "Namco Original": return "#803915"
        default: return "#3F464E"
        }
    }

    function categoryBorderColor(value) {
        switch (categoryDisplayName(value)) {
        case "Pop": return "#AAE3EB"
        case "Anime": return "#FFCDEB"
        case "Vocaloid": return "#E8E9F1"
        case "Kids/Folk": return "#FFE38C"
        case "Variety": return "#99E6A7"
        case "Classical": return "#E7E38C"
        case "Game Music": return "#A8D8F2"
        case "Namco Original": return "#FFBF9E"
        default: return "#A5AFB8"
        }
    }

    function categoryOutlineColor(value) {
        switch (categoryDisplayName(value)) {
        case "Pop": return "#081D21"
        case "Anime": return "#24101D"
        case "Vocaloid": return "#171820"
        case "Kids/Folk": return "#241B00"
        case "Variety": return "#041A09"
        case "Classical": return "#1B1A00"
        case "Game Music": return "#091B29"
        case "Namco Original": return "#241006"
        default: return "#11151A"
        }
    }

    function difficultyText(levels) {
        const names = ["EASY", "NORMAL", "HARD", "ONI", "EDIT"]
        const values = String(levels || "").split(",")
        const parts = []
        for (let i = 0; i < values.length && i < names.length; i++) {
            const level = Number(values[i])
            if (Number.isFinite(level) && level >= 0)
                parts.push(names[i] + " " + level)
        }
        return parts.length ? parts.join(" · ") : "No difficulty data"
    }

    Dialog {
        id: bulkSelectWarning
        modal: true
        title: "Select a large number of songs?"
        standardButtons: Dialog.Yes | Dialog.Cancel
        anchors.centerIn: parent
        width: 460
        background: Rectangle { color: "#050505"; border.color: window.taikoRed; border.width: 2; radius: 0 }
        contentItem: ColumnLayout {
            spacing: 9
            Text {
                text: "LARGE SELECTION"
                color: window.taikoRed
                font.pixelSize: Math.round(20 * window.baseFontScale)
                font.bold: true
                font.letterSpacing: 1
            }
            Text {
                Layout.fillWidth: true
                text: "This will select " + bridge.visibleSelectableCount + " visible charts. Large selections can be harder to review. Continue?"
                color: window.textMain
                wrapMode: Text.WordWrap
                font.pixelSize: Math.round(14 * window.baseFontScale)
            }
        }
        onAccepted: bridge.selectVisibleSongs()
    }

    Dialog {
        id: audioChoiceDialog
        modal: true
        title: "Choose audio file"
        standardButtons: Dialog.Cancel
        anchors.centerIn: parent
        width: 500
        height: 380
        contentItem: ListView {
            id: audioCandidatesList
            clip: true
            model: bridge.audioCandidates
            spacing: 2
            delegate: ItemDelegate {
                width: audioCandidatesList.width
                height: 42
                text: modelData
                onClicked: {
                    bridge.openAudioCandidate(index)
                    audioChoiceDialog.close()
                }
                background: Rectangle { color: highlighted ? "#151515" : "#151515"; border.color: window.line; border.width: 1 }
                contentItem: Text {
                    text: modelData
                    color: window.textMain
                    font.pixelSize: Math.round(13 * window.baseFontScale)
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideMiddle
                }
            }
        }
    }


    // SPRINT6_PATTERN_SCOPE_VERSION = 1
    // CHART_DNA_UI_REDESIGN_VERSION = 1
    PatternFinderWindow {
        id: patternFinderDialog
        backend: bridge
        hostWindow: window
        playlistCount: playlistList.count
    }

    Dialog {
        id: tagFinderDialog
        modal: true
        title: "CHART DNA TAG FINDER"
        anchors.centerIn: parent
        width: Math.min(1080, window.width - 36)
        height: Math.min(700, window.height - 64)
        padding: 8
        property var indexData: ({})
        property var selectedTagKeys: []
        property var selectedMatchPaths: []
        property int scopeIndex: 0
        property int matchModeIndex: 0

        function scopeCode() {
            return ["playlist_selected", "playlist_all", "catalog_selected", "library"][scopeIndex] || "playlist_selected"
        }

        function chooseDefaultScope() {
            if (bridge.playlistSelectedCount > 0)
                scopeIndex = 0
            else if (playlistList.count > 0)
                scopeIndex = 1
            else if (bridge.selectedCount > 0)
                scopeIndex = 2
            else
                scopeIndex = 0
        }

        function scopeHasTracks() {
            if (scopeIndex === 0) return bridge.playlistSelectedCount > 0
            if (scopeIndex === 1) return playlistList.count > 0
            if (scopeIndex === 2) return bridge.selectedCount > 0
            return bridge.songCount > 0
        }

        function tagKey(item) {
            return String(item.group || "Other") + "|" + String(item.label || "")
        }

        function refreshData() {
            try {
                indexData = JSON.parse(bridge.patternFinderJson || "{}")
            } catch (error) {
                indexData = ({})
            }
            const available = indexData.tag_catalog || []
            const valid = []
            for (let i = 0; i < selectedTagKeys.length; i++) {
                if (available.some(function(item) { return tagKey(item) === selectedTagKeys[i] }))
                    valid.push(selectedTagKeys[i])
            }
            selectedTagKeys = valid
        }

        function visibleTags() {
            const rows = indexData.tag_catalog || []
            const query = tagSearchField.text.trim().toUpperCase()
            const group = tagGroupCombo.currentIndex > 0 ? tagGroupCombo.currentText : ""
            return rows.filter(function(item) {
                const groupMatches = !group || String(item.group || "").toUpperCase() === group
                const textMatches = !query || (String(item.label || "").toUpperCase().indexOf(query) >= 0
                    || String(item.group || "").toUpperCase().indexOf(query) >= 0)
                return groupMatches && textMatches
            })
        }

        function toggleTag(key) {
            const next = selectedTagKeys.slice(0)
            const index = next.indexOf(key)
            if (index >= 0)
                next.splice(index, 1)
            else
                next.push(key)
            selectedTagKeys = next
            selectedMatchPaths = []
        }

        function clearTags() {
            selectedTagKeys = []
            selectedMatchPaths = []
        }

        function tagIsSelected(item) {
            return selectedTagKeys.indexOf(tagKey(item)) >= 0
        }

        function matchingRows() {
            if (!selectedTagKeys.length)
                return []
            const rows = indexData.tag_matches || []
            return rows.filter(function(row) {
                const rowKeys = (row.tags || []).map(function(item) { return tagKey(item) })
                let hits = 0
                for (let i = 0; i < selectedTagKeys.length; i++) {
                    if (rowKeys.indexOf(selectedTagKeys[i]) >= 0)
                        hits++
                }
                return matchModeIndex === 0 ? hits > 0 : hits === selectedTagKeys.length
            })
        }

        function matchingTagsForRow(row) {
            const tags = row.tags || []
            return tags.filter(function(item) { return selectedTagKeys.indexOf(tagKey(item)) >= 0 })
        }

        function reasonsForRow(row) {
            return matchingTagsForRow(row).map(function(item) {
                return item.label + ": " + item.reason + "  Evidence: " + JSON.stringify(item.evidence || ({}))
            }).join("\n")
        }

        function visibleMatchPaths() {
            const rows = matchingRows()
            const paths = []
            for (let i = 0; i < rows.length; i++) {
                const path = String(rows[i].source_path || "")
                if (path && paths.indexOf(path) < 0)
                    paths.push(path)
            }
            return paths
        }

        function toggleMatch(path) {
            const value = String(path || "")
            if (!value)
                return
            const next = selectedMatchPaths.slice(0)
            const index = next.indexOf(value)
            if (index >= 0)
                next.splice(index, 1)
            else
                next.push(value)
            selectedMatchPaths = next
        }

        function selectAllMatches() {
            selectedMatchPaths = visibleMatchPaths()
        }

        function clearMatchSelection() {
            selectedMatchPaths = []
        }

        background: Rectangle { color: "#050505"; border.color: window.blue; border.width: 1; radius: 0 }
        contentItem: ScrollView {
            id: tagFinderScroll
            anchors.fill: parent
            clip: true
            contentWidth: availableWidth
            ScrollBar.vertical.policy: ScrollBar.AsNeeded
            ColumnLayout {
                width: tagFinderScroll.availableWidth
                spacing: 9
                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        Layout.fillWidth: true
                        text: "CHART DNA / TAG FINDER"
                        color: window.blue
                        font.pixelSize: 14
                        font.bold: true
                        font.letterSpacing: 1
                    }
                    FlatButton {
                        text: bridge.patternFinderBusy ? "ANALYZING…" : (tagFinderDialog.scopeIndex === 3 ? "ANALYZE FULL LIBRARY" : "RUN FOCUSED ANALYSIS")
                        accent: window.blue
                        enabled: !bridge.patternFinderBusy && !bridge.chartAnalysisBusy && !bridge.isBusy && tagFinderDialog.scopeHasTracks()
                        ToolTip.text: "Reuse cached CHART DNA results and build the tag index for the selected scope."
                        onClicked: {
                            tagFinderDialog.clearMatchSelection()
                            bridge.runPatternFinder(tagFinderDialog.scopeCode())
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Text { text: "SCAN SCOPE"; color: window.blue; font.bold: true; font.pixelSize: 10 }
                    ComboBox {
                        Layout.fillWidth: true
                        model: [
                            "SELECTED PLAYLIST TRACKS · " + bridge.playlistSelectedCount,
                            "CURRENT PLAYLIST · " + playlistList.count,
                            "SELECTED CATALOG TRACKS · " + bridge.selectedCount,
                            "ENTIRE LIBRARY · " + bridge.songCount
                        ]
                        currentIndex: tagFinderDialog.scopeIndex
                        enabled: !bridge.patternFinderBusy
                        onActivated: function(index) {
                            tagFinderDialog.scopeIndex = index
                            tagFinderDialog.clearMatchSelection()
                        }
                    }
                    Text {
                        text: tagFinderDialog.scopeIndex === 3 ? "Full scan" : "Focused scan"
                        color: tagFinderDialog.scopeIndex === 3 ? window.taikoRed : window.blue
                        font.pixelSize: 9
                        font.bold: true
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
                        color: window.blue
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
                        id: tagGroupCombo
                        Layout.preferredWidth: 170
                        model: ["ALL GROUPS", "RHYTHM", "STREAMS", "DENSITY", "NOTES", "MECHANICS"]
                    }
                    TextField {
                        id: tagSearchField
                        Layout.fillWidth: true
                        placeholderText: "Filter tag names or groups…"
                        color: window.textMain
                        selectionColor: window.taikoRed
                        selectedTextColor: "#FFFFFF"
                        font.pixelSize: 11
                        padding: 8
                        background: Rectangle { color: "#101010"; border.color: window.line; border.width: 1 }
                    }
                    ComboBox {
                        id: tagMatchModeCombo
                        Layout.preferredWidth: 180
                        model: ["ANY SELECTED TAG", "ALL SELECTED TAGS"]
                        currentIndex: tagFinderDialog.matchModeIndex
                        onActivated: function(index) {
                            tagFinderDialog.matchModeIndex = index
                            tagFinderDialog.clearMatchSelection()
                        }
                    }
                    FlatButton {
                        text: "CLEAR TAGS"
                        accent: window.line
                        quiet: true
                        enabled: tagFinderDialog.selectedTagKeys.length > 0
                        onClicked: tagFinderDialog.clearTags()
                    }
                }
                Text {
                    Layout.fillWidth: true
                    text: tagFinderDialog.matchModeIndex === 0
                        ? "ANY: a course/branch match qualifies when it has at least one selected tag."
                        : "ALL: every selected tag must occur together on the same course/branch path."
                    color: window.muted
                    font.pixelSize: 9
                    wrapMode: Text.WordWrap
                }
                RowLayout {
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(390, Math.max(250, window.height * 0.45))
                    Layout.minimumHeight: 250
                    spacing: 10
                    Rectangle {
                        Layout.preferredWidth: 300
                        Layout.minimumWidth: 245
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
                                Text { Layout.fillWidth: true; text: "AVAILABLE TAGS"; color: window.blue; font.bold: true; font.pixelSize: 10 }
                                Text { text: tagFinderDialog.selectedTagKeys.length + " SELECTED"; color: window.muted; font.pixelSize: 9 }
                            }
                            ListView {
                                id: tagFinderList
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true
                                spacing: 3
                                model: tagFinderDialog.visibleTags()
                                delegate: Rectangle {
                                    width: tagFinderList.width
                                    height: 42
                                    color: tagFinderDialog.tagIsSelected(modelData) ? "#17202a" : "#141414"
                                    border.color: tagFinderDialog.tagIsSelected(modelData) ? window.blue : window.line
                                    border.width: 1
                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.leftMargin: 8
                                        anchors.rightMargin: 7
                                        spacing: 5
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 1
                                            Text { text: modelData.label; color: window.textMain; font.bold: true; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true }
                                            Text { text: String(modelData.group || "OTHER").toUpperCase(); color: window.muted; font.pixelSize: 8 }
                                        }
                                        Column {
                                            spacing: 1
                                            Text { text: Number(modelData.chart_count || 0).toLocaleString(Qt.locale(), 'f', 0) + " charts"; color: window.blue; font.pixelSize: 9; horizontalAlignment: Text.AlignRight }
                                            Text { text: Number(modelData.match_count || 0).toLocaleString(Qt.locale(), 'f', 0) + " matches"; color: window.muted; font.pixelSize: 8; horizontalAlignment: Text.AlignRight }
                                        }
                                    }
                                    TapHandler { acceptedButtons: Qt.LeftButton; onTapped: tagFinderDialog.toggleTag(tagFinderDialog.tagKey(modelData)) }
                                }
                            }
                            Text {
                                Layout.fillWidth: true
                                visible: tagFinderDialog.visibleTags().length === 0
                                text: bridge.patternFinderBusy ? "Building the tag index…" : "No tags match this filter. Run analysis for the selected scope."
                                color: window.muted
                                font.pixelSize: 9
                                wrapMode: Text.WordWrap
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
                            anchors.margins: 8
                            spacing: 6
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    Layout.fillWidth: true
                                    text: "MATCHING COURSE / BRANCH PATHS · " + tagFinderDialog.matchingRows().length
                                    color: window.blue
                                    font.bold: true
                                    font.pixelSize: 10
                                }
                                FlatButton {
                                    text: "SELECT ALL"
                                    accent: window.blue
                                    quiet: true
                                    enabled: tagFinderDialog.visibleMatchPaths().length > 0
                                    onClicked: tagFinderDialog.selectAllMatches()
                                }
                                FlatButton {
                                    text: "CLEAR"
                                    accent: window.line
                                    quiet: true
                                    enabled: tagFinderDialog.selectedMatchPaths.length > 0
                                    onClicked: tagFinderDialog.clearMatchSelection()
                                }
                                FlatButton {
                                    text: "ADD " + tagFinderDialog.selectedMatchPaths.length + " TO PLAYLIST"
                                    accent: window.taikoYellow
                                    enabled: tagFinderDialog.selectedMatchPaths.length > 0
                                             && !bridge.patternFinderBusy && !bridge.chartAnalysisBusy && !bridge.isBusy
                                    onClicked: {
                                        const completed = bridge.addPatternFinderMatches(JSON.stringify(tagFinderDialog.selectedMatchPaths))
                                        if (completed)
                                            tagFinderDialog.clearMatchSelection()
                                    }
                                }
                            }
                            ListView {
                                id: tagMatchesList
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true
                                spacing: 5
                                model: tagFinderDialog.matchingRows()
                                delegate: Rectangle {
                                    width: tagMatchesList.width
                                    height: tagMatchColumn.implicitHeight + 16
                                    color: tagFinderDialog.selectedMatchPaths.indexOf(String(modelData.source_path || "")) >= 0 ? "#17202a" : "#151515"
                                    border.color: tagFinderDialog.selectedMatchPaths.indexOf(String(modelData.source_path || "")) >= 0 ? window.blue : window.line
                                    border.width: 1
                                    ColumnLayout {
                                        id: tagMatchColumn
                                        anchors.fill: parent
                                        anchors.margins: 8
                                        spacing: 3
                                        RowLayout {
                                            Layout.fillWidth: true
                                            Text {
                                                Layout.fillWidth: true
                                                text: String(modelData.title || modelData.source_path) + (modelData.artist ? "  ·  " + modelData.artist : "")
                                                color: window.textBright
                                                font.bold: true
                                                font.pixelSize: 11
                                                elide: Text.ElideRight
                                            }
                                            FlatButton {
                                                text: tagFinderDialog.selectedMatchPaths.indexOf(String(modelData.source_path || "")) >= 0 ? "SELECTED" : "SELECT"
                                                accent: window.blue
                                                quiet: true
                                                onClicked: tagFinderDialog.toggleMatch(modelData.source_path)
                                            }
                                            FlatButton {
                                                text: "OPEN FOLDER"
                                                accent: window.line
                                                quiet: true
                                                onClicked: bridge.openPatternChartFolder(modelData.source_path)
                                            }
                                        }
                                        Text {
                                            Layout.fillWidth: true
                                            text: String(modelData.course || "Unknown")
                                                  + (modelData.level === null || modelData.level === undefined ? "" : "  LV " + modelData.level)
                                                  + "  ·  " + String(modelData.scope || "")
                                            color: window.textSecondary
                                            font.pixelSize: 9
                                            wrapMode: Text.WordWrap
                                        }
                                        Text {
                                            Layout.fillWidth: true
                                            text: String(modelData.source_path || "")
                                            color: window.muted
                                            font.pixelSize: 8
                                            wrapMode: Text.WrapAnywhere
                                        }
                                        Text {
                                            Layout.fillWidth: true
                                            text: tagFinderDialog.reasonsForRow(modelData)
                                            color: window.textSecondary
                                            font.pixelSize: 9
                                            wrapMode: Text.WordWrap
                                        }
                                    }
                                }
                            }
                            Text {
                                Layout.fillWidth: true
                                visible: tagFinderDialog.matchingRows().length === 0
                                text: tagFinderDialog.selectedTagKeys.length
                                    ? "No course/branch paths satisfy the selected tag combination."
                                    : "Select one or more tags to see matching charts."
                                color: window.muted
                                font.pixelSize: 9
                                wrapMode: Text.WordWrap
                            }
                        }
                    }
                }
                Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: window.line }
                Text {
                    Layout.fillWidth: true
                    text: {
                        const summary = tagFinderDialog.indexData.summary || ({})
                        return (summary.scope_label || "No analysis loaded") + " · "
                            + Number(summary.tag_count || 0).toLocaleString(Qt.locale(), 'f', 0) + " tag(s) · "
                            + Number(summary.tag_match_count || 0).toLocaleString(Qt.locale(), 'f', 0) + " course/branch match(es) · "
                            + tagFinderDialog.visibleMatchPaths().length.toLocaleString(Qt.locale(), 'f', 0) + " unique physical chart(s) currently match."
                    }
                    color: window.muted
                    font.pixelSize: 9
                    wrapMode: Text.WordWrap
                }
                Text {
                    Layout.fillWidth: true
                    text: "Tag explanations and evidence come from the existing CHART DNA classifier. Playlist additions collapse physical duplicates and repeated branch/course matches."
                    color: window.muted
                    font.pixelSize: 9
                    wrapMode: Text.WordWrap
                }
            }
        }
        onOpened: { chooseDefaultScope(); refreshData() }
    }

    Connections {
        target: bridge
        function onPatternFinderChanged() {
            if (tagFinderDialog.visible && !bridge.patternFinderBusy && bridge.patternFinderJson !== "{}") {
                tagFinderDialog.refreshData()
                tagFinderDialog.clearMatchSelection()
            }
        }
    }

    // CHART_DNA_SINGLE_SONG_UI_REDESIGN_VERSION = 1
    ChartDnaWindow {
        id: chartAnalysisDialog
        backend: bridge
        hostWindow: window
    }



    FileDialog {
        id: batchTextFileDialog
        title: "Open a plain-text song list"
        fileMode: FileDialog.OpenFile
        nameFilters: ["Text files (*.txt)", "All files (*)"]
        onAccepted: bridge.loadBatchImportFile(selectedFile.toLocalFile())
    }

    Dialog {
        id: batchSelectionWarning
        modal: true
        title: "Uncheck current selections?"
        standardButtons: Dialog.Yes | Dialog.Cancel
        anchors.centerIn: parent
        width: Math.min(500, window.width - 40)
        background: Rectangle { color: "#050505"; border.color: window.taikoRed; border.width: 2; radius: 0 }
        contentItem: ColumnLayout {
            spacing: 9
            Text {
                text: "EXISTING SELECTIONS WILL BE CLEARED"
                color: window.coral
                font.pixelSize: Math.round(16 * window.baseFontScale)
                font.bold: true
                font.letterSpacing: 1
            }
            Text {
                Layout.fillWidth: true
                text: "You currently have " + bridge.selectedCount + " song(s) checked in the catalog. Running a batch import will uncheck those selections. Continue?"
                color: window.textMain
                wrapMode: Text.WordWrap
                font.pixelSize: Math.round(13 * window.baseFontScale)
            }
        }
        onAccepted: {
            if (bridge.analyzeBatchImport(batchPasteArea.text))
                batchInputDialog.close()
        }
    }

    Dialog {
        id: batchInputDialog
        modal: true
        title: "BATCH ADD SONGS"
        anchors.centerIn: parent
        width: Math.min(820, window.width - 48)
        height: Math.min(680, window.height - 48)
        contentItem: ColumnLayout {
            spacing: 10
            Text {
                Layout.fillWidth: true
                text: "Paste a song list in plain text or common Markdown formats. Numbered, bulleted, indented, artist/title lists and simple tables are supported."
                color: window.textMain
                wrapMode: Text.WordWrap
                font.pixelSize: Math.round(13 * window.baseFontScale)
            }
            RowLayout {
                Layout.fillWidth: true
                FlatButton {
                    text: "OPEN .TXT"
                    accent: window.blue
                    onClicked: batchTextFileDialog.open()
                }
                Text {
                    Layout.fillWidth: true
                    text: "Common bullets, numbering, quotes, Markdown emphasis and list annotations are cleaned automatically."
                    color: window.muted
                    font.pixelSize: Math.round(10 * window.baseFontScale)
                }
            }
            Rectangle {
                id: batchDropSurface
                Layout.fillWidth: true
                Layout.fillHeight: true
                color: "#151515"
                border.color: window.blue
                border.width: 1
                ScrollView {
                    id: batchInputScroll
                    anchors.fill: parent
                    anchors.margins: 8
                    clip: true
                    TextArea {
                        id: batchPasteArea
                        width: batchInputScroll.availableWidth
                        color: window.textMain
                        selectedTextColor: "#050607"
                        selectionColor: window.blue
                        placeholderText: "Paste song titles here — one title per line…"
                        font.pixelSize: Math.round(12 * window.baseFontScale)
                        wrapMode: TextEdit.Wrap
                        selectByMouse: true
                        background: Rectangle { color: "transparent" }
                    }
                }
                DropArea {
                    anchors.fill: parent
                    keys: ["text/uri-list"]
                    onDropped: function(drop) {
                        if (drop.hasUrls && drop.urls.length > 0) {
                            bridge.loadBatchImportFile(drop.urls[0].toLocalFile())
                            drop.acceptProposedAction()
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                FlatButton {
                    text: "CANCEL"
                    accent: window.line
                    quiet: true
                    onClicked: batchInputDialog.close()
                }
                Item { Layout.fillWidth: true }
                FlatButton {
                    text: bridge.isBusy ? "MATCHING…" : "MATCH TITLES"
                    accent: window.taikoRed
                    enabled: !bridge.isBusy
                    onClicked: {
                        if (bridge.selectedCount > 0)
                            batchSelectionWarning.open()
                        else if (bridge.analyzeBatchImport(batchPasteArea.text))
                            batchInputDialog.close()
                    }
                }
            }
        }
    }

    Dialog {
        id: batchReviewDialog
        modal: true
        title: "REVIEW BATCH MATCHES"
        anchors.centerIn: parent
        width: Math.min(900, window.width - 44)
        height: Math.min(760, window.height - 44)
        contentItem: ColumnLayout {
            spacing: 8
            Text {
                Layout.fillWidth: true
                text: bridge.batchImportSummary
                color: window.textMain
                wrapMode: Text.WordWrap
                font.pixelSize: Math.round(12 * window.baseFontScale)
            }
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                color: "#151515"
                border.color: window.line
                border.width: 1
                ListView {
                    id: batchReviewList
                    anchors.fill: parent
                    anchors.margins: 5
                    clip: true
                    spacing: 2
                    model: batchReviewModel
                    maximumFlickVelocity: 14000
                    flickDeceleration: 18000
                    ScrollBar.vertical: ScrollBar {
                        width: 7
                        policy: ScrollBar.AsNeeded
                        background: Rectangle { color: "#000000" }
                        contentItem: Rectangle {
                            implicitWidth: 5
                            color: parent.pressed ? "#EF451A" : parent.hovered ? "#777777" : "#343434"
                        }
                    }
                    WheelHandler {
                        target: null
                        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                        onWheel: (event) => {
                            var delta = event.pixelDelta.y !== 0 ? event.pixelDelta.y * 2.8 : event.angleDelta.y * 3.5
                            var minimumY = batchReviewList.originY
                            var maximumY = Math.max(minimumY, minimumY + batchReviewList.contentHeight - batchReviewList.height)
                            batchReviewList.contentY = Math.max(minimumY, Math.min(maximumY, batchReviewList.contentY - delta))
                            event.accepted = true
                        }
                    }
                    delegate: Item {
                        width: batchReviewList.width
                        height: model.kind === "header" ? 34 : model.kind === "message" ? 30 : 102
                        Rectangle {
                            anchors.fill: parent
                            visible: model.kind === "header"
                            color: "#151515"
                            border.color: window.line
                            border.width: 1
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 9
                                anchors.rightMargin: 9
                                Text {
                                    Layout.fillWidth: true
                                    text: model.query
                                    color: window.textMain
                                    font.pixelSize: Math.round(11 * window.baseFontScale)
                                    font.bold: true
                                    elide: Text.ElideRight
                                }
                                Text {
                                    text: model.status
                                    color: model.status.indexOf("EXACT") === 0 ? window.blue :
                                           model.status.indexOf("NOT FOUND") === 0 ? window.coral : window.taikoYellow
                                    font.pixelSize: Math.round(9 * window.baseFontScale)
                                    font.bold: true
                                }
                            }
                        }
                        Text {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.leftMargin: 12
                            visible: model.kind === "message"
                            text: model.message
                            color: window.muted
                            font.pixelSize: Math.round(10 * window.baseFontScale)
                        }
                        Rectangle {
                            anchors.fill: parent
                            visible: model.kind === "candidate"
                            color: index % 2 ? "#101010" : "#151515"
                            border.color: model.selected ? window.blue : "#343434"
                            border.width: model.selected ? 1 : 0
                            RowLayout {
                                anchors.fill: parent
                                anchors.margins: 7
                                spacing: 8
                                CheckBox {
                                    Layout.preferredWidth: 34
                                    checked: model.selected
                                    enabled: model.selectable
                                    onToggled: bridge.setBatchCandidateSelected(index, checked)
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Text {
                                        Layout.fillWidth: true
                                        text: model.title + (model.duplicate_count > 1 ? "  ·  " + model.duplicate_count + " identical copies" : "")
                                        color: window.textMain
                                        font.pixelSize: Math.round(12 * window.baseFontScale)
                                        font.bold: true
                                        elide: Text.ElideRight
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        text: model.tja_title.length ? "TJA TITLE  " + model.tja_title : ""
                                        color: "#A0A0A0"
                                        font.pixelSize: Math.round(9 * window.baseFontScale)
                                        elide: Text.ElideRight
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        text: model.subtitle.length ? model.subtitle : "(no subtitle)"
                                        color: window.muted
                                        font.pixelSize: Math.round(10 * window.baseFontScale)
                                        elide: Text.ElideRight
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        text: "FOLDER  " + model.folder + "    FILE  " + model.file_details
                                        color: "#777777"
                                        font.pixelSize: Math.round(9 * window.baseFontScale)
                                        elide: Text.ElideMiddle
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        visible: model.comment.length > 0 || model.category.length > 0 || model.genre.length > 0
                                        text: [model.comment, model.category, model.genre].filter(function(value) { return value.length > 0 }).join("  ·  ")
                                        color: "#777777"
                                        font.pixelSize: Math.round(9 * window.baseFontScale)
                                        elide: Text.ElideRight
                                    }
                                }
                                ColumnLayout {
                                    Layout.preferredWidth: 116
                                    spacing: 3
                                    Text {
                                        Layout.fillWidth: true
                                        text: model.match_label
                                        color: model.match_label.indexOf("Exact") === 0 ? window.blue : window.taikoYellow
                                        font.pixelSize: Math.round(9 * window.baseFontScale)
                                        font.bold: true
                                        wrapMode: Text.WordWrap
                                        horizontalAlignment: Text.AlignRight
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        text: !model.selectable ? "NO PLAYLIST HASH" : model.match_score + "% MATCH"
                                        color: !model.selectable ? window.coral : window.muted
                                        font.pixelSize: Math.round(8 * window.baseFontScale)
                                        horizontalAlignment: Text.AlignRight
                                    }
                                }
                                SongActionButton {
                                    glyph: "📂"
                                    accent: window.taikoYellow
                                    enabled: model.identity.length > 0
                                    ToolTip.text: "Open the folder containing this TJA chart"
                                    onClicked: bridge.openSongFolder(model.identity)
                                }
                            }
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                FlatButton {
                    text: "BACK"
                    accent: window.line
                    quiet: true
                    onClicked: batchReviewDialog.close()
                }
                Item { Layout.fillWidth: true }
                Text {
                    text: bridge.batchAutoMatchCount > 0
                          ? (bridge.batchSelectedCount + " REVIEW SELECTED  ·  " + bridge.batchAutoMatchCount + " EXACT QUEUED")
                          : (bridge.batchSelectedCount + " SELECTED")
                    color: window.blue
                    font.pixelSize: Math.round(10 * window.baseFontScale)
                    font.bold: true
                }
                FlatButton {
                    text: "POPULATE BROWSER  →"
                    accent: window.taikoRed
                    onClicked: bridge.applyBatchImportSelections()
                }
            }
        }
    }

    Shortcut { sequence: "Ctrl+="; onActivated: bridge.setUiZoom(bridge.uiZoom + 0.1) }
    Shortcut { sequence: "Ctrl+-"; onActivated: bridge.setUiZoom(bridge.uiZoom - 0.1) }
    Shortcut { sequence: "Ctrl+0"; onActivated: bridge.setUiZoom(1.0) }

    Timer {
        id: searchDebounce
        interval: 180
        repeat: false
        onTriggered: bridge.setSearch(searchField.text)
    }

    FolderDialog {
        id: songsFolderDialog
        title: "Choose your YataiDON Songs folder"
        onAccepted: bridge.chooseSongsRoot(selectedFolder.toLocalFile())
    }

    Dialog {
        id: deleteDialog
        modal: true
        title: "Delete playlist?"
        standardButtons: Dialog.Yes | Dialog.Cancel
        anchors.centerIn: parent
        width: 420
        contentItem: Item {
            implicitHeight: 72
            Text {
                anchors.fill: parent
                anchors.margins: 16
                text: "This removes the playlist's box.def and song_list.txt. Unrelated files in the folder are preserved."
                color: window.textMain
                wrapMode: Text.WordWrap
            }
        }
        onAccepted: bridge.deletePlaylist()
    }

    Dialog {
        id: unloadAllDialog
        modal: true
        title: "Unload all playlist tracks?"
        standardButtons: Dialog.Yes | Dialog.Cancel
        anchors.centerIn: parent
        width: 440
        contentItem: Item {
            implicitHeight: 82
            Text {
                anchors.fill: parent
                anchors.margins: 16
                text: "This removes every track from the current playlist draft. The playlist name and description stay intact. Nothing is deleted from disk until you choose SAVE PLAYLIST."
                color: window.textMain
                wrapMode: Text.WordWrap
                font.pixelSize: Math.round(13 * window.baseFontScale)
            }
        }
        onAccepted: bridge.unloadAllPlaylistSongs()
    }

    Dialog {
        id: playlistSortWarning
        modal: true
        title: "Replace the current playlist order?"
        standardButtons: Dialog.Yes | Dialog.Cancel
        anchors.centerIn: parent
        width: Math.min(520, window.width - 40)
        background: Rectangle { color: "#050505"; border.color: window.taikoRed; border.width: 2; radius: 0 }
        contentItem: ColumnLayout {
            spacing: 9
            Text {
                text: "LARGE PLAYLIST REORDER"
                color: window.coral
                font.pixelSize: Math.round(18 * window.baseFontScale)
                font.bold: true
                font.letterSpacing: 1
            }
            Text {
                Layout.fillWidth: true
                text: "This will replace the current drag order of " + playlistList.count + " tracks with the selected arrangement. You can still drag tracks or use the arrows afterward. Nothing is saved until you choose SAVE PLAYLIST. Continue?"
                color: window.textMain
                wrapMode: Text.WordWrap
                font.pixelSize: Math.round(14 * window.baseFontScale)
            }
        }
        onAccepted: bridge.arrangePlaylist(window.pendingPlaylistSortKey)
        onRejected: playlistArrangeCombo.currentIndex = bridge.playlistArrangeIndex
    }

    Dialog {
        id: bulkUnloadWarning
        modal: true
        title: "Unload a large playlist?"
        standardButtons: Dialog.Yes | Dialog.Cancel
        anchors.centerIn: parent
        width: Math.min(520, window.width - 40)
        background: Rectangle { color: "#050505"; border.color: window.taikoRed; border.width: 2; radius: 0 }
        contentItem: ColumnLayout {
            spacing: 9
            Text {
                text: "BULK UNLOAD WARNING"
                color: window.coral
                font.pixelSize: Math.round(18 * window.baseFontScale)
                font.bold: true
                font.letterSpacing: 1
            }
            Text {
                Layout.fillWidth: true
                text: "You are about to remove all " + playlistList.count + " tracks from this playlist draft. The original TJA files and audio remain untouched, but this playlist will be empty when saved. Continue?"
                color: window.textMain
                wrapMode: Text.WordWrap
                font.pixelSize: Math.round(14 * window.baseFontScale)
            }
        }
        onAccepted: bridge.unloadAllPlaylistSongs()
    }

    // High-visibility modal for actions that are blocked or cannot complete.
    // Ordinary progress and success messages remain in the footer.
    Dialog {
        id: restrictionWarning
        modal: true
        title: "TJAPlaylister — Action required"
        anchors.centerIn: parent
        width: Math.min(590, window.width - 40)
        padding: 0
        closePolicy: Popup.CloseOnEscape
        property string warningHeading: "ACTION BLOCKED"
        property string warningMessage: "This action can't be completed."

        background: Rectangle {
            color: "#050505"
            border.color: window.taikoRed
            border.width: 2
            radius: 0
        }

        contentItem: ColumnLayout {
            id: restrictionWarningContent
            spacing: 0

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 8
                color: window.taikoRed
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.margins: 22
                spacing: 18

                Rectangle {
                    Layout.preferredWidth: 62
                    Layout.preferredHeight: 62
                    color: window.taikoRed
                    border.color: "#FF8A6D"
                    border.width: 1
                    Text {
                        anchors.centerIn: parent
                        text: "!"
                        color: "#050505"
                        font.pixelSize: 48
                        font.bold: true
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 7

                    Text {
                        text: "ACTION BLOCKED"
                        color: window.taikoRed
                        font.pixelSize: Math.round(12 * window.baseFontScale)
                        font.bold: true
                        font.letterSpacing: 1.8
                    }
                    Text {
                        Layout.fillWidth: true
                        text: restrictionWarning.warningHeading
                        color: "#FFFFFF"
                        font.pixelSize: Math.round(23 * window.baseFontScale)
                        font.bold: true
                        wrapMode: Text.WordWrap
                    }
                    Text {
                        Layout.fillWidth: true
                        text: restrictionWarning.warningMessage
                        color: window.textMain
                        font.pixelSize: Math.round(14 * window.baseFontScale)
                        wrapMode: Text.WordWrap
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: "#292929"
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.margins: 14
                Item { Layout.fillWidth: true }
                Button {
                    text: "UNDERSTOOD"
                    implicitWidth: 142
                    implicitHeight: 38
                    onClicked: restrictionWarning.close()
                    contentItem: Text {
                        text: parent.text
                        color: "#090a0c"
                        font.pixelSize: Math.round(12 * window.baseFontScale)
                        font.bold: true
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    background: Rectangle {
                        color: parent.down ? "#C93616" : parent.hovered ? "#FF704B" : window.taikoRed
                        border.color: "#FF8A6D"
                        border.width: 1
                    }
                }
            }
        }
        height: restrictionWarningContent.implicitHeight
    }

    component FlatButton: Button {
        id: control
        property color accent: window.blue
        property bool quiet: false
        implicitHeight: 34
        padding: 10
        hoverEnabled: true
        contentItem: Text {
            text: control.text
            color: control.enabled ? (control.quiet ? window.muted : window.textMain) : "#777777"
            font.pixelSize: Math.round(12 * window.baseFontScale)
            font.bold: true
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
        background: Rectangle {
            color: control.down ? "#292929" : control.hovered ? "#202020" : "#151515"
            border.color: control.enabled ? control.accent : "#343434"
            border.width: 1
            radius: 0
        }
        ToolTip.visible: hovered && ToolTip.text.length > 0
        ToolTip.delay: 450
    }

    // Shared icon button for folder/play actions. Explicit size and zero padding
    // keep Unicode glyphs visible in the narrow playlist rows.
    component SongActionButton: Button {
        id: actionControl
        property string glyph: ""
        property color accent: window.blue
        property bool compactText: false
        implicitWidth: compactText ? 40 : 34
        implicitHeight: 32
        padding: 0
        hoverEnabled: true
        contentItem: Text {
            text: actionControl.glyph
            color: actionControl.enabled ? window.textMain : "#777777"
            font.family: actionControl.compactText ? "Segoe UI" : "Segoe UI Emoji"
            font.pixelSize: Math.round((actionControl.compactText ? 9 : 16) * window.baseFontScale)
            font.bold: actionControl.compactText
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            color: actionControl.down ? "#292929" : actionControl.hovered ? "#202020" : "#151515"
            border.color: actionControl.enabled ? actionControl.accent : "#343434"
            border.width: 1
            radius: 0
        }
        ToolTip.visible: hovered && ToolTip.text.length > 0
        ToolTip.delay: 450
    }

    component DarkField: TextField {
        implicitHeight: 38
        color: window.textMain
        selectedTextColor: "#050607"
        selectionColor: window.taikoRed
        placeholderTextColor: "#777777"
        font.pixelSize: Math.round(13 * window.baseFontScale)
        leftPadding: 12
        rightPadding: 10
        background: Rectangle {
            color: "#151515"
            border.color: parent.activeFocus ? window.taikoRed : window.line
            border.width: 1
            radius: 0
        }
    }

    component DarkCombo: ComboBox {
        id: combo
        implicitHeight: 36
        font.pixelSize: Math.round(12 * window.baseFontScale)
        palette.text: window.textMain
        contentItem: Text {
            leftPadding: 10
            rightPadding: 22
            text: parent.displayText
            color: window.textMain
            font: parent.font
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
        indicator: Text {
            text: "⌄"
            color: window.muted
            font.pixelSize: Math.round(16 * window.baseFontScale)
            anchors.right: parent.right
            anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter
        }
        background: Rectangle {
            color: "#151515"
            border.color: parent.activeFocus ? window.blue : window.line
            border.width: 1
            radius: 0
        }
        delegate: ItemDelegate {
            width: combo.width
            contentItem: Text {
                text: modelData
                color: window.textMain
                font.pixelSize: Math.round(12 * window.baseFontScale)
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
            }
            background: Rectangle { color: highlighted ? "#202020" : "#151515" }
        }
        popup: Popup {
            y: combo.height
            width: combo.width
            padding: 1
            contentItem: ListView {
                clip: true
                implicitHeight: Math.min(contentHeight, 360)
                model: combo.delegateModel
                currentIndex: combo.highlightedIndex
                ScrollIndicator.vertical: ScrollIndicator { }
            }
            background: Rectangle { color: "#151515"; border.color: window.line; border.width: 1; radius: 0 }
        }
    }

    Item {
        id: zoomCanvas
        width: parent.width / window.uiZoom
        height: parent.height / window.uiZoom
        anchors.centerIn: parent
        scale: window.uiZoom

        Rectangle {
            anchors.fill: parent
            color: window.color
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 14
            spacing: 10

            // Top application bar
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 66
                color: window.panel
                border.color: window.line
                border.width: 1
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    anchors.rightMargin: 14
                    spacing: 12
                    Image {
                        source: Qt.resolvedUrl("../icon.png")
                        Layout.preferredWidth: 46
                        Layout.preferredHeight: 46
                        Layout.alignment: Qt.AlignVCenter
                        fillMode: Image.PreserveAspectFit
                        smooth: true
                        mipmap: true
                    }
                    Column {
                        spacing: 1
                        Text { text: "TJAPlaylister"; color: window.textMain; font.pixelSize: Math.round(16 * window.baseFontScale); font.bold: true }
                        Text { text: "YATAIDON PLAYLIST MANAGER"; color: window.blue; font.pixelSize: Math.round(9 * window.baseFontScale); font.letterSpacing: 1.4 }
                    }
                    Rectangle { Layout.preferredWidth: 1; Layout.fillHeight: true; Layout.margins: 8; color: window.line }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Text {
                            text: "SONGS FOLDER"
                            color: window.textMain
                            font.pixelSize: Math.round(13 * window.baseFontScale)
                            font.bold: true
                            font.letterSpacing: 0.8
                        }
                        Text {
                            Layout.fillWidth: true
                            text: bridge.songsRoot
                            color: window.muted
                            font.pixelSize: Math.round(11 * window.baseFontScale)
                            elide: Text.ElideMiddle
                        }
                    }
                    FlatButton {
                        text: "−"
                        accent: window.line
                        quiet: true
                        Layout.preferredWidth: 30
                        ToolTip.text: "Zoom out (Ctrl+-)"
                        onClicked: bridge.setUiZoom(bridge.uiZoom - 0.1)
                    }
                    Text {
                        text: Math.round(bridge.uiZoom * 100) + "%"
                        color: window.textMain
                        font.pixelSize: Math.round(11 * window.baseFontScale)
                        font.bold: true
                        horizontalAlignment: Text.AlignHCenter
                        Layout.preferredWidth: 42
                    }
                    FlatButton {
                        text: "+"
                        accent: window.line
                        quiet: true
                        Layout.preferredWidth: 30
                        ToolTip.text: "Zoom in (Ctrl++)"
                        onClicked: bridge.setUiZoom(bridge.uiZoom + 0.1)
                    }
                    FlatButton {
                        text: "BROWSE"
                        accent: window.blue
                        enabled: !bridge.patternFinderBusy
                        ToolTip.text: "Choose the YataiDON Songs root folder"
                        onClicked: songsFolderDialog.open()
                    }
                    FlatButton {
                        text: bridge.isBusy ? "SCANNING…" : "↻ REFRESH"
                        enabled: !bridge.isBusy && !bridge.patternFinderBusy
                        accent: window.taikoRed
                        ToolTip.text: "Re-scan the complete Songs tree; unchanged TJA headers use the local cache"
                        onClicked: bridge.refreshLibrary()
                    }
                    FlatButton {
                        text: "◉ TAG FINDER"
                        accent: window.blue
                        enabled: !bridge.isBusy && !bridge.patternFinderBusy
                        ToolTip.text: "Discover charts by CHART DNA tags and combine characteristics with ANY/ALL filtering"
                        onClicked: { tagFinderDialog.chooseDefaultScope(); tagFinderDialog.refreshData(); tagFinderDialog.open() }
                    }
                    FlatButton {
                        text: "◎ DNA EXPLORER"
                        accent: window.taikoYellow
                        enabled: !bridge.isBusy && !bridge.patternFinderBusy
                        ToolTip.text: "Explore recurring rhythm signatures across selected tracks, playlists, or the entire Songs library"
                        onClicked: { patternFinderDialog.refreshData(); patternFinderDialog.show() }
                    }
                }
            }

            // Main two-column workspace
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 10

                // Song catalog
                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredWidth: 1.12
                    color: window.panel
                    border.color: window.line
                    border.width: 1

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 12
                        spacing: 9

                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: "01 / SONG CATALOG"; color: window.taikoRed; font.pixelSize: Math.round(12 * window.baseFontScale); font.bold: true; font.letterSpacing: 1.1 }
                            Item { Layout.fillWidth: true }
                            Text { text: bridge.songCount.toLocaleString(Qt.locale(), 'f', 0) + " SONGS"; color: window.muted; font.pixelSize: Math.round(10 * window.baseFontScale); font.bold: true }
                        }

                        DarkField {
                            id: searchField
                            Layout.fillWidth: true
                            property bool suppressSearchDebounce: false
                            placeholderText: bridge.batchFilterActive
                                ? "⌕   Type 3+ characters to search full catalog (clears batch)…"
                                : "⌕   Search title, artist, genre, version or folder…"
                            rightPadding: searchResetButton.visible ? 38 : 10
                            onTextChanged: {
                                if (!suppressSearchDebounce)
                                    searchDebounce.restart()
                            }
                            ToolTip.text: "Search activates after 3 characters (and clears any active batch view). Use × to reset search and batch results."

                            Rectangle {
                                id: searchResetButton
                                z: 2
                                visible: searchField.text.length > 0 || bridge.batchFilterActive
                                anchors.right: parent.right
                                anchors.rightMargin: 6
                                anchors.verticalCenter: parent.verticalCenter
                                width: 26
                                height: 26
                                color: resetMouse.containsMouse ? "#151515" : "#101519"
                                border.color: resetMouse.containsMouse ? window.taikoRed : window.line
                                border.width: 1

                                Text {
                                    anchors.centerIn: parent
                                    text: "×"
                                    color: resetMouse.containsMouse ? window.coral : window.textMain
                                    font.pixelSize: Math.round(15 * window.baseFontScale)
                                    font.bold: true
                                }

                                MouseArea {
                                    id: resetMouse
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        searchDebounce.stop()
                                        searchField.suppressSearchDebounce = true
                                        searchField.text = ""
                                        searchField.suppressSearchDebounce = false
                                        bridge.resetSearchAndBatch()
                                    }
                                    ToolTip.text: "Reset search and batch filter (keeps checked songs)"
                                    ToolTip.visible: containsMouse
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 7
                            DarkCombo {
                                id: platformFilterCombo
                                Layout.fillWidth: true
                                model: bridge.platformOptions
                                currentIndex: 0
                                onActivated: bridge.setPlatformFilter(currentText)
                                ToolTip.text: "Optional ESE platform enrichment. Songs without ESE membership remain in All platforms."
                            }
                            DarkCombo {
                                id: versionFilterCombo
                                Layout.fillWidth: true
                                model: bridge.versionOptions
                                currentIndex: 0
                                onActivated: bridge.setVersionFilter(currentText)
                                ToolTip.text: "Filter by an ESE arcade or console version."
                            }
                            DarkCombo {
                                id: categoryFilterCombo
                                Layout.fillWidth: true
                                model: bridge.categoryOptions
                                currentIndex: 0
                                onActivated: bridge.setCategoryFilter(currentText)
                                ToolTip.text: "Filter by the song's local Taiko category folder. Songs outside recognized category folders appear under Other."
                            }
                            Text {
                                text: "ARRANGE BY"
                                color: window.muted
                                font.pixelSize: Math.round(9 * window.baseFontScale)
                                font.bold: true
                            }
                            DarkCombo {
                                Layout.preferredWidth: 190
                                model: ["Title", "Artist / Subtitle", "Last Modified", "Category", "Genre", "ESE Version", "Song Folder", "Difficulty (hardest first)"]
                                currentIndex: 0
                                onActivated: function(index) {
                                    const sortKeys = ["title", "artist", "modified", "category", "genre", "ese version", "song folder", "difficulty"]
                                    bridge.setSortKey(sortKeys[index] || "title")
                                }
                                ToolTip.text: "Arrange by title, subtitle/artist, modification date, local Taiko category, genre, ESE version, folder, or difficulty."
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: bridge.batchFilterActive
                                      ? ("BATCH RESULTS · " + bridge.visibleCount + " OF " + bridge.batchMatchTotalCount + " SHOWN")
                                      : "BROWSE ALL INSTALLED TJA FILES"
                                color: bridge.batchFilterActive ? window.coral : window.blue
                                font.pixelSize: Math.round(9 * window.baseFontScale)
                                font.bold: true
                                font.letterSpacing: 1
                            }
                            Item { Layout.fillWidth: true }
                            Text { text: "CHECK TO ADD  ·  ▶ PLAYS AUDIO"; color: window.muted; font.pixelSize: Math.round(9 * window.baseFontScale) }
                            FlatButton {
                                text: bridge.showSelected ? "SHOW ALL" : "SHOW SELECTED"
                                accent: bridge.showSelected ? window.blue : window.line
                                quiet: !bridge.showSelected
                                enabled: bridge.selectedCount > 0 || bridge.showSelected
                                ToolTip.text: "Temporarily show every checked song, regardless of the active filters"
                                onClicked: bridge.toggleShowSelected()
                            }
                            FlatButton {
                                text: "RESET"
                                accent: window.line
                                quiet: true
                                ToolTip.text: "Clear search, batch, platform, version and category filters; keep checked songs"
                                onClicked: bridge.resetCatalogFilters()
                            }
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            color: "#151515"
                            border.color: window.line
                            border.width: 1

                            ListView {
                                id: songList
                                anchors.fill: parent
                                clip: true
                                model: songsModel
                                spacing: 0
                                maximumFlickVelocity: 14000
                                flickDeceleration: 18000
                                ScrollBar.vertical: ScrollBar {
                                    width: 7
                                    policy: ScrollBar.AsNeeded
                                    background: Rectangle { color: "#000000" }
                                    contentItem: Rectangle {
                                        implicitWidth: 5
                                        color: parent.pressed ? "#EF451A" : parent.hovered ? "#777777" : "#343434"
                                    }
                                }
                                WheelHandler {
                                    target: null
                                    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                                    onWheel: (event) => {
                                        var delta = event.pixelDelta.y !== 0 ? event.pixelDelta.y * 2.8 : event.angleDelta.y * 3.5
                                        var minimumY = songList.originY
                                        var maximumY = Math.max(minimumY, minimumY + songList.contentHeight - songList.height)
                                        songList.contentY = Math.max(minimumY, Math.min(maximumY, songList.contentY - delta))
                                        event.accepted = true
                                    }
                                }
                                delegate: Rectangle {
                                    id: songCard
                                    width: songList.width - 8
                                    height: Math.max(118, songInfoColumn.implicitHeight + 14)
                                    property var cardCategories: (model.categories && model.categories.length)
                                                                  ? model.categories : [model.category || "Other"]
                                    color: rowMouse.containsMouse ? "#10171d" : (index % 2 ? "#101010" : "#151515")
                                    Rectangle {
                                        anchors.left: parent.left
                                        anchors.right: parent.right
                                        anchors.bottom: parent.bottom
                                        height: 1
                                        color: "#292929"
                                    }
                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.leftMargin: 10
                                        anchors.rightMargin: 9
                                        anchors.topMargin: 6
                                        anchors.bottomMargin: 6
                                        spacing: 9
                                        Item {
                                            Layout.preferredWidth: 26
                                            Layout.fillHeight: true
                                            Rectangle {
                                                anchors.centerIn: parent
                                                width: 18
                                                height: 18
                                                color: model.selected ? window.taikoRed : "#151515"
                                                border.color: model.selected ? window.taikoRed : (model.playlistable ? "#64717b" : "#343434")
                                                border.width: 1
                                                Text {
                                                    anchors.centerIn: parent
                                                    text: model.selected ? "✓" : ""
                                                    color: "#151515"
                                                    font.pixelSize: Math.round(12 * window.baseFontScale)
                                                    font.bold: true
                                                }
                                            }
                                            TapHandler {
                                                acceptedButtons: Qt.LeftButton
                                                acceptedModifiers: Qt.NoModifier
                                                enabled: model.playlistable
                                                onTapped: bridge.toggleSongSelected(model.identity)
                                            }
                                            HoverHandler { id: checkHover }
                                            ToolTip.text: model.playlistable ? "Select this chart for the current playlist" : "No valid YataiDON chart hash is available for this file"
                                            ToolTip.visible: checkHover.hovered
                                        }
                                        ColumnLayout {
                                            id: songInfoColumn
                                            Layout.fillWidth: true
                                            Layout.alignment: Qt.AlignVCenter
                                            spacing: 5
                                            RowLayout {
                                                Layout.fillWidth: true
                                                spacing: 12
                                                ColumnLayout {
                                                    Layout.fillWidth: true
                                                    Layout.alignment: Qt.AlignVCenter
                                                    spacing: 2
                                                    RowLayout {
                                                        Layout.fillWidth: true
                                                        spacing: 7
                                                        Text {
                                                            Layout.fillWidth: true
                                                            text: model.title
                                                            color: window.textMain
                                                            font.pixelSize: Math.round(15 * window.baseFontScale)
                                                            font.bold: true
                                                            elide: Text.ElideRight
                                                        }
                                                        Text {
                                                            text: model.duplicateCount > 1 ? "COPY ×" + model.duplicateCount : ""
                                                            color: window.taikoRed
                                                            font.pixelSize: Math.round(9 * window.baseFontScale)
                                                            font.bold: true
                                                        }
                                                    }
                                                    Text {
                                                        Layout.fillWidth: true
                                                        text: model.subtitle.length ? model.subtitle : "Not listed"
                                                        color: model.subtitle.length ? "#A0A0A0" : "#777777"
                                                        font.pixelSize: Math.round(11 * window.baseFontScale)
                                                        elide: Text.ElideRight
                                                    }
                                                }
                                                ColumnLayout {
                                                    Layout.preferredWidth: 190
                                                    Layout.minimumWidth: 150
                                                    Layout.maximumWidth: 220
                                                    Layout.alignment: Qt.AlignVCenter
                                                    spacing: 3
                                                    Flow {
                                                        id: categoryChipFlow
                                                        Layout.fillWidth: true
                                                        spacing: 4
                                                        Repeater {
                                                            model: songCard.cardCategories
                                                            delegate: Rectangle {
                                                                id: categoryChip
                                                                property string rawCategory: String(modelData || "Other")
                                                                property string displayCategory: window.categoryDisplayName(rawCategory)
                                                                width: categoryChipLabel.implicitWidth + 18
                                                                height: 23
                                                                color: window.categoryFillColor(rawCategory)
                                                                border.color: window.categoryBorderColor(rawCategory)
                                                                border.width: 1.5
                                                                Text {
                                                                    id: categoryChipLabel
                                                                    anchors.centerIn: parent
                                                                    text: categoryChip.displayCategory
                                                                    color: "#FFFFFF"
                                                                    font.pixelSize: Math.round(10 * window.baseFontScale)
                                                                    font.bold: true
                                                                    style: Text.Outline
                                                                    styleColor: window.categoryOutlineColor(categoryChip.rawCategory)
                                                                }
                                                            }
                                                        }
                                                    }
                                                    Text {
                                                        Layout.fillWidth: true
                                                        text: "GENRE  " + (model.genre || "Not tagged")
                                                        color: "#A0A0A0"
                                                        font.pixelSize: Math.round(9 * window.baseFontScale)
                                                        horizontalAlignment: Text.AlignRight
                                                        elide: Text.ElideRight
                                                    }
                                                }
                                            }
                                            RowLayout {
                                                Layout.fillWidth: true
                                                spacing: 12
                                                Text {
                                                    Layout.fillWidth: true
                                                    Layout.preferredWidth: 300
                                                    text: "FOLDER  " + window.listText(model.songFolders, model.songFolder || "Unknown")
                                                    color: "#A0A0A0"
                                                    font.pixelSize: Math.round(9 * window.baseFontScale)
                                                    elide: Text.ElideMiddle
                                                }
                                                Text {
                                                    Layout.preferredWidth: 190
                                                    Layout.minimumWidth: 125
                                                    text: "ESE CATEGORY  " + window.listText(model.eseCategories, "Unlisted")
                                                    color: "#40A7FF"
                                                    font.pixelSize: Math.round(9 * window.baseFontScale)
                                                    elide: Text.ElideRight
                                                }
                                                Text {
                                                    Layout.preferredWidth: 235
                                                    Layout.minimumWidth: 165
                                                    text: "DIFFICULTY  " + window.difficultyText(model.levels)
                                                    color: "#A0A0A0"
                                                    font.pixelSize: Math.round(9 * window.baseFontScale)
                                                    elide: Text.ElideRight
                                                }
                                            }
                                        }
                                    RowLayout {
                                            Layout.preferredWidth: 120
                                            Layout.minimumWidth: 120
                                            Layout.alignment: Qt.AlignVCenter
                                            spacing: 4
                                            Button {
                                                id: compactDnaButton
                                                text: "DNA"
                                                Layout.preferredWidth: 40
                                                Layout.minimumWidth: 40
                                                Layout.preferredHeight: 28
                                                implicitWidth: 40
                                                implicitHeight: 28
                                                padding: 0
                                                hoverEnabled: true
                                                contentItem: Text {
                                                    text: compactDnaButton.text
                                                    color: compactDnaButton.enabled ? window.textMain : "#777777"
                                                    font.pixelSize: Math.round(9 * window.baseFontScale)
                                                    font.bold: true
                                                    horizontalAlignment: Text.AlignHCenter
                                                    verticalAlignment: Text.AlignVCenter
                                                }
                                                background: Rectangle {
                                                    color: compactDnaButton.down ? "#292929" : compactDnaButton.hovered ? "#202020" : "#151515"
                                                    border.color: compactDnaButton.enabled ? window.taikoYellow : "#343434"
                                                    border.width: 1
                                                    radius: 0
                                                }
                                                ToolTip.text: "Open this song's DNA Profile: chart metrics, descriptive tags, rhythm patterns, and exact occurrence locations"
                                                ToolTip.visible: hovered
                                                ToolTip.delay: 450
                                                onClicked: bridge.analyzeChart(model.identity)
                                            }
                                            Rectangle {
                                                Layout.preferredWidth: 34
                                                Layout.preferredHeight: 32
                                                color: folderHover.hovered ? "#151515" : "#151515"
                                                border.color: window.taikoYellow
                                                border.width: 1
                                                Text {
                                                    anchors.centerIn: parent
                                                    text: "📂"
                                                    font.family: "Segoe UI Emoji"
                                                    font.pixelSize: Math.round(16 * window.baseFontScale)
                                                }
                                                HoverHandler { id: folderHover }
                                                TapHandler {
                                                    acceptedButtons: Qt.LeftButton
                                                    onTapped: bridge.openSongFolder(model.identity)
                                                }
                                                ToolTip.text: "Open the folder containing this TJA chart"
                                                ToolTip.visible: folderHover.hovered
                                            }
                                            Rectangle {
                                                Layout.preferredWidth: 34
                                                Layout.preferredHeight: 32
                                                color: playHover.hovered ? "#202020" : "#151515"
                                                border.color: window.blue
                                                border.width: 1
                                                Text {
                                                    anchors.centerIn: parent
                                                    text: "▶"
                                                    color: window.textMain
                                                    font.family: "Segoe UI Emoji"
                                                    font.pixelSize: Math.round(16 * window.baseFontScale)
                                                }
                                                HoverHandler { id: playHover }
                                                TapHandler {
                                                    acceptedButtons: Qt.LeftButton
                                                    onTapped: bridge.playSong(model.identity)
                                                }
                                                ToolTip.text: "Play this chart's associated WAV/OGG audio in your default Windows audio player"
                                                ToolTip.visible: playHover.hovered
                                            }
                                        }
                                    }
                                    TapHandler {
                                        acceptedButtons: Qt.LeftButton
                                        acceptedDevices: PointerDevice.Mouse
                                        gesturePolicy: TapHandler.DragThreshold
                                        onDoubleTapped: bridge.analyzeChart(model.identity)
                                    }
                                    TapHandler {
                                        acceptedButtons: Qt.LeftButton
                                        acceptedModifiers: Qt.ControlModifier
                                        onTapped: bridge.toggleSongSelected(model.identity)
                                    }
                                    MouseArea {
                                        id: rowMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        acceptedButtons: Qt.NoButton
                                    }
                                }
                                Text {
                                    anchors.centerIn: parent
                                    visible: songList.count === 0
                                    text: bridge.isBusy ? "Scanning Songs…" : "No songs match the current search and filters."
                                    color: window.muted
                                    font.pixelSize: Math.round(12 * window.baseFontScale)
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: bridge.selectedCount + " SELECTED"
                                color: window.taikoRed
                                font.pixelSize: Math.round(10 * window.baseFontScale)
                                font.bold: true
                            }
                            Text {
                                Layout.fillWidth: true
                                text: "Outside ESE and custom charts are included whenever their TJA files are installed."
                                color: window.muted
                                font.pixelSize: Math.round(10 * window.baseFontScale)
                                elide: Text.ElideRight
                            }
                            FlatButton {
                                text: "SELECT VISIBLE (" + bridge.visibleSelectableCount + ")"
                                accent: window.taikoRed
                                ToolTip.text: "Select every playlistable song currently visible after search and filters"
                                onClicked: {
                                    if (bridge.visibleSelectableCount > 200)
                                        bulkSelectWarning.open()
                                    else
                                        bridge.selectVisibleSongs()
                                }
                            }
                            FlatButton {
                                text: "DESELECT ALL"
                                quiet: true
                                accent: window.line
                                onClicked: bridge.clearSongSelection()
                            }
                            FlatButton {
                                text: "BATCH ADD"
                                accent: window.blue
                                ToolTip.text: "Paste a formatted song list or load/drop a .txt file, then review matches."
                                onClicked: batchInputDialog.open()
                            }
                            FlatButton {
                                text: "ADD SELECTED  →"
                                accent: window.taikoRed
                                onClicked: bridge.addSelectedSongs()
                            }
                        }
                    }
                }

                // Playlist editor
                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredWidth: 0.88
                    color: window.panel
                    border.color: window.line
                    border.width: 1

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 12
                        spacing: 9

                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: "02 / PLAYLIST EDITOR"; color: window.blue; font.pixelSize: Math.round(12 * window.baseFontScale); font.bold: true; font.letterSpacing: 1.1 }
                            Item { Layout.fillWidth: true }
                            FlatButton {
                                text: bridge.isDirty ? "UNSAVED" : "SAVED"
                                accent: bridge.isDirty ? window.taikoRed : "#496d53"
                                quiet: true
                                ToolTip.text: bridge.isDirty ? "Changes are not written yet. Save or revert before switching playlists." : "Current playlist matches the saved files on disk."
                                enabled: false
                            }
                            FlatButton {
                                text: "REVERT"
                                accent: "#777777"
                                quiet: true
                                enabled: bridge.isDirty
                                ToolTip.text: "Discard unsaved edits and reload the saved playlist"
                                onClicked: bridge.revertPlaylist()
                            }
                            FlatButton {
                                text: "+ NEW"
                                accent: window.blue
                                ToolTip.text: "Start a new playlist draft; songs can belong to more than one playlist"
                                onClicked: bridge.newPlaylist()
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 7
                            DarkCombo {
                                Layout.fillWidth: true
                                model: bridge.playlistNames
                                currentIndex: bridge.currentPlaylistIndex
                                onActivated: function(index) { bridge.selectPlaylist(index) }
                                ToolTip.text: "Saved playlists in Songs/TJAPlaylister"
                            }
                            FlatButton {
                                text: "DELETE"
                                accent: window.taikoRed
                                quiet: true
                                enabled: bridge.currentPlaylistIndex >= 0
                                ToolTip.text: "Delete the current playlist files"
                                onClicked: deleteDialog.open()
                            }
                        }

                        DarkField {
                            id: playlistNameField
                            Layout.fillWidth: true
                            placeholderText: "Playlist name"
                            text: bridge.currentPlaylistName
                            onTextEdited: bridge.setCurrentPlaylistName(text)
                            onEditingFinished: {
                                const cleaned = text.trim()
                                if (text !== cleaned)
                                    text = cleaned
                                bridge.setCurrentPlaylistName(cleaned)
                            }
                            ToolTip.text: "This becomes the playlist folder name under Songs/TJAPlaylister"
                        }

                        DarkField {
                            id: descriptionField
                            Layout.fillWidth: true
                            placeholderText: "Description / comment (optional)"
                            text: bridge.currentPlaylistDescription
                            onTextEdited: bridge.setCurrentPlaylistDescription(text)
                            ToolTip.text: "Saved as #BOXEXPLANATION1 in box.def"
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 7
                            Text { text: "PLAY ORDER"; color: window.taikoRed; font.pixelSize: Math.round(11 * window.baseFontScale); font.bold: true; font.letterSpacing: 1 }
                            DarkCombo {
                                id: playlistArrangeCombo
                                Layout.preferredWidth: 176
                                model: ["Manual / Drag Order", "Title", "Artist / Subtitle", "Last Modified", "Category", "Genre", "ESE Version", "Song Folder", "Difficulty"]
                                currentIndex: bridge.playlistArrangeIndex
                                enabled: playlistList.count > 1
                                onActivated: function(index) {
                                    const keys = ["", "title", "artist", "modified", "category", "genre", "ese version", "song folder", "difficulty"]
                                    const key = keys[index] || ""
                                    if (!key) {
                                        bridge.setPlaylistManualOrder()
                                        return
                                    }
                                    window.pendingPlaylistSortKey = key
                                    if (playlistList.count > 20) {
                                        currentIndex = bridge.playlistArrangeIndex
                                        playlistSortWarning.open()
                                    } else {
                                        bridge.arrangePlaylist(key)
                                    }
                                }
                                ToolTip.text: "Replace the current playlist order using title, artist, category, genre, version, folder, date, or difficulty. You can still manually reorder afterward."
                            }
                            Item { Layout.fillWidth: true }
                            Text { text: "DRAG TO REORDER  ·  " + playlistList.count + " TRACKS"; color: window.muted; font.pixelSize: Math.round(9 * window.baseFontScale) }
                            FlatButton {
                                text: "UNLOAD ALL"
                                accent: window.taikoRed
                                quiet: true
                                enabled: playlistList.count > 0
                                ToolTip.text: "Remove every track from this playlist draft; save to write the empty playlist"
                                onClicked: {
                                    if (playlistList.count > 5)
                                        bulkUnloadWarning.open()
                                    else
                                        unloadAllDialog.open()
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            Text {
                                Layout.fillWidth: true
                                text: bridge.playlistSelectedCount.toLocaleString(Qt.locale(), 'f', 0) + " SELECTED · PATTERN SCAN"
                                color: window.taikoYellow
                                font.pixelSize: 9
                                font.bold: true
                            }
                            FlatButton { text: "SELECT ALL"; accent: window.taikoYellow; quiet: true; enabled: playlistList.count > 0; onClicked: bridge.selectAllPlaylistSongs() }
                            FlatButton { text: "CLEAR"; accent: window.line; quiet: true; enabled: bridge.playlistSelectedCount > 0; onClicked: bridge.clearPlaylistSongSelection() }
                            FlatButton { text: "DNA EXPLORER"; accent: window.blue; enabled: playlistList.count > 0 || bridge.selectedCount > 0; onClicked: patternFinderDialog.show() }
                        }

                        Rectangle {
                            id: playlistFrame
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            color: "#151515"
                            border.color: window.line
                            border.width: 1

                            // Keep the source row stationary as a placeholder while a floating
                            // preview follows the pointer. Commit one model move on release; this
                            // avoids repeated beginMoveRows operations while delegates are moving.
                            property bool dragActive: false
                            property int dragSourceIndex: -1
                            property int dragTargetIndex: -1
                            property real dragPointerY: 0
                            property string dragTitle: ""
                            property string dragSubtitle: ""
                            property bool dragAvailable: false
                            readonly property real trackHeight: 68

                            function updateDragTarget() {
                                if (!dragActive || playlistList.count <= 0 || dragSourceIndex < 0)
                                    return
                                // Convert the pointer from frame coordinates into the ListView's
                                // content coordinates. originY is included because it can change
                                // after delegates are inserted or removed.
                                const viewportY = dragPointerY - playlistList.y
                                const logicalY = playlistList.contentY - playlistList.originY + viewportY
                                const rawIndex = Math.floor(Math.max(0, logicalY) / trackHeight)
                                dragTargetIndex = Math.max(0, Math.min(playlistList.count - 1, rawIndex))
                            }

                            function finishDrag(commitMove) {
                                const source = dragSourceIndex
                                const target = dragTargetIndex
                                if (dragActive && commitMove && source >= 0 && target >= 0 && source !== target) {
                                    // Exactly one persistent model move, after the pointer is released.
                                    bridge.reorderPlaylistSong(source, target)
                                }
                                dragActive = false
                                dragSourceIndex = -1
                                dragTargetIndex = -1
                                dragTitle = ""
                                dragSubtitle = ""
                                dragAvailable = false
                            }

                            ListView {
                                id: playlistList
                                anchors.fill: parent
                                clip: true
                                model: playlistSongsModel
                                spacing: 0
                                maximumFlickVelocity: 14000
                                flickDeceleration: 18000
                                ScrollBar.vertical: ScrollBar {
                                    width: 7
                                    policy: ScrollBar.AsNeeded
                                    background: Rectangle { color: "#000000" }
                                    contentItem: Rectangle {
                                        implicitWidth: 5
                                        color: parent.pressed ? "#EF451A" : parent.hovered ? "#777777" : "#343434"
                                    }
                                }
                                WheelHandler {
                                    target: null
                                    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                                    onWheel: (event) => {
                                        var delta = event.pixelDelta.y !== 0 ? event.pixelDelta.y * 2.8 : event.angleDelta.y * 3.5
                                        var minimumY = playlistList.originY
                                        var maximumY = Math.max(minimumY, minimumY + playlistList.contentHeight - playlistList.height)
                                        playlistList.contentY = Math.max(minimumY, Math.min(maximumY, playlistList.contentY - delta))
                                        event.accepted = true
                                    }
                                }
                                displaced: Transition {
                                    NumberAnimation {
                                        properties: "y"
                                        duration: 150
                                        easing.type: Easing.OutCubic
                                    }
                                }
                                delegate: Rectangle {
                                    id: playlistTrackDelegate
                                    width: playlistList.width - 8
                                    height: playlistFrame.trackHeight
                                    color: playlistFrame.dragActive && playlistFrame.dragSourceIndex === index
                                           ? "#202020" : (index % 2 ? "#101010" : "#151515")
                                    Rectangle {
                                        anchors.left: parent.left
                                        anchors.right: parent.right
                                        anchors.bottom: parent.bottom
                                        height: 1
                                        color: "#292929"
                                    }
                                    RowLayout {
                                        anchors.fill: parent
                                        opacity: playlistFrame.dragActive && playlistFrame.dragSourceIndex === index ? 0.0 : 1.0
                                        Behavior on opacity { NumberAnimation { duration: 70 } }
                                        anchors.leftMargin: 7
                                        anchors.rightMargin: 7
                                        spacing: 7
                                        Item {
                                            Layout.preferredWidth: 20
                                            Layout.fillHeight: true
                                            Text {
                                                anchors.centerIn: parent
                                                text: "≡"
                                                color: window.muted
                                                font.pixelSize: Math.round(18 * window.baseFontScale)
                                            }
                                            MouseArea {
                                                id: dragHandle
                                                anchors.fill: parent
                                                cursorShape: Qt.SizeVerCursor
                                                preventStealing: true
                                                property real pressFrameY: 0
                                                property real currentFrameY: 0
                                                onPressed: function(mouse) {
                                                    const point = mapToItem(playlistFrame, mouse.x, mouse.y)
                                                    pressFrameY = point.y
                                                    currentFrameY = point.y
                                                    playlistFrame.dragSourceIndex = index
                                                    playlistFrame.dragTargetIndex = index
                                                    playlistFrame.dragPointerY = point.y
                                                    playlistFrame.dragTitle = model.title
                                                    playlistFrame.dragSubtitle = model.subtitle
                                                    playlistFrame.dragAvailable = model.available
                                                }
                                                onPositionChanged: function(mouse) {
                                                    if (!pressed)
                                                        return
                                                    const point = mapToItem(playlistFrame, mouse.x, mouse.y)
                                                    currentFrameY = point.y
                                                    if (!playlistFrame.dragActive && Math.abs(currentFrameY - pressFrameY) >= 7)
                                                        playlistFrame.dragActive = true
                                                    if (playlistFrame.dragActive) {
                                                        playlistFrame.dragPointerY = currentFrameY
                                                        playlistFrame.updateDragTarget()
                                                    }
                                                }
                                                onReleased: function(mouse) {
                                                    if (playlistFrame.dragActive) {
                                                        const point = mapToItem(playlistFrame, mouse.x, mouse.y)
                                                        playlistFrame.dragPointerY = point.y
                                                        playlistFrame.updateDragTarget()
                                                        playlistFrame.finishDrag(true)
                                                    } else {
                                                        playlistFrame.finishDrag(false)
                                                    }
                                                }
                                                onCanceled: playlistFrame.finishDrag(false)
                                                ToolTip.text: "Drag to change playlist order"
                                                ToolTip.visible: containsMouse
                                            }
                                        }
                                        Rectangle {
                                            Layout.preferredWidth: 22
                                            Layout.preferredHeight: 22
                                            color: model.selected ? "#3B3020" : "#101010"
                                            border.color: model.selected ? window.taikoYellow : window.line
                                            border.width: 1
                                            Text { anchors.centerIn: parent; text: model.selected ? "✓" : ""; color: window.taikoYellow; font.pixelSize: 14; font.bold: true }
                                            TapHandler {
                                                acceptedButtons: Qt.LeftButton
                                                onTapped: bridge.setPlaylistSongSelected(index, !model.selected)
                                            }
                                            ToolTip.text: "Select this playlist track for a focused DNA Explorer scan"
                                        }
                                        Text { text: (index + 1).toString().padStart(2, "0"); color: window.taikoRed; font.pixelSize: Math.round(11 * window.baseFontScale); font.bold: true; Layout.preferredWidth: 24 }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 3
                                            Text { text: model.title; color: window.textMain; font.pixelSize: Math.round(12 * window.baseFontScale); font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                                            Text { text: model.subtitle.length ? model.subtitle : (model.available ? "(no subtitle)" : "Not found in current catalog"); color: model.available ? window.muted : window.taikoYellow; font.pixelSize: Math.round(10 * window.baseFontScale); elide: Text.ElideRight; Layout.fillWidth: true }
                                        }
                                        SongActionButton {
                                            glyph: "DNA"
                                            compactText: true
                                            accent: window.taikoYellow
                                            enabled: model.available && !bridge.chartAnalysisBusy
                                            ToolTip.text: "Open this playlist track's DNA Profile"
                                            onClicked: bridge.analyzePlaylistSong(index)
                                        }
                                        DnaFlatButton {
                                            hostWindow: window
                                            text: "DNA"
                                            accent: window.taikoYellow
                                            quiet: true
                                            padding: 4
                                            Layout.preferredWidth: 42
                                            Layout.preferredHeight: 30
                                            enabled: model.available && model.identity.length > 0 && !bridge.chartAnalysisBusy
                                            ToolTip.text: "Open this song's DNA Profile"
                                            onClicked: bridge.analyzeChart(model.identity)
                                        }
                                        SongActionButton { glyph: "📂"; accent: window.taikoYellow; enabled: model.available; ToolTip.text: "Open the folder containing this TJA chart"; onClicked: bridge.openPlaylistSongFolder(index) }
                                        SongActionButton { glyph: "▶"; accent: window.blue; enabled: model.available; ToolTip.text: "Play this chart's associated audio"; onClicked: bridge.playPlaylistSong(index) }
                                        FlatButton { text: "↑"; accent: window.line; quiet: true; Layout.preferredWidth: 25; ToolTip.text: "Move up"; enabled: index > 0; onClicked: bridge.movePlaylistSong(index, -1) }
                                        FlatButton { text: "↓"; accent: window.line; quiet: true; Layout.preferredWidth: 25; ToolTip.text: "Move down"; enabled: index < playlistList.count - 1; onClicked: bridge.movePlaylistSong(index, 1) }
                                        FlatButton { text: "×"; accent: window.taikoRed; quiet: true; Layout.preferredWidth: 26; ToolTip.text: "Remove from this playlist"; onClicked: bridge.removePlaylistSong(index) }
                                    }
                                }
                                Text {
                                    anchors.centerIn: parent
                                    visible: playlistList.count === 0
                                    text: "No tracks yet. Select songs on the left and add them."
                                    color: window.muted
                                    font.pixelSize: Math.round(11 * window.baseFontScale)
                                    horizontalAlignment: Text.AlignHCenter
                                }
                            }

                            // Insert marker identifies the destination row without moving or
                            // painting over any of the live ListView delegates.
                            Rectangle {
                                z: 5
                                visible: playlistFrame.dragActive && playlistFrame.dragTargetIndex >= 0
                                x: 5
                                y: Math.max(1, Math.min(playlistFrame.height - 3,
                                    (playlistFrame.dragTargetIndex + (playlistFrame.dragTargetIndex > playlistFrame.dragSourceIndex ? 1 : 0)) * playlistFrame.trackHeight -
                                    (playlistList.contentY - playlistList.originY)))
                                width: playlistList.width - 15
                                height: 2
                                color: window.taikoRed
                            }

                            // Floating drag preview is a sibling of the clipped ListView,
                            // so it stays crisp and never blends with adjacent delegates.
                            Rectangle {
                                z: 10
                                visible: playlistFrame.dragActive
                                x: 7
                                y: Math.max(1, Math.min(playlistFrame.height - height - 1,
                                    playlistFrame.dragPointerY - height / 2))
                                width: playlistList.width - 15
                                height: playlistFrame.trackHeight
                                color: "#202020"
                                border.color: window.taikoRed
                                border.width: 1
                                opacity: 0.98
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 8
                                    anchors.rightMargin: 8
                                    spacing: 8
                                    Text {
                                        text: (playlistFrame.dragTargetIndex + 1).toString().padStart(2, "0")
                                        color: window.taikoRed
                                        font.pixelSize: Math.round(11 * window.baseFontScale)
                                        font.bold: true
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 3
                                        Text {
                                            text: playlistFrame.dragTitle
                                            color: window.textMain
                                            font.pixelSize: Math.round(12 * window.baseFontScale)
                                            font.bold: true
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                        Text {
                                            text: playlistFrame.dragSubtitle.length ? playlistFrame.dragSubtitle : "(no subtitle)"
                                            color: window.muted
                                            font.pixelSize: Math.round(10 * window.baseFontScale)
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                    }
                                    Text { text: "↕"; color: window.taikoRed; font.pixelSize: Math.round(17 * window.baseFontScale) }
                                }
                            }

                            // Auto-scroll when the drag preview reaches either edge of a long list.
                            Timer {
                                interval: 28
                                repeat: true
                                running: playlistFrame.dragActive
                                onTriggered: {
                                    const edge = 42
                                    if (playlistFrame.dragPointerY < edge) {
                                        playlistList.contentY = Math.max(playlistList.originY, playlistList.contentY - 18)
                                    } else if (playlistFrame.dragPointerY > playlistFrame.height - edge) {
                                        const maxY = Math.max(playlistList.originY,
                                            playlistList.originY + playlistList.contentHeight - playlistList.height)
                                        playlistList.contentY = Math.min(maxY, playlistList.contentY + 18)
                                    }
                                    playlistFrame.updateDragTarget()
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                Layout.fillWidth: true
                                text: "Files: Songs/TJAPlaylister/" + (bridge.currentPlaylistName.length ? bridge.currentPlaylistName : "<name>") + "/"
                                color: window.muted
                                font.pixelSize: Math.round(9 * window.baseFontScale)
                                elide: Text.ElideMiddle
                            }
                            FlatButton {
                                text: "SAVE PLAYLIST"
                                accent: window.taikoRed
                                Layout.preferredWidth: 142
                                ToolTip.text: "Write box.def and song_list.txt atomically"
                                onClicked: bridge.savePlaylist()
                            }
                        }
                    }
                }
            }

            Connections {
                target: bridge
                function onWarningRequested(heading, message) {
                    restrictionWarning.warningHeading = heading
                    restrictionWarning.warningMessage = message
                    restrictionWarning.open()
                }
                function onAudioSelectionRequested() { audioChoiceDialog.open() }
                function onChartAnalysisRequested() { chartAnalysisDialog.refreshData(); chartAnalysisDialog.show() }
                function onChartAnalysisChanged() { chartAnalysisDialog.refreshData() }
                function onPatternFinderChanged() { patternFinderDialog.refreshData() }
                function onBatchInputLoaded(text) { batchPasteArea.text = text }
                function onBatchImportReady() { batchReviewDialog.open() }
                function onBatchImportCompleted() { batchReviewDialog.close() }
                function onPlaylistArrangeChanged() {
                    playlistArrangeCombo.currentIndex = bridge.playlistArrangeIndex
                }
                function onPlaylistChanged() {
                    playlistNameField.text = bridge.currentPlaylistName
                    descriptionField.text = bridge.currentPlaylistDescription
                }
                function onCatalogViewReset() {
                    Qt.callLater(function() {
                        songList.positionViewAtBeginning()
                        songList.contentY = songList.originY
                    })
                }
                function onSearchResetRequested() {
                    searchDebounce.stop()
                    if (searchField.text !== "") {
                        searchField.suppressSearchDebounce = true
                        searchField.text = ""
                        searchField.suppressSearchDebounce = false
                    }
                }
                function onFilterControlsReset() {
                    platformFilterCombo.currentIndex = 0
                    versionFilterCombo.currentIndex = 0
                    categoryFilterCombo.currentIndex = 0
                }
            }

            // Slim red activity runner, shown only while the bridge is busy.
            Item {
                id: activityBounceTrack
                Layout.fillWidth: true
                Layout.preferredHeight: 5
                visible: bridge.isBusy
                clip: true

                Rectangle {
                    anchors.fill: parent
                    color: "#000000"
                }

                Rectangle {
                    id: activityBounceSegment
                    width: Math.min(120, Math.max(42, activityBounceTrack.width * 0.16))
                    height: 3
                    y: Math.round((activityBounceTrack.height - height) / 2)
                    x: 0
                    color: window.taikoRed
                }

                SequentialAnimation {
                    running: bridge.isBusy
                    loops: Animation.Infinite
                    NumberAnimation {
                        target: activityBounceSegment
                        property: "x"
                        from: 0
                        to: Math.max(0, activityBounceTrack.width - activityBounceSegment.width)
                        duration: 850
                        easing.type: Easing.InOutSine
                    }
                    NumberAnimation {
                        target: activityBounceSegment
                        property: "x"
                        from: Math.max(0, activityBounceTrack.width - activityBounceSegment.width)
                        to: 0
                        duration: 850
                        easing.type: Easing.InOutSine
                    }
                }
            }

            // Status / diagnostics footer
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 62
                color: window.panel
                border.color: window.line
                border.width: 1
                ColumnLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 12
                    anchors.rightMargin: 12
                    anchors.topMargin: 6
                    anchors.bottomMargin: 6
                    spacing: 3
                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            Layout.fillWidth: true
                            text: window.statusWithHighlightedLibraryCount(bridge.status)
                            textFormat: Text.RichText
                            color: window.textMain
                            font.pixelSize: Math.round(11 * window.baseFontScale)
                            elide: Text.ElideRight
                        }
                        Text {
                            text: bridge.isBusy ? "WORKING" : "LOCAL DATA"
                            color: bridge.isBusy ? window.coral : window.blue
                            font.pixelSize: Math.round(12 * window.baseFontScale)
                            font.bold: true
                            font.letterSpacing: 0.8
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        text: window.summaryWithHighlightedTjaCount(bridge.summary)
                        textFormat: Text.RichText
                        color: window.muted
                        font.pixelSize: Math.round(10 * window.baseFontScale)
                        elide: Text.ElideRight
                    }
                }
            }
        }
    }
}
