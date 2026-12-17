import QtQuick
import QtQuick.Controls

Button {
    id: control
    property var hostWindow
    property color accent: hostWindow ? hostWindow.blue : "#40A7FF"
    property bool quiet: false
    implicitHeight: 34
    padding: 10
    hoverEnabled: true
    contentItem: Text {
        text: control.text
        color: control.enabled ? (control.quiet ? (control.hostWindow ? control.hostWindow.muted : "#777777") : (control.hostWindow ? control.hostWindow.textMain : "#EEEEEE")) : "#777777"
        font.pixelSize: Math.round(12 * (control.hostWindow ? control.hostWindow.baseFontScale : 1.12))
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
