#!/usr/bin/env python3
"""Install the CHART DNA native-window UI redesign.

Run from the TJAPlaylister project root. This replaces Popup-based DNA views
with independent Qt Quick Windows and compacts the song-card DNA action.
Analysis/cache/backend behavior is not changed.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
QML_PATH = ROOT / 'qml' / 'Main.qml'
MARKER = '// CHART_DNA_NATIVE_WINDOWS_VERSION = 1'


def find_matching_brace(text: str, open_brace: int) -> int:
    if text[open_brace] != '{':
        raise ValueError('Expected opening brace')
    depth = 0
    i = open_brace
    state = 'code'
    quote = None
    while i < len(text):
        ch = text[i]
        nxt = text[i + 1] if i + 1 < len(text) else ''
        if state == 'line_comment':
            if ch == '\n': state = 'code'
        elif state == 'block_comment':
            if ch == '*' and nxt == '/':
                state = 'code'; i += 1
        elif state == 'string':
            if ch == '\\': i += 1
            elif ch == quote: state = 'code'; quote = None
        else:
            if ch == '/' and nxt == '/': state = 'line_comment'; i += 1
            elif ch == '/' and nxt == '*': state = 'block_comment'; i += 1
            elif ch in ('"', "'"):
                state = 'string'; quote = ch
            elif ch == '{': depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0: return i
        i += 1
    raise ValueError('Unbalanced QML braces')


def object_span(text: str, token: str, start: int = 0):
    pos = text.find(token, start)
    if pos < 0: raise ValueError(f'Missing object token: {token}')
    brace = text.find('{', pos)
    end = find_matching_brace(text, brace)
    line_start = text.rfind('\n', 0, pos) + 1
    return line_start, end + 1, text[line_start:end + 1]


def remove_object(text: str, token: str, start: int = 0):
    s, e, _ = object_span(text, token, start)
    return text[:s] + text[e:]


def replace_object(text: str, token: str, replacement: str, start: int = 0):
    s, e, _ = object_span(text, token, start)
    return text[:s] + replacement + text[e:]


def transform_dialog_block(block: str, kind: str) -> str:
    # Convert the root Dialog to a true top-level Window.
    if kind == 'pattern':
        object_id = 'patternFinderDialog'
        backend_busy = 'backend.patternFinderBusy'
        title = 'Pattern Finder'
        width = 'Math.min(1180, Math.max(920, hostWindow.width - 176))'
        height = 'Math.min(760, Math.max(620, hostWindow.height - 120))'
        minw, minh = 900, 620
        margin, spacing = 18, 10
        refresh = '{ chooseDefaultScope(); refreshData() }'
    else:
        object_id = 'chartAnalysisDialog'
        backend_busy = 'backend.chartAnalysisBusy'
        title = 'Chart DNA'
        width = 'Math.min(1120, Math.max(900, hostWindow.width - 200))'
        height = 'Math.min(780, Math.max(620, hostWindow.height - 140))'
        minw, minh = 880, 600
        margin, spacing = 18, 9
        refresh = 'refreshData()'

    block = block.replace('    Dialog {', '    Window {', 1)
    # Replace Dialog-only root setup and inject independent window geometry.
    id_line = f'        id: {object_id}\n'
    if id_line not in block:
        raise ValueError(f'{object_id}: id declaration not found')
    playlist_property = '        property int playlistCount: 0\n' if kind == 'pattern' else ''
    setup = f'''        id: {object_id}
        property var backend
        property var hostWindow
{playlist_property}        property bool allowClose: false
        visible: false
        title: "{title}"
        transientParent: hostWindow
        modality: Qt.NonModal
        flags: Qt.Window | Qt.WindowTitleHint | Qt.WindowCloseButtonHint | Qt.WindowMinMaxButtonsHint
        color: "#080808"
        width: hostWindow ? {width} : 1080
        height: hostWindow ? {height} : 700
        minimumWidth: {minw}
        minimumHeight: {minh}
        x: hostWindow ? Math.round(hostWindow.x + (hostWindow.width - width) / 2) : 80
        y: hostWindow ? Math.round(hostWindow.y + (hostWindow.height - height) / 2) : 80
'''
    block = block.replace(id_line, setup, 1)
    block = re.sub(r'(?m)^        modal: true\n', '', block, count=1)
    block = re.sub(r'(?m)^        title: \"\"\n', '', block, count=1)
    block = re.sub(r'(?m)^        anchors\.centerIn: parent\n', '', block, count=1)
    block = re.sub(r'(?m)^        width: Math\.min\((?:1320|1080), (?:hostWindow|window)\.width - 80\)\n', '', block, count=1)
    block = re.sub(r'(?m)^        height: Math\.min\(820, (?:hostWindow|window)\.height - (?:90|80)\)\n', '', block, count=1)
    block = re.sub(r'(?m)^        padding: 16\n', '', block, count=1)
    block = re.sub(r'(?m)^        closePolicy: Popup\.NoAutoClose\n', '', block, count=1)

    # Remove overlay/outside-click closure from the old popup architecture.
    if '        Overlay.modal: Rectangle {' in block:
        block = remove_object(block, '        Overlay.modal: Rectangle {')

    # Remove Dialog's custom background; the new Window paints its own client border.
    if '        background: Rectangle {' in block:
        block = remove_object(block, '        background: Rectangle {')

    # Convert the Dialog contentItem into a direct Window child layout.
    old = f'''        contentItem: ColumnLayout {{
            anchors.fill: parent
            spacing: {spacing}'''
    new = f'''        Rectangle {{
            anchors.fill: parent
            color: "#080808"
            border.color: hostWindow ? hostWindow.taikoYellow : "#E5BC71"
            border.width: 1
            z: -1
        }}

        ColumnLayout {{
            anchors.fill: parent
            anchors.margins: {margin}
            spacing: {spacing}'''
    if old not in block:
        raise ValueError(f'{object_id}: contentItem layout opener not found')
    block = block.replace(old, new, 1)

    # Strip the redundant in-content X button; the native title bar owns window closing.
    if kind == 'pattern':
        marker = '                FlatButton {\n                    text: "×"'
    else:
        marker = '                FlatButton {\n                    text: "×"'
    if marker in block:
        block = remove_object(block, marker)

    # Use host application references and the explicit backend/playlist parameters.
    block = re.sub(r'\bwindow\.', 'hostWindow.', block)
    block = re.sub(r'\bbridge\.', 'backend.', block)
    if kind == 'pattern':
        block = block.replace('playlistList.count', 'playlistCount')

    # Replace the root's regular close request with explicit native close interception.
    if kind == 'pattern':
        old_close = '''            } else {
                patternFinderDialog.close()
            }
        }'''
        new_close = '''            } else {
                allowClose = true
                close()
            }
        }'''
    else:
        old_close = '''            } else {
                chartAnalysisDialog.close()
            }
        }'''
        new_close = '''            } else {
                allowClose = true
                close()
            }
        }'''
    if old_close not in block:
        raise ValueError(f'{object_id}: requestClose body not found')
    block = block.replace(old_close, new_close, 1)

    # On native X, block dismissal while the worker is active and route through confirmation.
    closing = f'''        onClosing: function(closeEvent) {{
            if (allowClose) {{
                allowClose = false
                return
            }}
            if ({backend_busy}) {{
                closeEvent.accepted = false
                if (!{object_id.replace('Dialog','CloseConfirm')}.visible)
                    {object_id.replace('Dialog','CloseConfirm')}.open()
            }}
        }}
        onVisibleChanged: if (visible) {refresh}
'''
    # Replace old onOpened callback with lifecycle handler.
    if kind == 'pattern':
        old_open = '        onOpened: { chooseDefaultScope(); refreshData() }'
    else:
        old_open = '        onOpened: refreshData()'
    if old_open not in block:
        raise ValueError(f'{object_id}: onOpened handler not found')
    block = block.replace(old_open, closing.rstrip(), 1)

    # The close confirmation becomes a child dialog of this window; direct close is explicitly authorized.
    return block


def extract_root_and_confirm(text: str, root_id: str, confirm_id: str, next_id: str):
    root_start, root_end, root_block = object_span(text, f'    Dialog {{\n        id: {root_id}')
    confirm_start, confirm_end, confirm_block = object_span(text, f'    Dialog {{\n        id: {confirm_id}', root_end)
    next_token = ('    Shortcut {\n        sequence: \"Escape\"' if next_id == 'EscapeShortcut' else f'    Dialog {{\n        id: {next_id}')
    next_pos = text.find(next_token, confirm_end)
    if next_pos < 0: raise ValueError(f'Could not locate next block {next_id}')
    return root_start, next_pos, root_block, confirm_block


def transform_confirm(confirm_block: str, kind: str) -> str:
    confirm_block = re.sub(r'\bwindow\.', 'hostWindow.', confirm_block)
    confirm_block = re.sub(r'\bbridge\.', 'backend.', confirm_block)
    confirm_block = confirm_block.replace('FlatButton {', 'DnaFlatButton {')
    # DnaFlatButton obtains theme and scale from its host window.
    confirm_owner = 'patternFinderDialog' if kind == 'pattern' else 'chartAnalysisDialog'
    confirm_block = re.sub(r'DnaFlatButton \{\s*', 'DnaFlatButton {\n                    hostWindow: ' + confirm_owner + '.hostWindow\n                    ', confirm_block)
    if kind == 'pattern':
        target = 'patternFinderDialog.close()'
        replacement = 'patternFinderDialog.allowClose = true; patternFinderDialog.close()'
    else:
        target = 'chartAnalysisDialog.close()'
        replacement = 'chartAnalysisDialog.allowClose = true; chartAnalysisDialog.close()'
    confirm_block = confirm_block.replace(target, replacement)
    return confirm_block


def transform_window_buttons(block: str, window_id: str) -> str:
    block = block.replace('FlatButton {', 'DnaFlatButton {')
    block = re.sub(r'DnaFlatButton \{\s*', f'DnaFlatButton {{\n                    hostWindow: {window_id}.hostWindow\n                    ', block)
    return block


def make_component(root_block: str, confirm_block: str, kind: str) -> str:
    window_id = 'patternFinderDialog' if kind == 'pattern' else 'chartAnalysisDialog'
    root_block = transform_dialog_block(root_block, kind)
    root_block = transform_window_buttons(root_block, window_id)
    confirm_block = transform_confirm(confirm_block, kind)

    # Compact, consistent keyboard dismissal. Window close/X is also intercepted in onClosing.
    shortcut = f'''\n\n    Shortcut {{
        sequence: "Escape"
        context: Qt.WindowShortcut
        onActivated: {window_id}.requestClose()
    }}\n'''
    # Place child confirm and shortcut before the root Window closing brace.
    root_block = root_block[:-1] + confirm_block + shortcut + '}\n'
    imports = 'import QtQuick\nimport QtQuick.Controls\nimport QtQuick.Layouts\n\n'
    return imports + root_block


def transform_main(text: str) -> tuple[str, str, str]:
    p_start, p_end, pattern_root, pattern_confirm = extract_root_and_confirm(
        text, 'patternFinderDialog', 'patternFinderCloseConfirm', 'tagFinderDialog')
    pattern_file = make_component(pattern_root, pattern_confirm, 'pattern')
    pattern_instance = '''    PatternFinderWindow {
        id: patternFinderDialog
        backend: bridge
        hostWindow: window
        playlistCount: playlistList.count
    }

'''
    text = text[:p_start] + pattern_instance + text[p_end:]

    c_start, c_end, chart_root, chart_confirm = extract_root_and_confirm(
        text, 'chartAnalysisDialog', 'chartAnalysisCloseConfirm', 'EscapeShortcut')
    chart_file = make_component(chart_root, chart_confirm, 'chart')
    chart_instance = '''    ChartDnaWindow {
        id: chartAnalysisDialog
        backend: bridge
        hostWindow: window
    }

'''
    text = text[:c_start] + chart_instance + text[c_end:]

    # The dedicated windows own their Escape handlers; remove the old global popup shortcut.
    if '    Shortcut {\n        sequence: "Escape"\n        context: Qt.ApplicationShortcut' in text:
        text = remove_object(text, '    Shortcut {\n        sequence: "Escape"\n        context: Qt.ApplicationShortcut')
    # Native Window API: use show() instead of Popup.open().
    text = text.replace('patternFinderDialog.open()', 'patternFinderDialog.show()')
    text = text.replace('chartAnalysisDialog.open()', 'chartAnalysisDialog.show()')

    # The DNA action lives in a compact horizontal row before the existing folder/play controls.
    card_start = text.find('                                    ColumnLayout {\n                                            Layout.preferredWidth: 58')
    if card_start < 0:
        raise ValueError('Song-card vertical action stack not found')
    brace = text.find('{', card_start)
    card_end = find_matching_brace(text, brace) + 1
    old_actions = text[card_start:card_end]
    if 'text: "DNA"' not in old_actions or 'openSongFolder' not in old_actions or 'playSong' not in old_actions:
        raise ValueError('Song-card action stack did not contain DNA, folder, and play controls')
    new_actions = '''                                    RowLayout {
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
                                                ToolTip.text: "Open this song's saved CHART DNA metrics, tags, patterns and occurrence positions"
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
                                        }'''
    text = text[:card_start] + new_actions + text[card_end:]

    # One marker makes repeated application safe.
    marker_pos = text.find('ApplicationWindow {')
    if marker_pos < 0: raise ValueError('ApplicationWindow root not found')
    insert_pos = marker_pos + len('ApplicationWindow {')
    text = text[:insert_pos] + '\n    ' + MARKER + text[insert_pos:]
    return text, pattern_file, chart_file





def write_atomic(path: Path, content: str) -> None:
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(content, encoding="utf-8", newline="\n")
    temp.replace(path)


def validate_packaged_components() -> None:
    pattern_path = ROOT / "qml" / "PatternFinderWindow.qml"
    chart_path = ROOT / "qml" / "ChartDnaWindow.qml"
    button_path = ROOT / "qml" / "DnaFlatButton.qml"
    for path in (pattern_path, chart_path, button_path):
        if not path.is_file():
            raise ValueError(f"Missing packaged component: {path.relative_to(ROOT)}")
    pattern = pattern_path.read_text(encoding="utf-8")
    chart = chart_path.read_text(encoding="utf-8")
    button = button_path.read_text(encoding="utf-8")
    if "Window {" not in pattern or "modality: Qt.NonModal" not in pattern or "flags: Qt.Window |" not in pattern:
        raise ValueError("PatternFinderWindow.qml is not the expected native window component")
    if pattern.count("ScrollBar.vertical: ScrollBar") != 2 or "ScrollView {" in pattern:
        raise ValueError("Pattern Finder must contain exactly two independent list scrollbars and no outer ScrollView")
    if "Window {" not in chart or "modality: Qt.NonModal" not in chart or "flags: Qt.Window |" not in chart or chart.count("ScrollView {") != 1:
        raise ValueError("ChartDnaWindow.qml is not the expected native report window")
    if "property var hostWindow" not in button:
        raise ValueError("DnaFlatButton.qml is missing its host-window theme binding")


def main() -> int:
    if not QML_PATH.is_file():
        print("ERROR: Run this script from the TJAPlaylister project root (qml/Main.qml not found).")
        return 2
    current = QML_PATH.read_text(encoding="utf-8")
    try:
        validate_packaged_components()
    except Exception as exc:
        print(f"ERROR: Native-window component preflight failed: {exc}")
        return 3
    if MARKER in current:
        print("CHART DNA native-window redesign is already applied.")
        return 0

    try:
        # Build Main.qml in memory first. The separately packaged QML windows are
        # installed by ZIP extraction; no file is changed until all anchors match.
        new_main, _pattern_generated, _chart_generated = transform_main(current)
        if new_main.count(MARKER) != 1:
            raise ValueError("Main.qml did not receive exactly one native-window marker.")
        if 'id: compactDnaButton' not in new_main:
            raise ValueError("Compact song-card DNA action was not installed.")
    except Exception as exc:
        print(f"ERROR: Could not safely prepare the CHART DNA native-window redesign: {exc}")
        return 4

    try:
        write_atomic(QML_PATH, new_main)
    except OSError as exc:
        print(f"ERROR: Could not write qml/Main.qml: {exc}")
        return 5

    print("CHART DNA native-window redesign applied.")
    print("- Pattern Finder and Chart DNA are independent non-modal Qt Quick windows.")
    print("- Pattern Finder retains two independent scrollable work areas and grouped actions.")
    print("- Song cards now show a compact [DNA] button immediately before folder and play.")
    print("- Existing analysis workers and cached per-chart JSON are unchanged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
