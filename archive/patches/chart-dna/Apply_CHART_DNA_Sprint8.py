#!/usr/bin/env python3
"""Install CHART DNA Sprint 8: branch-aware tag discovery and playlist building."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PATTERN_FINDER = ROOT / "tja_playlister_pattern_finder.py"
QML = ROOT / "qml" / "Main.qml"
TEST_PAYLOADS = (
    "test_tja_playlister_tag_finder.py",
    "test_tja_playlister_tag_finder_ui_contract.py",
)
MARKER = "SPRINT8_TAG_FINDER_VERSION = 1"


class PatchError(RuntimeError):
    pass


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise PatchError(f"Expected exactly one {label} anchor, found {count}.")
    return source.replace(old, new, 1)


def write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    try:
        temp.write_text(content, encoding="utf-8", newline="")
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def patch_pattern_finder(source: str) -> str:
    if MARKER in source:
        return source

    helper = '''SPRINT8_TAG_FINDER_VERSION = 1


def _tag_scope_rows(course: Mapping[str, Any]) -> dict[str, list[Mapping[str, Any]]]:
    """Return derived tags keyed by the same common/branch labels as the index."""
    sections = course.get("branch_sections") or []
    continuation: list[str] = []
    for section in sections:
        branch = str(_mapping(section).get("continuation_clock_branch") or "M").upper()
        if branch not in continuation:
            continuation.append(branch)
    common_label = (
        "SHARED + " + " / ".join(continuation) + " CONTINUATION"
        if sections else "FULL COURSE"
    )
    rows: dict[str, list[Mapping[str, Any]]] = {
        common_label: [item for item in course.get("tags", []) if isinstance(item, Mapping)]
    }
    for section in sections:
        section_data = _mapping(section)
        section_index = section_data.get("index", "?")
        branches = _mapping(section_data.get("branches"))
        for branch_code in BRANCH_ORDER:
            branch = _mapping(branches.get(branch_code))
            if not branch:
                continue
            label = f"SECTION {section_index} · {BRANCH_LABELS[branch_code]}"
            rows[label] = [item for item in branch.get("tags", []) if isinstance(item, Mapping)]
    return rows


'''
    source = replace_once(
        source,
        "INDEX_SCHEMA_VERSION = 1\n",
        "INDEX_SCHEMA_VERSION = 2\n",
        "Pattern Finder index schema version",
    )

    source = replace_once(
        source,
        "def build_pattern_finder_index(results: Iterable[Mapping[str, Any]]) -> dict[str, Any]:\n",
        helper + "def build_pattern_finder_index(results: Iterable[Mapping[str, Any]]) -> dict[str, Any]:\n",
        "Pattern Finder index function",
    )

    source = replace_once(
        source,
        "    total_pattern_occurrences = 0\n",
        "    total_pattern_occurrences = 0\n"
        "    tag_match_buckets: dict[tuple[str, str, str, str], dict[str, Any]] = {}\n"
        "    tag_buckets: dict[tuple[str, str], dict[str, Any]] = {}\n",
        "Pattern Finder index counters",
    )

    source = replace_once(
        source,
        "            level = course.get(\"level\")\n            for scope_label, metrics_value in _scope_rows(course):\n",
        "            level = course.get(\"level\")\n"
        "            tags_by_scope = _tag_scope_rows(course)\n"
        "            for scope_label, metrics_value in _scope_rows(course):\n",
        "course scope loop",
    )

    source = replace_once(
        source,
        "                path_scope_count += 1\n"
        "                density_value = _finite_number(_mapping(metrics.get(\"density\")).get(\"average_nps\"))\n",
        "                path_scope_count += 1\n"
        "                scope_tags = tags_by_scope.get(scope_label, [])\n"
        "                if scope_tags:\n"
        "                    tag_match_key = (\n"
        "                        relative_path.casefold(), str(course_index),\n"
        "                        course_name.casefold(), scope_label.casefold(),\n"
        "                    )\n"
        "                    tag_match = tag_match_buckets.get(tag_match_key)\n"
        "                    if tag_match is None:\n"
        "                        match_id = json.dumps(\n"
        "                            [relative_path, str(course_index), course_name, scope_label],\n"
        "                            ensure_ascii=False, separators=(\",\", \":\"),\n"
        "                        )\n"
        "                        tag_match = {\n"
        "                            \"match_id\": match_id,\n"
        "                            \"source_path\": relative_path,\n"
        "                            \"title\": title,\n"
        "                            \"artist\": artist,\n"
        "                            \"course\": course_name,\n"
        "                            \"course_index\": course_index,\n"
        "                            \"level\": level,\n"
        "                            \"scope\": scope_label,\n"
        "                            \"tags\": {},\n"
        "                        }\n"
        "                        tag_match_buckets[tag_match_key] = tag_match\n"
        "                    for raw_tag in scope_tags:\n"
        "                        tag = _mapping(raw_tag)\n"
        "                        group = str(tag.get(\"group\") or \"Other\")\n"
        "                        label = str(tag.get(\"label\") or \"\")\n"
        "                        if not label:\n"
        "                            continue\n"
        "                        tag_key = (group, label)\n"
        "                        tag_match[\"tags\"].setdefault(tag_key, {\n"
        "                            \"group\": group,\n"
        "                            \"label\": label,\n"
        "                            \"reason\": str(tag.get(\"reason\") or \"\"),\n"
        "                            \"evidence\": dict(_mapping(tag.get(\"evidence\"))),\n"
        "                        })\n"
        "                        tag_bucket = tag_buckets.setdefault(tag_key, {\n"
        "                            \"group\": group,\n"
        "                            \"label\": label,\n"
        "                            \"match_ids\": set(),\n"
        "                            \"source_paths\": set(),\n"
        "                        })\n"
        "                        tag_bucket[\"match_ids\"].add(tag_match_key)\n"
        "                        tag_bucket[\"source_paths\"].add(relative_path.casefold())\n"
        "                density_value = _finite_number(_mapping(metrics.get(\"density\")).get(\"average_nps\"))\n",
        "Pattern Finder per-scope tag aggregation",
    )

    source = replace_once(
        source,
        "    calibration = _calibrate_density_values(density_values)\n    return {\n",
        "    tag_matches: list[dict[str, Any]] = []\n"
        "    for bucket in tag_match_buckets.values():\n"
        "        row = dict(bucket)\n"
        "        row[\"tags\"] = sorted(\n"
        "            row[\"tags\"].values(), key=lambda tag: (str(tag[\"group\"]).casefold(), str(tag[\"label\"]).casefold())\n"
        "        )\n"
        "        tag_matches.append(row)\n"
        "    tag_matches.sort(key=lambda row: (\n"
        "        str(row.get(\"title\") or \"\").casefold(),\n"
        "        str(row.get(\"source_path\") or \"\").casefold(),\n"
        "        str(row.get(\"course_index\", 0)),\n"
        "        str(row.get(\"scope\") or \"\").casefold(),\n"
        "    ))\n"
        "    tag_catalog = [\n"
        "        {\n"
        "            \"group\": bucket[\"group\"],\n"
        "            \"label\": bucket[\"label\"],\n"
        "            \"match_count\": len(bucket[\"match_ids\"]),\n"
        "            \"chart_count\": len(bucket[\"source_paths\"]),\n"
        "        }\n"
        "        for bucket in tag_buckets.values()\n"
        "    ]\n"
        "    tag_catalog.sort(key=lambda row: (\n"
        "        -int(row[\"chart_count\"]), -int(row[\"match_count\"]),\n"
        "        str(row[\"group\"]).casefold(), str(row[\"label\"]).casefold(),\n"
        "    ))\n"
        "\n"
        "    calibration = _calibrate_density_values(density_values)\n"
        "    return {\n",
        "Pattern Finder index return block",
    )

    source = replace_once(
        source,
        "            \"total_pattern_occurrences\": total_pattern_occurrences,\n        },\n        \"density_calibration\": calibration,\n        \"errors\": error_rows[:200],\n        \"patterns\": patterns,\n",
        "            \"total_pattern_occurrences\": total_pattern_occurrences,\n"
        "            \"tag_count\": len(tag_catalog),\n"
        "            \"tag_match_count\": len(tag_matches),\n"
        "        },\n"
        "        \"density_calibration\": calibration,\n"
        "        \"errors\": error_rows[:200],\n"
        "        \"patterns\": patterns,\n"
        "        \"tag_catalog\": tag_catalog,\n"
        "        \"tag_matches\": tag_matches,\n",
        "Pattern Finder index result fields",
    )

    try:
        compile(source, str(PATTERN_FINDER), "exec")
    except SyntaxError as exc:
        raise PatchError(f"The patched Pattern Finder module does not compile: {exc}") from exc
    return source


TAG_FINDER_DIALOG = r'''    Dialog {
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

'''


def patch_qml(source: str) -> str:
    if MARKER in source:
        return source

    source = replace_once(
        source,
        '''                    FlatButton {
                        text: "◎ PATTERN FINDER"
''',
        '''                    FlatButton {
                        text: "◉ TAG FINDER"
                        accent: window.blue
                        enabled: !bridge.isBusy && !bridge.patternFinderBusy
                        ToolTip.text: "Discover charts by CHART DNA tags and combine characteristics with ANY/ALL filtering"
                        onClicked: { tagFinderDialog.chooseDefaultScope(); tagFinderDialog.refreshData(); tagFinderDialog.open() }
                    }
                    FlatButton {
                        text: "◎ PATTERN FINDER"
''',
        "main header Pattern Finder button",
    )

    marker = "    Dialog {\n        id: chartAnalysisDialog\n"
    source = replace_once(
        source,
        marker,
        TAG_FINDER_DIALOG + marker,
        "Chart Analysis dialog insertion point",
    )

    source = replace_once(
        source,
        "import QtQuick.Layouts\n",
        "import QtQuick.Layouts\n// " + MARKER + "\n",
        "QML Sprint 8 version marker",
    )
    return source


TAG_FINDER_TEST = r'''from __future__ import annotations

import json
import unittest
from pathlib import Path

from tja_playlister_pattern_finder import build_pattern_finder_index


def tag(group: str, label: str, reason: str = "Evidence-backed fixture tag") -> dict:
    return {
        "group": group,
        "label": label,
        "reason": reason,
        "evidence": {"fixture_count": 3},
        "rules_version": 2,
    }


def simple_metrics() -> dict:
    return {
        "notes": {"total_hits": 20},
        "density": {"average_nps": 3.0},
        "streams": {"triple_patterns": {}, "quad_patterns": {}},
    }


def result(path: str, *, tags=None, branches=None, title=None) -> dict:
    course = {
        "course": "Oni",
        "course_index": 0,
        "level": 10,
        "common": simple_metrics(),
        "tags": list(tags or []),
        "branch_sections": list(branches or []),
    }
    return {
        "source_path": path,
        "cached": False,
        "error": "",
        "analysis": {
            "metadata": {"title": title or Path(path).stem, "artist_candidate": "Fixture Artist"},
            "courses": [course],
        },
    }


class TagFinderIndexTests(unittest.TestCase):
    def test_common_tags_are_indexed_with_reason_and_evidence(self):
        index = build_pattern_finder_index([result("Pack/Chart.tja", tags=[tag("Rhythm", "Alternating")])])
        self.assertEqual(len(index["tag_catalog"]), 1)
        self.assertEqual(index["tag_catalog"][0]["label"], "Alternating")
        self.assertEqual(index["tag_catalog"][0]["chart_count"], 1)
        match = index["tag_matches"][0]
        self.assertEqual(match["scope"], "FULL COURSE")
        self.assertEqual(match["tags"][0]["reason"], "Evidence-backed fixture tag")
        self.assertEqual(match["tags"][0]["evidence"], {"fixture_count": 3})

    def test_common_and_branch_tags_remain_separate_match_scopes(self):
        branches = [{
            "index": 1,
            "continuation_clock_branch": "M",
            "branches": {
                "N": {"metrics": simple_metrics(), "tags": [tag("Streams", "Long Streams")]},
                "E": {"metrics": simple_metrics(), "tags": [tag("Notes", "Roll-heavy")]},
                "M": {"metrics": simple_metrics(), "tags": [tag("Rhythm", "Alternating")]},
            },
        }]
        index = build_pattern_finder_index([result(
            "Branch.tja", tags=[tag("Mechanics", "Branching")], branches=branches,
        )])
        self.assertEqual(len(index["tag_matches"]), 4)
        scopes = {row["scope"]: row["tags"][0]["label"] for row in index["tag_matches"]}
        self.assertEqual(scopes["SHARED + M CONTINUATION"], "Branching")
        self.assertEqual(scopes["SECTION 1 · NORMAL"], "Long Streams")
        self.assertEqual(scopes["SECTION 1 · EXPERT"], "Roll-heavy")
        self.assertEqual(scopes["SECTION 1 · MASTER"], "Alternating")
        self.assertEqual(len({row["match_id"] for row in index["tag_matches"]}), 4)

    def test_tag_catalog_counts_unique_physical_charts_not_branch_rows(self):
        branch_sections = [{
            "index": 1,
            "continuation_clock_branch": "M",
            "branches": {
                "N": {"metrics": simple_metrics(), "tags": [tag("Streams", "Long Streams")]},
                "M": {"metrics": simple_metrics(), "tags": [tag("Streams", "Long Streams")]},
            },
        }]
        first = result("Pack/A.tja", branches=branch_sections)
        second = result("Pack/B.tja", tags=[tag("Streams", "Long Streams")])
        index = build_pattern_finder_index([first, second])
        entry = next(row for row in index["tag_catalog"] if row["label"] == "Long Streams")
        self.assertEqual(entry["chart_count"], 2)
        self.assertEqual(entry["match_count"], 3)

    def test_tags_for_one_course_scope_are_grouped_without_duplicates(self):
        index = build_pattern_finder_index([result(
            "One.tja",
            tags=[tag("Rhythm", "Alternating"), tag("Rhythm", "Alternating", "second duplicate")],
        )])
        self.assertEqual(len(index["tag_matches"]), 1)
        self.assertEqual(len(index["tag_matches"][0]["tags"]), 1)

    def test_error_files_do_not_create_tag_matches(self):
        bad = {"source_path": "Bad.tja", "cached": False, "analysis": None, "error": "Unreadable"}
        index = build_pattern_finder_index([bad])
        self.assertEqual(index["tag_catalog"], [])
        self.assertEqual(index["tag_matches"], [])
        self.assertEqual(index["summary"]["tag_count"], 0)

    def test_tag_index_is_json_serializable_and_summary_matches_payload(self):
        index = build_pattern_finder_index([result("Chart.tja", tags=[tag("Density", "High Density")])])
        encoded = json.dumps(index, ensure_ascii=False, allow_nan=False)
        self.assertIn("High Density", encoded)
        self.assertEqual(index["schema_version"], 2)
        self.assertEqual(index["summary"]["tag_count"], len(index["tag_catalog"]))
        self.assertEqual(index["summary"]["tag_match_count"], len(index["tag_matches"]))


if __name__ == "__main__":
    unittest.main()
'''


TAG_FINDER_UI_TEST = r'''from __future__ import annotations

import unittest
from pathlib import Path


class TagFinderUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qml = (root / "qml" / "Main.qml").read_text(encoding="utf-8")
        cls.app = (root / "tja_playlister_app.py").read_text(encoding="utf-8")
        cls.finder = (root / "tja_playlister_pattern_finder.py").read_text(encoding="utf-8")

    def test_tag_finder_is_available_from_the_main_header(self):
        self.assertIn('text: "◉ TAG FINDER"', self.qml)
        self.assertIn("id: tagFinderDialog", self.qml)
        self.assertIn("tagFinderDialog.open()", self.qml)

    def test_tag_index_keeps_common_and_branch_scope_matches(self):
        self.assertIn("def _tag_scope_rows(", self.finder)
        self.assertIn('"tag_catalog": tag_catalog', self.finder)
        self.assertIn('"tag_matches": tag_matches', self.finder)
        self.assertIn('"match_id": match_id', self.finder)
        self.assertIn('"evidence": dict(_mapping(tag.get("evidence")))', self.finder)

    def test_any_and_all_filter_modes_are_explicit_and_branch_local(self):
        self.assertIn('model: ["ANY SELECTED TAG", "ALL SELECTED TAGS"]', self.qml)
        self.assertIn("function matchingRows()", self.qml)
        self.assertIn("matchModeIndex === 0 ? hits > 0 : hits === selectedTagKeys.length", self.qml)
        self.assertIn("same course/branch path", self.qml)

    def test_tag_filter_supports_groups_and_search(self):
        self.assertIn('model: ["ALL GROUPS", "RHYTHM", "STREAMS", "DENSITY", "NOTES", "MECHANICS"]', self.qml)
        self.assertIn("function visibleTags()", self.qml)
        self.assertIn("tagSearchField.text", self.qml)

    def test_matches_show_branch_course_and_explanation_evidence(self):
        for field in ("modelData.course", "modelData.scope", "modelData.source_path", "modelData.reason"):
            if field == "modelData.reason":
                self.assertIn("item.reason", self.qml)
            else:
                self.assertIn(field, self.qml)
        self.assertIn("JSON.stringify(item.evidence", self.qml)
        self.assertIn("bridge.openPatternChartFolder(modelData.source_path)", self.qml)

    def test_tag_matches_can_be_added_to_playlist_using_existing_safe_action(self):
        self.assertIn('text: "ADD " + tagFinderDialog.selectedMatchPaths.length + " TO PLAYLIST"', self.qml)
        self.assertIn("bridge.addPatternFinderMatches(JSON.stringify(tagFinderDialog.selectedMatchPaths))", self.qml)
        self.assertIn("def addPatternFinderMatches(self, source_paths_json: str)", self.app)

    def test_tag_finder_reuses_scoped_background_analysis_and_updates_after_scan(self):
        self.assertIn("bridge.runPatternFinder(tagFinderDialog.scopeCode())", self.qml)
        self.assertIn("function onPatternFinderChanged()", self.qml)
        self.assertIn("!bridge.patternFinderBusy", self.qml)
        self.assertIn("tagFinderDialog.refreshData()", self.qml)


if __name__ == "__main__":
    unittest.main()
'''


def install_test_payloads() -> None:
    tests_dir = ROOT / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)
    payloads = {
        "test_tja_playlister_tag_finder.py": TAG_FINDER_TEST,
        "test_tja_playlister_tag_finder_ui_contract.py": TAG_FINDER_UI_TEST,
    }
    for filename, content in payloads.items():
        destination = tests_dir / filename
        if destination.exists():
            if destination.read_text(encoding="utf-8") != content:
                raise PatchError(f"Refusing to overwrite a different existing test: {destination}")
        else:
            write_atomic(destination, content)


def main() -> int:
    if not PATTERN_FINDER.is_file() or not QML.is_file():
        print("ERROR: Extract this ZIP into the TJAPlaylister project root.")
        return 1

    try:
        pattern_source = PATTERN_FINDER.read_text(encoding="utf-8")
        qml_source = QML.read_text(encoding="utf-8")
        updated_pattern = patch_pattern_finder(pattern_source)
        updated_qml = patch_qml(qml_source)
        if updated_pattern != pattern_source:
            write_atomic(PATTERN_FINDER, updated_pattern)
        if updated_qml != qml_source:
            write_atomic(QML, updated_qml)
        install_test_payloads()
    except (OSError, UnicodeError, PatchError) as exc:
        print(f"ERROR: {exc}")
        print("No additional files were changed after the reported error.")
        return 1

    print("CHART DNA Sprint 8 applied.")
    print("Branch-aware tag catalog and match index installed.")
    print("Tag Finder supports tag groups, search, ANY/ALL filters, evidence, and playlist additions.")
    print("Existing Pattern Finder and chart analysis workflows remain available.")
    print("New tests were installed under .\\tests.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
