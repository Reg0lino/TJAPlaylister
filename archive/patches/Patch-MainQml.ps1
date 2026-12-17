Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$baseDir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$qmlPath = Join-Path $baseDir "qml\Main.qml"

if (-not (Test-Path -LiteralPath $qmlPath)) {
    throw "Could not find qml\Main.qml at: $qmlPath. Run this script from the TJAPlaylister repo root."
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$raw = [System.IO.File]::ReadAllText($qmlPath, $utf8NoBom)
$usesCrlf = $raw.Contains("`r`n")
$text = $raw.Replace("`r`n", "`n")

$uSearch   = [char]0x2315
$uEllipsis = [char]0x2026
$uTimes    = [char]0x00D7
$uArrow    = [char]0x2192
$uDot      = [char]0x00B7
$uPlay     = [char]0x25B6
$uFolder   = [char]::ConvertFromUtf32(0x1F4C2)

function Replace-ExactOnce {
    param(
        [string]$Source,
        [string]$Old,
        [string]$New,
        [string]$Label
    )
    $oldNorm = $Old.Replace("`r`n", "`n")
    $newNorm = $New.Replace("`r`n", "`n")
    $idx = $Source.IndexOf($oldNorm, [System.StringComparison]::Ordinal)
    if ($idx -lt 0) {
        throw "Patch anchor not found for: $Label"
    }
    $secondIdx = $Source.IndexOf($oldNorm, $idx + $oldNorm.Length, [System.StringComparison]::Ordinal)
    if ($secondIdx -ge 0) {
        throw "Patch anchor matched multiple times for: $Label"
    }
    return $Source.Substring(0, $idx) + $newNorm + $Source.Substring($idx + $oldNorm.Length)
}

# 1a-1. Insert batchSelectionWarning dialog before batchInputDialog (if not already present)
if (-not $text.Contains("id: batchSelectionWarning")) {
    $old1a1 = @'
    Dialog {
        id: batchInputDialog
'@
    $new1a1 = @'
    Dialog {
        id: batchSelectionWarning
        modal: true
        title: "Uncheck current selections?"
        standardButtons: Dialog.Yes | Dialog.Cancel
        anchors.centerIn: parent
        width: Math.min(500, window.width - 40)
        background: Rectangle { color: "#17090b"; border.color: window.taikoRed; border.width: 2; radius: 0 }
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
'@
    $text = Replace-ExactOnce -Source $text -Old $old1a1 -New $new1a1 -Label "batchSelectionWarning dialog"
}

# 1a-2. Update batchInputDialog description text if still on old wording
$oldDesc = "The importer scans the entire installed Songs folder every time."
if ($text.Contains($oldDesc)) {
    $text = Replace-ExactOnce -Source $text -Old $oldDesc -New "Matches directly against your indexed song catalog." -Label "batchInputDialog description"
}

# 1b. Update SCAN & MATCH button in batchInputDialog
if (-not $text.Contains("batchSelectionWarning.open()")) {
    $old1bScan = @"
                FlatButton {
                    text: bridge.isBusy ? "SCANNING$uEllipsis" : "SCAN & MATCH"
                    accent: window.taikoRed
                    enabled: !bridge.isBusy
                    onClicked: {
                        if (bridge.analyzeBatchImport(batchPasteArea.text))
                            batchInputDialog.close()
                    }
                }
"@
    $old1bMatch = @"
                FlatButton {
                    text: bridge.isBusy ? "MATCHING$uEllipsis" : "MATCH TITLES"
                    accent: window.taikoRed
                    enabled: !bridge.isBusy
                    onClicked: {
                        if (bridge.analyzeBatchImport(batchPasteArea.text))
                            batchInputDialog.close()
                    }
                }
"@
    $new1b = @"
                FlatButton {
                    text: bridge.isBusy ? "MATCHING$uEllipsis" : "MATCH TITLES"
                    accent: window.taikoRed
                    enabled: !bridge.isBusy
                    onClicked: {
                        if (bridge.selectedCount > 0)
                            batchSelectionWarning.open()
                        else if (bridge.analyzeBatchImport(batchPasteArea.text))
                            batchInputDialog.close()
                    }
                }
"@
    if ($text.Contains("SCAN & MATCH")) {
        $text = Replace-ExactOnce -Source $text -Old $old1bScan -New $new1b -Label "batchInputDialog match button (from SCAN & MATCH)"
    } else {
        $text = Replace-ExactOnce -Source $text -Old $old1bMatch -New $new1b -Label "batchInputDialog match button (from MATCH TITLES)"
    }
}

# 2a. Add scrollbar & smooth fast wheel scrolling to batchReviewList
if (-not $text.Contains("batchReviewList.contentY")) {
    $old2a = @'
                ListView {
                    id: batchReviewList
                    anchors.fill: parent
                    anchors.margins: 5
                    clip: true
                    spacing: 2
                    model: batchReviewModel
'@
    $new2a = @'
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
                        background: Rectangle { color: "#020304" }
                        contentItem: Rectangle {
                            implicitWidth: 5
                            color: parent.pressed ? "#7f2428" : parent.hovered ? "#3d454d" : "#22282e"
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
'@
    $text = Replace-ExactOnce -Source $text -Old $old2a -New $new2a -Label "batchReviewList wheel handler"
}

# 2b. Remove ALREADY STAGED status and add folder button to candidate rows
if (-not $text.Contains('text: !model.selectable ? "NO PLAYLIST HASH" : model.match_score + "% MATCH"')) {
    $old2b = @'
                                ColumnLayout {
                                    Layout.preferredWidth: 116
                                    spacing: 3
                                    Text {
                                        Layout.fillWidth: true
                                        text: model.match_label
                                        color: model.match_label.indexOf("Exact") === 0 ? window.blue : "#E5BC71"
                                        font.pixelSize: Math.round(9 * window.baseFontScale)
                                        font.bold: true
                                        wrapMode: Text.WordWrap
                                        horizontalAlignment: Text.AlignRight
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        text: model.already_added ? "ALREADY STAGED" : !model.selectable ? "NO PLAYLIST HASH" : model.match_score + "% MATCH"
                                        color: model.already_added ? window.muted : !model.selectable ? window.coral : window.muted
                                        font.pixelSize: Math.round(8 * window.baseFontScale)
                                        horizontalAlignment: Text.AlignRight
                                    }
                                }
'@
    $new2b = @"
                                ColumnLayout {
                                    Layout.preferredWidth: 116
                                    spacing: 3
                                    Text {
                                        Layout.fillWidth: true
                                        text: model.match_label
                                        color: model.match_label.indexOf("Exact") === 0 ? window.blue : "#E5BC71"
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
                                    glyph: "$uFolder"
                                    accent: "#8b7448"
                                    enabled: model.identity.length > 0
                                    ToolTip.text: "Open the folder containing this TJA chart"
                                    onClicked: bridge.openSongFolder(model.identity)
                                }
"@
    $text = Replace-ExactOnce -Source $text -Old $old2b -New $new2b -Label "batchReviewDialog candidate status & folder button"
}

# 2c. Update batchReviewDialog footer counter and confirm button
if (-not $text.Contains("bridge.applyBatchImportSelections()")) {
    $old2c = @"
                Text {
                    text: bridge.batchSelectedCount + " SELECTED"
                    color: window.blue
                    font.pixelSize: Math.round(10 * window.baseFontScale)
                    font.bold: true
                }
                FlatButton {
                    text: "ADD TO PLAYLIST  $uArrow"
                    accent: window.taikoRed
                    onClicked: bridge.addBatchImportSelections()
                }
"@
    $new2c = @"
                Text {
                    text: bridge.batchAutoMatchCount > 0
                          ? (bridge.batchSelectedCount + " REVIEW SELECTED  $uDot  " + bridge.batchAutoMatchCount + " EXACT QUEUED")
                          : (bridge.batchSelectedCount + " SELECTED")
                    color: window.blue
                    font.pixelSize: Math.round(10 * window.baseFontScale)
                    font.bold: true
                }
                FlatButton {
                    text: "POPULATE BROWSER  $uArrow"
                    accent: window.taikoRed
                    onClicked: bridge.applyBatchImportSelections()
                }
"@
    $text = Replace-ExactOnce -Source $text -Old $old2c -New $new2c -Label "batchReviewDialog footer button"
}

# 3. Add reset button inside searchField
if (-not $text.Contains("id: searchResetButton")) {
    $old3 = @"
                        DarkField {
                            id: searchField
                            Layout.fillWidth: true
                            placeholderText: "$uSearch   Search title, artist, genre, version or folder$uEllipsis"
                            onTextChanged: searchDebounce.restart()
                            ToolTip.text: "Search activates after 3 characters. Matches title, subtitle, genre, folder and ESE version metadata."
                        }
"@
    $new3 = @"
                        DarkField {
                            id: searchField
                            Layout.fillWidth: true
                            property bool suppressSearchDebounce: false
                            placeholderText: bridge.batchFilterActive
                                ? "$uSearch   Type 3+ characters to search full catalog (clears batch)$uEllipsis"
                                : "$uSearch   Search title, artist, genre, version or folder$uEllipsis"
                            rightPadding: searchResetButton.visible ? 38 : 10
                            onTextChanged: {
                                if (!suppressSearchDebounce)
                                    searchDebounce.restart()
                            }
                            ToolTip.text: "Search activates after 3 characters (and clears any active batch view). Use $uTimes to reset search and batch results."

                            Rectangle {
                                id: searchResetButton
                                z: 2
                                visible: searchField.text.length > 0 || bridge.batchFilterActive
                                anchors.right: parent.right
                                anchors.rightMargin: 6
                                anchors.verticalCenter: parent.verticalCenter
                                width: 26
                                height: 26
                                color: resetMouse.containsMouse ? "#251619" : "#101519"
                                border.color: resetMouse.containsMouse ? window.taikoRed : window.line
                                border.width: 1

                                Text {
                                    anchors.centerIn: parent
                                    text: "$uTimes"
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
"@
    $text = Replace-ExactOnce -Source $text -Old $old3 -New $new3 -Label "searchField reset button"
}

# 4. Update catalog subheader for batch results state
if (-not $text.Contains("BATCH RESULTS")) {
    $old4 = @"
                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: "BROWSE ALL INSTALLED TJA FILES"; color: window.blue; font.pixelSize: Math.round(9 * window.baseFontScale); font.bold: true; font.letterSpacing: 1 }
                            Item { Layout.fillWidth: true }
                            Text { text: "CHECK TO ADD  $uDot  $uPlay PLAYS AUDIO"; color: window.muted; font.pixelSize: Math.round(9 * window.baseFontScale) }
                        }
"@
    $new4 = @"
                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: bridge.batchFilterActive
                                      ? ("BATCH RESULTS $uDot " + bridge.visibleCount + " OF " + bridge.batchMatchTotalCount + " SHOWN")
                                      : "BROWSE ALL INSTALLED TJA FILES"
                                color: bridge.batchFilterActive ? window.coral : window.blue
                                font.pixelSize: Math.round(9 * window.baseFontScale)
                                font.bold: true
                                font.letterSpacing: 1
                            }
                            Item { Layout.fillWidth: true }
                            Text { text: "CHECK TO ADD  $uDot  $uPlay PLAYS AUDIO"; color: window.muted; font.pixelSize: Math.round(9 * window.baseFontScale) }
                        }
"@
    $text = Replace-ExactOnce -Source $text -Old $old4 -New $new4 -Label "catalog batch results subheader"
}

# 5. Handle onSearchResetRequested in Connections
if (-not $text.Contains("function onSearchResetRequested()")) {
    $old5 = @'
                function onCatalogViewReset() {
                    Qt.callLater(function() {
                        songList.positionViewAtBeginning()
                        songList.contentY = songList.originY
                    })
                }
'@
    $new5 = @'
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
'@
    $text = Replace-ExactOnce -Source $text -Old $old5 -New $new5 -Label "onSearchResetRequested connection"
}

$backupPath = "$qmlPath.bak"
Copy-Item -LiteralPath $qmlPath -Destination $backupPath -Force

$output = if ($usesCrlf) { $text.Replace("`n", "`r`n") } else { $text }
[System.IO.File]::WriteAllText($qmlPath, $output, $utf8NoBom)

Write-Host "Successfully patched $qmlPath (backup saved to $backupPath)." -ForegroundColor Green