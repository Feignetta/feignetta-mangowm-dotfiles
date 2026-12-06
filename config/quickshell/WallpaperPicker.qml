import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

PanelWindow {
    id: win
    required property var app
    signal closeRequested()

    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "victoria-wallpaper-picker"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive

    property var wallpapers: []
    property string folder: ""
    property int selectedIndex: 0

    function fileUrl(path) {
        return "file://" + path.split("/").map(encodeURIComponent).join("/")
    }

    function reload() {
        listProcess.running = true
    }

    function choose(index) {
        if (index < 0 || index >= wallpapers.length)
            return
        const path = wallpapers[index].path
        win.closeRequested()
        app.script("wallpaper-picker.py", ["apply", path])
    }

    function select(index) {
        if (wallpapers.length === 0)
            return
        const next = Math.max(0, Math.min(wallpapers.length - 1, index))
        selectedIndex = next
        // GridView resets currentIndex internally when its model loads, which
        // breaks a declarative binding, so keep it in sync imperatively.
        grid.currentIndex = next
        // Follow the pre-selection: keep the highlighted tile fully visible.
        grid.positionViewAtIndex(next, GridView.Contain)
    }

    function move(delta) {
        select(selectedIndex + delta)
    }

    function columns() {
        return Math.max(1, Math.floor(grid.width / grid.cellWidth))
    }

    function moveVertical(steps) {
        move(steps * columns())
    }

    function selectionLabel() {
        if (wallpapers.length === 0)
            return "No wallpapers found. Add images to " + folder
        return "hjkl / arrows navigate · Enter applies · Esc closes"
    }

    Component.onCompleted: {
        reload()
        overlay.forceActiveFocus()
    }

    Process {
        id: listProcess
        command: ["python3", win.app.home + "/.config/mango/scripts/wallpaper-picker.py", "list", "--json"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const data = JSON.parse(this.text)
                    win.wallpapers = data.wallpapers || []
                    win.folder = data.folder || ""
                    win.selectedIndex = 0
                    grid.currentIndex = 0
                } catch (error) {
                    console.warn("wallpaper list:", error)
                }
            }
        }
    }

    Rectangle {
        id: overlay
        anchors.fill: parent
        color: Qt.alpha(win.app.bg, 0.94)
        focus: true

        Keys.onEscapePressed: win.closeRequested()
        Keys.onReturnPressed: win.choose(win.selectedIndex)
        Keys.onEnterPressed: win.choose(win.selectedIndex)
        Keys.onLeftPressed: win.move(-1)
        Keys.onRightPressed: win.move(1)
        Keys.onUpPressed: win.moveVertical(-1)
        Keys.onDownPressed: win.moveVertical(1)
        Keys.onPressed: (event) => {
            if (event.key === Qt.Key_H) {
                win.move(-1)
                event.accepted = true
            } else if (event.key === Qt.Key_L) {
                win.move(1)
                event.accepted = true
            } else if (event.key === Qt.Key_K) {
                win.moveVertical(-1)
                event.accepted = true
            } else if (event.key === Qt.Key_J) {
                win.moveVertical(1)
                event.accepted = true
            }
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 28
            spacing: 14

            RowLayout {
                Layout.fillWidth: true
                spacing: 14

                Text {
                    text: "WALLPAPERS"
                    color: win.app.fg
                    font.family: "JetBrainsMono Nerd Font"
                    font.pixelSize: 20
                    font.bold: true
                    font.letterSpacing: 3
                }

                Text {
                    text: win.folder
                    color: Qt.alpha(win.app.fg, 0.45)
                    font.family: "JetBrainsMono Nerd Font"
                    font.pixelSize: 12
                    elide: Text.ElideMiddle
                    Layout.fillWidth: true
                }

                Rectangle {
                    implicitWidth: 34
                    implicitHeight: 28
                    radius: 9
                    color: closeMouse.containsMouse ? win.app.accent : Qt.alpha(win.app.fg, 0.08)
                    Text {
                        anchors.centerIn: parent
                        text: "×"
                        color: win.app.fg
                        font.pixelSize: 18
                    }
                    MouseArea {
                        id: closeMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: win.closeRequested()
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 1
                color: Qt.alpha(win.app.fg, 0.12)
            }

            GridView {
                id: grid
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                cellWidth: Math.max(240, Math.floor(width / 3))
                cellHeight: Math.floor(cellWidth * 0.58) + 14
                model: win.wallpapers

                delegate: Item {
                    id: tile
                    required property var modelData
                    required property int index
                    width: grid.cellWidth
                    height: grid.cellHeight
                    readonly property bool selected: win.selectedIndex === index

                    // Accent halo makes the pre-selection visible at a glance.
                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 3
                        radius: 18
                        visible: tile.selected
                        color: Qt.alpha(win.app.accent, 0.2)
                    }

                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 7
                        radius: 14
                        clip: true
                        color: win.app.bg
                        border.width: tile.selected ? 3 : 1
                        border.color: tile.selected ? win.app.accent : Qt.alpha(win.app.fg, 0.12)

                        Image {
                            anchors.fill: parent
                            anchors.margins: 6
                            source: win.fileUrl(modelData.thumb)
                            sourceSize.width: 640
                            sourceSize.height: 360
                            fillMode: Image.PreserveAspectCrop
                            asynchronous: true
                            cache: false
                        }

                        // Subtle accent wash so the selected image reads as active.
                        Rectangle {
                            anchors.fill: parent
                            anchors.margins: 6
                            visible: tile.selected
                            color: Qt.alpha(win.app.accent, 0.12)
                        }

                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onEntered: win.select(index)
                            onClicked: win.choose(index)
                        }
                    }
                }
            }

            Text {
                Layout.fillWidth: true
                text: win.selectionLabel()
                color: Qt.alpha(win.app.fg, 0.5)
                font.family: "JetBrainsMono Nerd Font"
                font.pixelSize: 11
                horizontalAlignment: Text.AlignHCenter
            }
        }
    }
}
