from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def replace_once(content: str, old: str, new: str, label: str) -> str:
    import re
    pattern = re.compile(r"^" + re.escape(old), re.MULTILINE)
    matches = list(pattern.finditer(content))
    if len(matches) != 1:
        raise RuntimeError(f"Expected one exact line insertion point for {label}, found {len(matches)}.")
    match = matches[0]
    return content[:match.start()] + new + content[match.end():]


def replace_region(content: str, start: str, end: str, replacement: str, label: str) -> str:
    if content.count(start) != 1:
        raise RuntimeError(f"Expected one start marker for {label}, found {content.count(start)}.")
    pos = content.index(start)
    end_pos = content.find(end, pos + len(start))
    if end_pos < 0:
        raise RuntimeError(f"End marker for {label} was not found.")
    return content[:pos] + replacement + content[end_pos:]


def replace_qml_once(content: str, old: str, new: str, label: str) -> str:
    import re
    pattern = re.compile(r"^" + re.escape(old), re.MULTILINE)
    matches = list(pattern.finditer(content))
    if len(matches) != 1:
        raise RuntimeError(f"Expected one exact QML line anchor for {label}, found {len(matches)}.")
    return content[:matches[0].start()] + new + content[matches[0].end():]


def patch_batch_app(content: str) -> str:
    # Preserve the input line for combined automatic/manual staging order.
    content = replace_once(
        content,
        '        "selected", "selectable", "already_added", "hash", "identity", "duplicate_count",\n',
        '        "selected", "selectable", "already_added", "hash", "identity", "duplicate_count", "line_number",\n',
        "batch review line number role",
    )
    content = replace_once(
        content,
        '            "hash": "", "identity": "", "duplicate_count": 1,\n',
        '            "hash": "", "identity": "", "duplicate_count": 1, "line_number": 0,\n',
        "batch review line number default",
    )
    content = replace_once(
        content,
        '        self._batch_import_summary = ""\n',
        '        self._batch_import_summary = ""\n'
        '        self._batch_auto_candidates: list[dict[str, Any]] = []\n',
        "batch automatic match state",
    )
    content = replace_once(
        content,
        '        return self.batch_review_model.selected_count\n',
        '        return len(self._batch_auto_candidates) + self.batch_review_model.selected_count\n',
        "batch selected count includes exact matches",
    )

    # New analysis clears the previous hidden automatic selections.
    content = replace_once(
        content,
        '        self._batch_import_text = str(text or "")\n',
        '        self._batch_auto_candidates = []\n'
        '        self._batch_import_text = str(text or "")\n',
        "reset batch automatic selections",
    )

    new_scan_handler = r'''    @Slot(dict, list)
    def _on_batch_import_scan_finished(self, result: dict, groups: list) -> None:
        # Reuse the fresh full-scan result for the visible catalog as well as matching.
        self._on_scan_finished(result)
        already_in_playlist = {
            (str(entry.get("hash") or ""), str(entry.get("title") or ""), str(entry.get("subtitle") or ""))
            for entry in self._current_entries
        }
        review_rows: list[dict[str, Any]] = []
        auto_candidates: list[dict[str, Any]] = []
        auto_seen: set[tuple[str, str, str]] = set()
        exact_auto = 0
        review_count = 0
        not_found_count = 0

        for group in groups:
            status = group["status"]
            candidates = group["candidates"]
            line_number = int(group.get("line_number") or 0)

            # Exact catalog matches are resolved without appearing in the review UI.
            # Keep these hidden selections so ADD TO PLAYLIST still stages them.
            if status == "auto":
                exact_auto += 1
                for candidate in candidates:
                    identity = (
                        str(candidate.get("hash") or ""),
                        str(candidate.get("title") or ""),
                        str(candidate.get("subtitle") or ""),
                    )
                    if not identity[0] or identity in already_in_playlist or identity in auto_seen:
                        continue
                    auto_seen.add(identity)
                    queued = dict(candidate)
                    queued["title_entry"] = identity[1]
                    queued["subtitle_entry"] = identity[2]
                    queued["line_number"] = line_number
                    auto_candidates.append(queued)
                continue

            if status == "review":
                review_count += 1
                heading = f"REVIEW · {len(candidates)} POSSIBLE MATCHES"
            else:
                not_found_count += 1
                heading = "NOT FOUND"

            review_rows.append({
                "kind": "header",
                "query": f"Line {line_number}: {group['query']}",
                "status": heading,
                "line_number": line_number,
            })
            if not candidates:
                review_rows.append({
                    "kind": "message",
                    "message": "No close matches found in the installed Songs library.",
                    "line_number": line_number,
                })
                continue

            for candidate in candidates:
                identity = (
                    str(candidate.get("hash") or ""),
                    str(candidate.get("title") or ""),
                    str(candidate.get("subtitle") or ""),
                )
                already_added = identity in already_in_playlist
                selectable = bool(candidate.get("playlistable") and candidate.get("hash") and not already_added)
                folders = candidate.get("song_folders") or [candidate.get("song_folder") or "Unknown folder"]
                files = candidate.get("file_names") or candidate.get("file_stems") or []
                comments = candidate.get("comments") or ([candidate.get("comment")] if candidate.get("comment") else [])
                review_rows.append({
                    "kind": "candidate",
                    "query": group["query"],
                    "status": status,
                    "title": candidate.get("title") or "(untitled)",
                    "tja_title": " · ".join(str(value) for value in candidate.get("tja_titles", []) if value),
                    "subtitle": candidate.get("subtitle") or "",
                    "folder": " · ".join(str(value) for value in folders if value),
                    "file_details": " · ".join(str(value) for value in files if value),
                    "comment": " · ".join(str(value) for value in comments if value),
                    "category": " · ".join(str(value) for value in candidate.get("categories", []) if value),
                    "genre": candidate.get("genre") or "",
                    "match_label": candidate.get("match_label") or "Possible match",
                    "match_score": int(candidate.get("match_score") or 0),
                    "selected": False,
                    "selectable": selectable,
                    "already_added": already_added,
                    "hash": candidate.get("hash") or "",
                    "identity": candidate.get("identity") or "",
                    "duplicate_count": int(candidate.get("duplicate_count") or 1),
                    "title_entry": candidate.get("title") or "",
                    "subtitle_entry": candidate.get("subtitle") or "",
                    "line_number": line_number,
                })

        self._batch_auto_candidates = auto_candidates
        self.batch_review_model.setRows(review_rows)
        self._batch_import_summary = (
            f"{len(groups):,} input titles · {exact_auto:,} exact catalog matches · "
            f"{len(auto_candidates):,} ready to add · {review_count:,} need review · "
            f"{not_found_count:,} not found. "
            "Exact catalog matches are queued automatically; only unresolved entries appear below."
        )
        self.batchReviewChanged.emit()
        problem_count = review_count + not_found_count
        self._set_status(
            f"Batch scan complete. {len(auto_candidates):,} exact match(es) ready; "
            f"{problem_count:,} problem input(s) to review."
        )
        self.batchImportReady.emit()

'''
    content = replace_region(
        content,
        '    @Slot(dict, list)\n    def _on_batch_import_scan_finished',
        '    @Slot(int, bool)\n    def setBatchCandidateSelected',
        new_scan_handler,
        "batch scan review filtering",
    )

    new_add_handler = r'''    @Slot()
    def addBatchImportSelections(self):  # noqa: N802 - QML API
        chosen = list(self._batch_auto_candidates)
        chosen.extend(
            row for row in self.batch_review_model.rows
            if row.get("kind") == "candidate" and row.get("selected")
        )
        chosen.sort(key=lambda row: int(row.get("line_number") or 0))
        if not chosen:
            self._warn("NO MATCHES SELECTED", "No exact matches are ready and no review candidates are selected.")
            return
        existing = {
            (str(entry.get("hash") or ""), str(entry.get("title") or ""), str(entry.get("subtitle") or ""))
            for entry in self._current_entries
        }
        added = 0
        skipped = 0
        for candidate in chosen:
            entry = {
                "hash": str(candidate.get("hash") or ""),
                "title": str(candidate.get("title_entry") or candidate.get("title") or ""),
                "subtitle": str(candidate.get("subtitle_entry") or candidate.get("subtitle") or ""),
            }
            identity = (entry["hash"], entry["title"], entry["subtitle"])
            if not entry["hash"] or identity in existing:
                skipped += 1
                continue
            existing.add(identity)
            self._current_entries.append(entry)
            added += 1
        if added:
            self._mark_dirty()
            self._set_playlist_arrange_index(0)
            self._sync_playlist_model()
        self._set_status(
            f"Batch import added {added:,} song(s) in input order; "
            f"{skipped:,} duplicate/already-staged selection(s) skipped. Save Playlist to keep the changes."
        )
        self.batchImportCompleted.emit()

'''
    content = replace_region(
        content,
        '    @Slot()\n    def addBatchImportSelections(self)',
        '\n    @Slot()\n    def addSelectedSongs(self)',
        new_add_handler,
        "batch staging order and automatic selections",
    )
    # The end marker above is intentionally a blank line; ensure we didn't
    # truncate by checking that the next method remains present.
    if 'def addBatchImportSelections' not in content or 'def addSelectedSongs' not in content:
        raise RuntimeError("Batch staging method replacement did not preserve the bridge methods.")

    # Remember the active saved playlist in settings and restore it on launch.
    content = replace_once(
        content,
        '        self._ui_zoom = 1.0\n',
        '        self._ui_zoom = 1.0\n'
        '        self._last_playlist_folder = ""\n',
        "initialize remembered playlist folder",
    )
    content = replace_once(
        content,
        '            except (TypeError, ValueError):\n                self._ui_zoom = 1.0\n',
        '            except (TypeError, ValueError):\n                self._ui_zoom = 1.0\n'
        '            self._last_playlist_folder = str(config.get("last_playlist_folder") or "").strip()\n',
        "load remembered playlist folder",
    )
    content = replace_once(
        content,
        '        payload = {"songs_root": str(self._songs_root), "ui_zoom": self._ui_zoom}\n',
        '        payload = {\n'
        '            "songs_root": str(self._songs_root),\n'
        '            "ui_zoom": self._ui_zoom,\n'
        '            "last_playlist_folder": self._last_playlist_folder,\n'
        '        }\n',
        "save remembered playlist folder",
    )
    content = replace_once(
        content,
        '        os.replace(temp, self.config_path)\n',
        '        os.replace(temp, self.config_path)\n'
        '\n'
        '    def _remember_current_playlist(self) -> None:\n'
        '        if self._current_folder:\n'
        '            self._last_playlist_folder = self._current_folder\n'
        '        try:\n'
        '            self._save_settings()\n'
        '        except OSError:\n'
        '            pass\n',
        "playlist settings persistence helper",
    )
    content = replace_once(
        content,
        '        if self._playlists:\n            self._select_playlist_data(0)\n',
        '        if self._playlists:\n'
        '            wanted = str(self._last_playlist_folder or "").casefold()\n'
        '            selected = next((i for i, playlist in enumerate(self._playlists)\n'
        '                             if str(playlist.get("folder") or "").casefold() == wanted), 0)\n'
        '            self._select_playlist_data(selected)\n',
        "restore last playlist during startup",
    )
    # Clear the saved preference when no saved playlists remain.
    content = replace_once(
        content,
        '            self._current_playlist_description = ""\n            self._current_entries = []\n            self._set_playlist_arrange_index(0)\n',
        '            self._current_playlist_description = ""\n'
        '            self._current_entries = []\n'
        '            self._last_playlist_folder = ""\n'
        '            self._remember_current_playlist()\n'
        '            self._set_playlist_arrange_index(0)\n',
        "clear remembered playlist when none exist",
    )
    content = replace_once(
        content,
        '        self._sync_playlist_model()\n\n    def _catalog_identity_map',
        '        self._sync_playlist_model()\n'
        '        self._remember_current_playlist()\n\n'
        '    def _catalog_identity_map',
        "remember playlist on selection",
    )

    # If a selected playlist is externally removed during a refresh, clear stale preference.
    content = replace_once(
        content,
        '                self._current_folder = ""\n                self._current_entries = []\n                self._dirty = False\n                self.dirtyChanged.emit()\n                self._sync_playlist_model()\n',
        '                self._current_folder = ""\n'
        '                self._current_entries = []\n'
        '                self._dirty = False\n'
        '                self._last_playlist_folder = ""\n'
        '                self._remember_current_playlist()\n'
        '                self.dirtyChanged.emit()\n'
        '                self._sync_playlist_model()\n',
        "clear removed playlist preference on scan",
    )
    # If the selected playlist is deleted and none remain, clear the setting.
    content = replace_once(
        content,
        '                self._current_playlist_description = ""\n                self._current_entries = []\n                self._dirty = False\n                self.dirtyChanged.emit()\n                self._sync_playlist_model()\n',
        '                self._current_playlist_description = ""\n'
        '                self._current_entries = []\n'
        '                self._dirty = False\n'
        '                self._last_playlist_folder = ""\n'
        '                self._remember_current_playlist()\n'
        '                self.dirtyChanged.emit()\n'
        '                self._sync_playlist_model()\n',
        "clear remembered playlist after delete",
    )
    content = replace_once(
        content,
        '        self._shutting_down = True\n',
        '        self._remember_current_playlist()\n'
        '        self._shutting_down = True\n',
        "persist active playlist on shutdown",
    )
    return content


def patch_qml(content: str) -> str:
    start = '    Dialog {\n        id: batchReviewDialog\n'
    end = '\n    Shortcut { sequence: "Ctrl+="; onActivated: bridge.setUiZoom(bridge.uiZoom + 0.1) }'
    pos = content.index(start) if content.count(start) == 1 else -1
    if pos < 0:
        raise RuntimeError("Batch review dialog was not found or appears more than once.")
    end_pos = content.find(end, pos)
    if end_pos < 0:
        raise RuntimeError("Batch review dialog end marker was not found.")
    block = content[pos:end_pos]

    replacements = [
        ('        width: Math.min(900, window.width - 44)\n        height: Math.min(760, window.height - 44)\n',
         '        width: Math.min(1040, window.width - 40)\n        height: Math.min(800, window.height - 40)\n'
         '        background: Rectangle { color: "#000000"; border.color: "#292929"; border.width: 1 }\n'),
        ('        contentItem: ColumnLayout {\n            spacing: 8\n', '        contentItem: ColumnLayout {\n            spacing: 7\n'),
        ('                color: window.textMain\n                wrapMode: Text.WordWrap\n                font.pixelSize: Math.round(12 * window.baseFontScale)\n', '                color: window.textMain\n                wrapMode: Text.WordWrap\n                font.pixelSize: Math.round(14 * window.baseFontScale)\n'),
        ('                color: "#060809"\n                border.color: window.line\n', '                color: "#000000"\n                border.color: "#292929"\n'),
        ('                    spacing: 2\n                    model: batchReviewModel\n',
         '                    spacing: 3\n'
         '                    maximumFlickVelocity: 28000\n'
         '                    flickDeceleration: 6500\n'
         '                    boundsBehavior: Flickable.StopAtBounds\n'
         '                    model: batchReviewModel\n'
         '                    WheelHandler {\n'
         '                        target: null\n'
         '                        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad\n'
         '                        onWheel: (event) => {\n'
         '                            var delta = event.pixelDelta.y !== 0 ? event.pixelDelta.y * 4.0 : event.angleDelta.y * 4.2\n'
         '                            var minimumY = batchReviewList.originY\n'
         '                            var maximumY = Math.max(minimumY, minimumY + batchReviewList.contentHeight - batchReviewList.height)\n'
         '                            batchReviewList.contentY = Math.max(minimumY, Math.min(maximumY, batchReviewList.contentY - delta))\n'
         '                            event.accepted = true\n'
         '                        }\n'
         '                    }\n'
         '                    ScrollBar.vertical: ScrollBar {\n'
         '                        width: 8\n'
         '                        policy: ScrollBar.AsNeeded\n'
         '                        background: Rectangle { color: "#050505" }\n'
         '                        contentItem: Rectangle { color: parent.pressed ? window.taikoRed : parent.hovered ? "#555555" : "#303030" }\n'
         '                    }\n'),
        ('                        height: model.kind === "header" ? 34 : model.kind === "message" ? 30 : 102\n',
         '                        height: model.kind === "header" ? 38 : model.kind === "message" ? 34 : 86\n'),
        ('                            color: "#14202a"\n                            border.color: window.line\n',
         '                            color: "#080808"\n                            border.color: "#292929"\n'),
        ('                                    font.pixelSize: Math.round(11 * window.baseFontScale)\n                                    font.bold: true\n',
         '                                    font.pixelSize: Math.round(13 * window.baseFontScale)\n                                    font.bold: true\n'),
        ('                                    color: model.status.indexOf("EXACT") === 0 ? window.blue :\n                                           model.status.indexOf("NOT FOUND") === 0 ? window.coral : "#E5BC71"\n',
         '                                    color: model.status.indexOf("NOT FOUND") === 0 ? window.coral : window.taikoRed\n'),
        ('                                    font.pixelSize: Math.round(9 * window.baseFontScale)\n                                    font.bold: true\n',
         '                                    font.pixelSize: Math.round(11 * window.baseFontScale)\n                                    font.bold: true\n'),
        ('                            font.pixelSize: Math.round(10 * window.baseFontScale)\n',
         '                            font.pixelSize: Math.round(12 * window.baseFontScale)\n'),
        ('                            color: index % 2 ? "#090d10" : "#080a0c"\n                            border.color: model.selected ? window.blue : "#20272d"\n',
         '                            color: index % 2 ? "#080808" : "#030303"\n                            border.color: model.selected ? window.taikoRed : "#252525"\n'),
        ('                                anchors.margins: 7\n                                spacing: 8\n',
         '                                anchors.margins: 7\n                                spacing: 9\n'),
        ('                                        font.pixelSize: Math.round(12 * window.baseFontScale)\n                                        font.bold: true\n',
         '                                        font.pixelSize: Math.round(15 * window.baseFontScale)\n                                        font.bold: true\n'),
        ('                                        color: "#b9c7ce"\n                                        font.pixelSize: Math.round(9 * window.baseFontScale)\n',
         '                                        color: "#b8b8b8"\n                                        font.pixelSize: Math.round(11 * window.baseFontScale)\n'),
        ('                                        font.pixelSize: Math.round(10 * window.baseFontScale)\n',
         '                                        font.pixelSize: Math.round(12 * window.baseFontScale)\n'),
        ('                                        color: "#9ca7ad"\n                                        font.pixelSize: Math.round(9 * window.baseFontScale)\n',
         '                                        color: "#929292"\n                                        font.pixelSize: Math.round(11 * window.baseFontScale)\n'),
        ('                                        color: "#7f929c"\n                                        font.pixelSize: Math.round(9 * window.baseFontScale)\n',
         '                                        color: "#858585"\n                                        font.pixelSize: Math.round(10 * window.baseFontScale)\n'),
        ('                                        color: model.match_label.indexOf("Exact") === 0 ? window.blue : "#E5BC71"\n                                        font.pixelSize: Math.round(9 * window.baseFontScale)\n',
         '                                        color: model.match_label.indexOf("Exact") === 0 ? window.taikoRed : "#b8b8b8"\n                                        font.pixelSize: Math.round(11 * window.baseFontScale)\n'),
        ('                                        font.pixelSize: Math.round(8 * window.baseFontScale)\n',
         '                                        font.pixelSize: Math.round(10 * window.baseFontScale)\n'),
        ('                    accent: window.taikoRed\n                    onClicked: bridge.addBatchImportSelections()\n',
         '                    accent: window.taikoRed\n                    enabled: bridge.batchSelectedCount > 0\n                    onClicked: bridge.addBatchImportSelections()\n'),
        ('                    text: bridge.batchSelectedCount + " SELECTED"\n                    color: window.blue\n                    font.pixelSize: Math.round(10 * window.baseFontScale)\n',
         '                    text: bridge.batchSelectedCount + " READY TO ADD"\n                    color: window.taikoRed\n                    font.pixelSize: Math.round(12 * window.baseFontScale)\n'),
    ]
    for old, new in replacements:
        block = replace_qml_once(block, old, new, old[:56])

    # A clean exact-only batch intentionally has no review rows.
    empty_anchor = '''                }
            }
            RowLayout {
                Layout.fillWidth: true
                FlatButton {
                    text: "BACK"
'''
    empty_replacement = '''                }
                Text {
                    anchors.centerIn: parent
                    visible: batchReviewList.count === 0
                    text: "NO PROBLEM ENTRIES\\nAll inputs were resolved automatically."
                    color: "#a0a0a0"
                    font.pixelSize: Math.round(14 * window.baseFontScale)
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
            RowLayout {
                Layout.fillWidth: true
                FlatButton {
                    text: "BACK"
'''
    block = replace_once(block, empty_anchor, empty_replacement, "empty batch review state")
    return content[:pos] + block + content[end_pos:]


def main() -> int:
    payload_dir = ROOT / "patch_payload"
    payload_files = {
        "tja_playlister_batch.py": payload_dir / "tja_playlister_batch.py",
        "test_tja_playlister_batch.py": payload_dir / "test_tja_playlister_batch.py",
    }
    payload_text: dict[str, str] = {}
    for relative, source in payload_files.items():
        if not source.is_file():
            raise RuntimeError(f"Patch payload is missing: patch_payload/{source.name}")
        payload_text[relative] = source.read_text(encoding="utf-8")

    targets = {
        "tja_playlister_app.py": patch_batch_app,
        "qml/Main.qml": patch_qml,
        "tja_playlister_batch.py": lambda _content: payload_text["tja_playlister_batch.py"],
        "test_tja_playlister_batch.py": lambda _content: payload_text["test_tja_playlister_batch.py"],
    }
    originals: dict[Path, str] = {}
    updated: dict[Path, str] = {}
    newline_styles: dict[Path, str] = {}
    for relative, transform in targets.items():
        path = ROOT / relative
        if not path.is_file():
            raise RuntimeError(f"Required project file is missing: {relative}. Apply the original Batch Add patch first.")
        raw = path.read_bytes()
        newline_styles[path] = "\r\n" if b"\r\n" in raw else "\n"
        text = raw.decode("utf-8-sig")
        originals[path] = text
        updated[path] = transform(text)

    # Validate Python source before touching any project files.
    import ast
    ast.parse(updated[ROOT / "tja_playlister_app.py"])
    ast.parse(updated[ROOT / "tja_playlister_batch.py"])
    ast.parse(updated[ROOT / "test_tja_playlister_batch.py"])
    if "Exact catalog matches are queued automatically" not in updated[ROOT / "tja_playlister_app.py"]:
        raise RuntimeError("Automatic exact-match staging logic was not installed.")
    if "NO PROBLEM ENTRIES" not in updated[ROOT / "qml/Main.qml"]:
        raise RuntimeError("The empty review state was not installed.")

    backups: list[tuple[Path, Path]] = []
    written: list[Path] = []
    try:
        for path in originals:
            backup = path.with_name(path.name + ".bak")
            suffix = 1
            while backup.exists():
                backup = path.with_name(path.name + f".bak.batch-review.{suffix:03d}")
                suffix += 1
            shutil.copy2(path, backup)
            backups.append((path, backup))
        for path, text in updated.items():
            written.append(path)
            path.write_text(text, encoding="utf-8", newline=newline_styles[path])
    except Exception:
        for path in written:
            path.write_text(originals[path], encoding="utf-8", newline=newline_styles[path])
        raise

    print("Batch review and playlist persistence patch applied.")
    print("Updated: tja_playlister_app.py, qml/Main.qml, tja_playlister_batch.py, test_tja_playlister_batch.py")
    print("Backups: " + ", ".join(backup.name for _path, backup in backups))
    print("Next: py -m unittest test_tja_playlister_batch test_tja_playlister_catalog test_tja_playlister_logic test_tja_playlister_warning_contract -v")
    try:
        Path(__file__).unlink()
    except OSError:
        pass
    try:
        shutil.rmtree(payload_dir)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"PATCH NOT APPLIED: {exc}")
        print("No source files were changed if validation failed before the backup/write stage.")
        raise SystemExit(1)
