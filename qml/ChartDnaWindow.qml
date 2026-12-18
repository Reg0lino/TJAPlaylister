import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Window {
        id: chartAnalysisDialog
        property var backend
        property var hostWindow
        property bool allowClose: false
        visible: false
        title: "Chart DNA"
        transientParent: hostWindow
        modality: Qt.NonModal
        flags: Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint | Qt.WindowCloseButtonHint | Qt.WindowMinMaxButtonsHint
        color: "#080808"
        width: hostWindow ? Math.min(1120, Math.max(900, hostWindow.width - 200)) : 1080
        height: hostWindow ? Math.min(780, Math.max(620, hostWindow.height - 140)) : 700
        minimumWidth: 880
        minimumHeight: 600
        x: hostWindow ? Math.round(hostWindow.x + (hostWindow.width - width) / 2) : 80
        y: hostWindow ? Math.round(hostWindow.y + (hostWindow.height - height) / 2) : 80

        property var records: []
        property int sourceIndex: 0
        property int courseIndex: 0
        property int scopeIndex: 0
        property int patternKindIndex: 0
        property int meterThresholdPercent: 20
        property string selectedPatternSignature: ""
        property var selectedRecord: records.length > sourceIndex ? records[sourceIndex] : null
        property var courseList: selectedRecord && selectedRecord.analysis ? selectedRecord.analysis.courses : []
        property var selectedCourse: courseList.length > courseIndex ? courseList[courseIndex] : null
        property var emptyMetrics: ({
            notes: { total_hits: 0, small_don: 0, small_ka: 0, big_don: 0, big_ka: 0, don_ratio: 0, ka_ratio: 0, big_ratio: 0 },
            density: { average_nps: null, average_measure_nps: null, maximum_measure_nps: null },
            streams: { triples: 0, quads: 0, longest_run: 0, long_stream_count: 0, triple_patterns: ({}), quad_patterns: ({}), triple_occurrences: [], quad_occurrences: [] },
            timing: { measure_count: 0, base_bpm: null, final_bpm: null, bpm_changes: 0, scroll_changes: 0, gogo_blocks: 0 },
            meter: { total_bars: 0, signatures: [], three_four_bars: 0, three_four_percentage: 0, odd_meter_bars: 0, odd_meter_percentage: 0, three_four_signatures: [], odd_meter_signatures: [] },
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
                records = JSON.parse(backend.chartAnalysisJson || "[]")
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

        function meterThresholdStatus(value) {
            return Number(value || 0) >= meterThresholdPercent ? "MEETS THRESHOLD" : "BELOW THRESHOLD"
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

        function requestClose() {
            if (backend.chartAnalysisBusy) {
                if (!chartAnalysisCloseConfirm.visible)
                    chartAnalysisCloseConfirm.open()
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
            spacing: 9

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Text {
                        text: "CHART DNA"
                        color: hostWindow.taikoYellow
                        font.pixelSize: Math.round(22 * hostWindow.baseFontScale)
                        font.bold: true
                        font.letterSpacing: 1
                    }
                    Text {
                        Layout.fillWidth: true
                        text: chartAnalysisDialog.selectedRecord && chartAnalysisDialog.selectedRecord.analysis
                              ? (chartAnalysisDialog.selectedRecord.analysis.metadata.title || "UNTITLED CHART")
                                + (chartAnalysisDialog.selectedRecord.analysis.metadata.artist_candidate ? "  ·  " + chartAnalysisDialog.selectedRecord.analysis.metadata.artist_candidate : "")
                              : "SINGLE-SONG CHART ANALYSIS"
                        color: hostWindow.textSecondary
                        font.pixelSize: Math.round(14 * hostWindow.baseFontScale)
                        elide: Text.ElideRight
                    }
                }
                Text {
                    Layout.maximumWidth: 280
                    text: backend.chartAnalysisStatus
                    color: hostWindow.textSecondary
                    font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                    horizontalAlignment: Text.AlignRight
                    elide: Text.ElideRight
                }

            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 9
                visible: chartAnalysisDialog.records.length > 1
                Text { text: "PHYSICAL FILE"; color: hostWindow.textSecondary; font.pixelSize: Math.round(12 * hostWindow.baseFontScale); font.bold: true }
                ComboBox {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 38
                    font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                    model: chartAnalysisDialog.records.map(function(item) { return item.source_path })
                    currentIndex: chartAnalysisDialog.sourceIndex
                    onActivated: function(index) {
                        chartAnalysisDialog.sourceIndex = index
                        chartAnalysisDialog.courseIndex = 0
                        chartAnalysisDialog.scopeIndex = 0
                        chartAnalysisDialog.selectedPatternSignature = ""
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 9
                visible: chartAnalysisDialog.records.length > 0
                Text { text: "COURSE"; color: hostWindow.textSecondary; font.pixelSize: Math.round(12 * hostWindow.baseFontScale); font.bold: true }
                ComboBox {
                    Layout.preferredWidth: 230
                    Layout.preferredHeight: 38
                    font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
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
                Text { text: "CHART PATH"; color: hostWindow.textSecondary; font.pixelSize: Math.round(12 * hostWindow.baseFontScale); font.bold: true }
                ComboBox {
                    id: chartAnalysisBranchScopeCombo
                    Layout.fillWidth: true
                    Layout.preferredHeight: 38
                    font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                    model: chartAnalysisDialog.scopeChoices.map(function(item) { return item.label })
                    currentIndex: chartAnalysisDialog.scopeIndex
                    onActivated: function(index) {
                        chartAnalysisDialog.scopeIndex = index
                        chartAnalysisDialog.selectedPatternSignature = ""
                    }
                    visible: chartAnalysisDialog.scopeChoices.length > 1
                }
                Text {
                    visible: chartAnalysisDialog.scopeChoices.length <= 1 && chartAnalysisDialog.scopeChoices.length > 0
                    text: chartAnalysisDialog.scopeChoices.length ? chartAnalysisDialog.scopeChoices[0].label : ""
                    color: hostWindow.textMain
                    font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                }
            }

            ProgressBar {
                Layout.fillWidth: true
                visible: backend.chartAnalysisBusy
                from: 0
                to: Math.max(1, backend.chartAnalysisProgressTotal)
                value: backend.chartAnalysisProgress
            }
            Text {
                Layout.fillWidth: true
                visible: backend.chartAnalysisError.length > 0
                text: backend.chartAnalysisError
                color: hostWindow.taikoRed
                font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                wrapMode: Text.WordWrap
            }
            Text {
                Layout.fillWidth: true
                visible: chartAnalysisDialog.selectedRecord && chartAnalysisDialog.selectedRecord.error.length > 0
                text: chartAnalysisDialog.selectedRecord ? chartAnalysisDialog.selectedRecord.error : ""
                color: hostWindow.taikoRed
                font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                wrapMode: Text.WordWrap
            }

            ScrollView {
                id: chartAnalysisDetailsScroll
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 260
                clip: true
                contentWidth: availableWidth
                ScrollBar.vertical.policy: ScrollBar.AsNeeded
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                ColumnLayout {
                    width: chartAnalysisDetailsScroll.availableWidth
                    spacing: 12
                    visible: chartAnalysisDialog.selectedRecord && chartAnalysisDialog.selectedRecord.analysis !== null

                    Text {
                        Layout.fillWidth: true
                        text: chartAnalysisDialog.selectedCourse
                              ? "LEVEL " + (chartAnalysisDialog.selectedCourse.level === null ? "?" : chartAnalysisDialog.selectedCourse.level)
                                + "  ·  " + (chartAnalysisDialog.selectedCourse.has_branches ? chartAnalysisDialog.selectedCourse.branch_sections.length + " BRANCH SECTION(S)" : "UNBRANCHED")
                                + "  ·  " + (chartAnalysisDialog.selectedScope ? chartAnalysisDialog.selectedScope.label : "")
                              : "NO COURSE DATA"
                        color: hostWindow.textSecondary
                        font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                        wrapMode: Text.WordWrap
                    }
                    Text {
                        Layout.fillWidth: true
                        text: "OVERVIEW  ·  " + chartAnalysisDialog.metrics.notes.total_hits + " HITS"
                              + "    ·    AVERAGE " + (chartAnalysisDialog.metrics.density.average_nps === null ? "—" : Number(chartAnalysisDialog.metrics.density.average_nps).toFixed(2) + " NPS")
                              + "    ·    TRIPLES " + chartAnalysisDialog.metrics.streams.triples
                              + "    ·    QUADS " + chartAnalysisDialog.metrics.streams.quads
                        color: hostWindow.textBright
                        font.pixelSize: Math.round(16 * hostWindow.baseFontScale)
                        font.bold: true
                        wrapMode: Text.WordWrap
                    }
                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: hostWindow.line }

                    Text { text: "AUTOMATIC CHART TAGS"; color: hostWindow.taikoYellow; font.bold: true; font.pixelSize: Math.round(15 * hostWindow.baseFontScale) }
                    Flow {
                        id: chartAnalysisTagList
                        Layout.fillWidth: true
                        spacing: 8
                        Repeater {
                            model: chartAnalysisDialog.tagList
                            delegate: Text {
                                text: modelData.group + "  /  " + modelData.label
                                color: hostWindow.textMain
                                font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                                font.bold: true
                                ToolTip.text: modelData.group + " · " + modelData.reason
                                ToolTip.visible: tagHover.hovered
                                ToolTip.delay: 250
                                HoverHandler { id: tagHover }
                            }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 5
                        Repeater {
                            model: chartAnalysisDialog.tagList
                            delegate: Text {
                                Layout.fillWidth: true
                                text: modelData.group + " / " + modelData.label + " — " + modelData.reason
                                color: hostWindow.textSecondary
                                wrapMode: Text.WordWrap
                                font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            text: "Low / Medium / High density bands will be calibrated against the installed library before being assigned. Density Peaks is measured relative to this chart's own average."
                            color: hostWindow.muted
                            wrapMode: Text.WordWrap
                            font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: chartAnalysisDialog.tagList.length === 0
                            text: "No descriptive tags meet the current evidence rules for this path."
                            color: hostWindow.muted
                            font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                        }
                    }

                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: hostWindow.line }
                    Text { text: "TIME SIGNATURE MIX"; color: hostWindow.taikoYellow; font.bold: true; font.pixelSize: Math.round(15 * hostWindow.baseFontScale) }
                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            Layout.fillWidth: true
                            text: "Minimum usage threshold"
                            color: hostWindow.textSecondary
                            font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                        }
                        Slider {
                            id: chartAnalysisMeterThresholdSlider
                            Layout.preferredWidth: 210
                            from: 1
                            to: 100
                            stepSize: 1
                            value: chartAnalysisDialog.meterThresholdPercent
                            onMoved: chartAnalysisDialog.meterThresholdPercent = Math.round(value)
                        }
                        Text {
                            Layout.preferredWidth: 46
                            text: chartAnalysisDialog.meterThresholdPercent + "%"
                            color: hostWindow.textBright
                            font.bold: true
                            font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        text: "3/4 use  " + chartAnalysisDialog.metrics.meter.three_four_bars + "/" + chartAnalysisDialog.metrics.meter.total_bars + " bars  ·  " + Number(chartAnalysisDialog.metrics.meter.three_four_percentage || 0).toFixed(1) + "%  ·  " + chartAnalysisDialog.meterThresholdStatus(chartAnalysisDialog.metrics.meter.three_four_percentage)
                        color: Number(chartAnalysisDialog.metrics.meter.three_four_percentage || 0) >= chartAnalysisDialog.meterThresholdPercent ? hostWindow.taikoYellow : hostWindow.textSecondary
                        font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                        wrapMode: Text.WordWrap
                    }
                    Text {
                        Layout.fillWidth: true
                        text: "Odd-meter use  " + chartAnalysisDialog.metrics.meter.odd_meter_bars + "/" + chartAnalysisDialog.metrics.meter.total_bars + " bars  ·  " + Number(chartAnalysisDialog.metrics.meter.odd_meter_percentage || 0).toFixed(1) + "%  ·  " + chartAnalysisDialog.meterThresholdStatus(chartAnalysisDialog.metrics.meter.odd_meter_percentage)
                        color: Number(chartAnalysisDialog.metrics.meter.odd_meter_percentage || 0) >= chartAnalysisDialog.meterThresholdPercent ? hostWindow.taikoYellow : hostWindow.textSecondary
                        font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                        wrapMode: Text.WordWrap
                    }
                    Repeater {
                        model: chartAnalysisDialog.metrics.meter.signatures || []
                        delegate: Text {
                            Layout.fillWidth: true
                            text: modelData.signature + "  ·  " + modelData.bars + " bars  ·  " + Number(modelData.percentage || 0).toFixed(1) + "%" + (modelData.family === "three_four" ? "  [3/4]" : modelData.family === "odd" ? "  [ODD]" : "")
                            color: hostWindow.muted
                            font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                            wrapMode: Text.WordWrap
                        }
                    }

                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: hostWindow.line }
                    Text { text: "NOTE BREAKDOWN"; color: hostWindow.taikoYellow; font.bold: true; font.pixelSize: Math.round(15 * hostWindow.baseFontScale) }
                    Text {
                        Layout.fillWidth: true
                        text: "Small Don  " + chartAnalysisDialog.metrics.notes.small_don
                              + "     Small Ka  " + chartAnalysisDialog.metrics.notes.small_ka
                              + "     Big Don  " + chartAnalysisDialog.metrics.notes.big_don
                              + "     Big Ka  " + chartAnalysisDialog.metrics.notes.big_ka
                              + "     Don share  " + Math.round((chartAnalysisDialog.metrics.notes.don_ratio || 0) * 100) + "%"
                              + "     Ka share  " + Math.round((chartAnalysisDialog.metrics.notes.ka_ratio || 0) * 100) + "%"
                        color: hostWindow.textMain
                        font.pixelSize: Math.round(14 * hostWindow.baseFontScale)
                        wrapMode: Text.WordWrap
                    }

                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: hostWindow.line }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { Layout.fillWidth: true; text: "PATTERN EXPLORER"; color: hostWindow.taikoYellow; font.bold: true; font.pixelSize: Math.round(15 * hostWindow.baseFontScale) }
                        ComboBox {
                            id: chartAnalysisPatternKindCombo
                            Layout.preferredWidth: 145
                            Layout.preferredHeight: 36
                            font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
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
                        spacing: 10
                        Repeater {
                            model: chartAnalysisDialog.patternRows()
                            delegate: Text {
                                property bool activePattern: modelData.signature === chartAnalysisDialog.activePatternSignature()
                                text: modelData.signature + "  ×" + modelData.count
                                color: activePattern ? hostWindow.taikoYellow : hostWindow.textMain
                                font.pixelSize: Math.round(14 * hostWindow.baseFontScale)
                                font.bold: activePattern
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
                        text: "No overlapping patterns of this length were detected in the selected chart path."
                        color: hostWindow.muted
                        font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                    }
                    Text {
                        Layout.fillWidth: true
                        text: "PATTERN OCCURRENCES  ·  " + chartAnalysisDialog.activePatternSignature()
                        color: hostWindow.taikoYellow
                        font.bold: true
                        font.pixelSize: Math.round(14 * hostWindow.baseFontScale)
                    }
                    Repeater {
                        model: chartAnalysisDialog.occurrenceRows()
                        delegate: ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 3
                            Text {
                                Layout.fillWidth: true
                                text: chartAnalysisDialog.locationText(modelData.start_measure, modelData.start_slot)
                                      + "  →  " + chartAnalysisDialog.locationText(modelData.end_measure, modelData.end_slot)
                                      + "    ·    Beat " + modelData.start_beat + "–" + modelData.end_beat
                                color: hostWindow.textMain
                                font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                                font.bold: true
                            }
                            Text {
                                Layout.fillWidth: true
                                text: chartAnalysisDialog.intervalText(modelData)
                                color: hostWindow.textSecondary
                                wrapMode: Text.WordWrap
                                font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                            }
                            Text {
                                Layout.fillWidth: true
                                text: "Context  " + chartAnalysisDialog.contextText(modelData)
                                color: hostWindow.muted
                                wrapMode: Text.WordWrap
                                font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                            }
                            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: "#242424" }
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        visible: chartAnalysisDialog.occurrenceRows().length === 0 && chartAnalysisDialog.patternRows().length > 0
                        text: "No occurrence locations are available for this pattern in the selected chart path."
                        color: hostWindow.muted
                        font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                    }
                    Text {
                        Layout.fillWidth: true
                        visible: chartAnalysisDialog.occurrenceRows().length >= 50
                        text: "Showing the first 50 occurrences. The per-chart JSON record retains the full list."
                        color: hostWindow.muted
                        font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                    }

                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: hostWindow.line }
                    Text { text: "STREAMS & DENSITY"; color: hostWindow.taikoYellow; font.bold: true; font.pixelSize: Math.round(15 * hostWindow.baseFontScale) }
                    Text {
                        Layout.fillWidth: true
                        text: "Longest run  " + chartAnalysisDialog.metrics.streams.longest_run
                              + "     Long streams  " + chartAnalysisDialog.metrics.streams.long_stream_count
                              + "     Average measure NPS  " + (chartAnalysisDialog.metrics.density.average_measure_nps === null ? "—" : chartAnalysisDialog.metrics.density.average_measure_nps)
                              + "     Maximum measure NPS  " + (chartAnalysisDialog.metrics.density.maximum_measure_nps === null ? "—" : chartAnalysisDialog.metrics.density.maximum_measure_nps)
                              + "     Measures  " + chartAnalysisDialog.metrics.timing.measure_count
                        color: hostWindow.textMain
                        wrapMode: Text.WordWrap
                        font.pixelSize: Math.round(14 * hostWindow.baseFontScale)
                    }

                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: hostWindow.line }

                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: hostWindow.line }
                    Text { text: "DENSE PASSAGES  ·  1.75× AVERAGE MEASURE NPS"; color: hostWindow.taikoYellow; font.bold: true; font.pixelSize: Math.round(15 * hostWindow.baseFontScale) }
                    Repeater {
                        model: chartAnalysisDialog.metrics.density.dense_passages || []
                        delegate: ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 3
                            Text {
                                Layout.fillWidth: true
                                text: "MEASURES " + modelData.start_measure + (modelData.end_measure !== modelData.start_measure ? "–" + modelData.end_measure : "")
                                      + "  ·  " + modelData.measure_count + " bar(s)  ·  " + modelData.hits + " hits"
                                color: hostWindow.textMain
                                font.bold: true
                                font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                            }
                            Text {
                                Layout.fillWidth: true
                                text: "Average " + Number(modelData.average_nps || 0).toFixed(2) + " NPS  ·  Peak " + Number(modelData.peak_nps || 0).toFixed(2)
                                      + " NPS at measure " + modelData.peak_measure + "  ·  " + Number(modelData.duration_seconds || 0).toFixed(2) + " sec"
                                color: hostWindow.textSecondary
                                wrapMode: Text.WordWrap
                                font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                            }
                            Text {
                                Layout.fillWidth: true
                                visible: Number(modelData.gogo_measure_count || 0) > 0
                                text: "Includes Go-Go in " + modelData.gogo_measure_count + " of " + modelData.measure_count + " measure(s)."
                                color: hostWindow.muted
                                font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                            }
                            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: "#242424" }
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        visible: (chartAnalysisDialog.metrics.density.dense_passages || []).length === 0
                        text: "No measures reach 1.75× this chart's average measure NPS."
                        color: hostWindow.muted
                        wrapMode: Text.WordWrap
                        font.pixelSize: Math.round(12 * hostWindow.baseFontScale)
                    }

                    Text { text: "MECHANICS & TIMING"; color: hostWindow.taikoYellow; font.bold: true; font.pixelSize: Math.round(15 * hostWindow.baseFontScale) }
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
                        color: hostWindow.textMain
                        wrapMode: Text.WordWrap
                        font.pixelSize: Math.round(14 * hostWindow.baseFontScale)
                    }
                    Text {
                        Layout.fillWidth: true
                        visible: chartAnalysisDialog.selectedScope && chartAnalysisDialog.selectedScope.warnings && chartAnalysisDialog.selectedScope.warnings.length > 0
                        text: chartAnalysisDialog.selectedScope ? ("PARSER NOTES\n" + chartAnalysisDialog.selectedScope.warnings.join("\n")) : ""
                        color: hostWindow.muted
                        wrapMode: Text.WordWrap
                        font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                    }
                }
            }

            Text {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: !backend.chartAnalysisBusy && chartAnalysisDialog.records.length === 0 && backend.chartAnalysisError.length === 0
                text: "No analysis results were returned. Check that this card still has an installed TJA file."
                color: hostWindow.textSecondary
                wrapMode: Text.WordWrap
                font.pixelSize: Math.round(14 * hostWindow.baseFontScale)
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Text {
                    Layout.fillWidth: true
                    text: chartAnalysisDialog.records.length > 0
                          ? chartAnalysisDialog.records.filter(function(item) { return item.cached }).length + " cached · "
                            + chartAnalysisDialog.records.filter(function(item) { return !item.cached && !item.error }).length + " newly analyzed"
                          : "Analysis is read-only; source TJA files are never modified."
                    color: hostWindow.textSecondary
                    font.pixelSize: Math.round(13 * hostWindow.baseFontScale)
                    wrapMode: Text.WordWrap
                }
                DnaFlatButton {
                    hostWindow: chartAnalysisDialog.hostWindow
                    text: "DONE"
                    accent: hostWindow.taikoYellow
                    implicitWidth: 92
                    implicitHeight: 38
                    onClicked: chartAnalysisDialog.requestClose()
                }
            }
        }
        onClosing: function(closeEvent) {
            if (allowClose) {
                allowClose = false
                return
            }
            if (backend.chartAnalysisBusy) {
                closeEvent.accepted = false
                if (!chartAnalysisCloseConfirm.visible)
                    chartAnalysisCloseConfirm.open()
            }
        }
        onVisibleChanged: if (visible) refreshData()
        Dialog {
        id: chartAnalysisCloseConfirm
        modal: true
        title: ""
        anchors.centerIn: parent
        width: Math.min(520, hostWindow.width - 48)
        padding: 18
        background: Rectangle { color: "#080808"; border.color: hostWindow.taikoYellow; border.width: 2; radius: 0 }
        contentItem: ColumnLayout {
            spacing: 12
            Text { text: "CHART ANALYSIS IN PROGRESS"; color: hostWindow.taikoYellow; font.pixelSize: Math.round(19 * hostWindow.baseFontScale); font.bold: true }
            Text {
                Layout.fillWidth: true
                text: "This song's CHART DNA analysis is still running. Closing this window will not cancel the analysis; it will continue in the background."
                color: hostWindow.textMain
                font.pixelSize: Math.round(14 * hostWindow.baseFontScale)
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                DnaFlatButton {
                    hostWindow: chartAnalysisDialog.hostWindow
                    text: "KEEP OPEN"; accent: hostWindow.blue; onClicked: chartAnalysisCloseConfirm.close() }
                DnaFlatButton {
                    hostWindow: chartAnalysisDialog.hostWindow
                    text: "CLOSE WINDOW"; accent: hostWindow.taikoYellow; onClicked: { chartAnalysisCloseConfirm.close(); chartAnalysisDialog.allowClose = true; chartAnalysisDialog.close() } }
            }
        }
    }

    Shortcut {
        sequence: "Escape"
        context: Qt.WindowShortcut
        enabled: !chartAnalysisCloseConfirm.visible
        onActivated: chartAnalysisDialog.requestClose()
    }
}
