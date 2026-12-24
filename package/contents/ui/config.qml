// Shown in Desktop and Wallpaper settings: pick a style or theme, or save your own.
// configure.py does the reading and writing, so this page and the terminal editor always agree.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasma5support as P5Support

ColumnLayout {
    id: root

    // set by Plasma
    property var configDialog
    property var wallpaperConfiguration
    property var parentLayout
    property alias formLayout: form

    property var catalogue: ({ now: {}, styles: [], themes: [] })
    property var original: null // the settings when this page opened
    property string error: ""
    readonly property bool onThemes: tabs.currentIndex === 1
    readonly property var tiles: onThemes ? catalogue.themes : catalogue.styles
    readonly property var changes: original === null ? [] : Object.keys(original).filter(k => original[k] !== catalogue.now[k])

    spacing: Kirigami.Units.smallSpacing

    function quoted(s) { return "'" + String(s).replace(/'/g, "'\\''") + "'"; }

    // Runs configure.py with the given options, then lists everything again.
    function run(options) {
        const script = quoted(decodeURIComponent(String(Qt.resolvedUrl("../configure.py")).replace(/^file:\/\//, "")));
        const change = options.length ? "python3 " + script + " " + options.map(quoted).join(" ") + " >/dev/null && " : "";
        shell.connectSource(change + "python3 " + script + " --json");
    }

    function save() {
        const name = nameField.text.trim();
        if (name !== "") {
            run([(onThemes ? "--save-theme=" : "--save-style=") + name]);
            nameField.clear();
        }
    }

    Component.onCompleted: run([])

    P5Support.DataSource {
        id: shell
        engine: "executable"
        onNewData: (source, data) => {
            disconnectSource(source);
            if (data["exit code"] !== 0) {
                root.error = data.stderr.trim().split("\n").pop().replace(/^configure\.py: error: /, "") || "Python 3 is needed to list the styles.";
                return;
            }
            root.error = "";
            root.catalogue = JSON.parse(data.stdout);
            if (root.original === null)
                root.original = root.catalogue.now;
        }
    }

    Kirigami.FormLayout {
        id: form
        Layout.fillWidth: true
        twinFormLayouts: root.parentLayout ? [root.parentLayout] : []

        RowLayout {
            Kirigami.FormData.label: "Settings:"
            QQC2.Button {
                icon.name: "edit-undo"
                text: "Put back what I had"
                enabled: root.changes.length > 0
                onClicked: root.run(root.changes.map(k => "--set=" + k + "=" + root.original[k]))
            }
            QQC2.Button {
                icon.name: "document-edit"
                text: "Open settings file"
                onClicked: Qt.openUrlExternally(Qt.resolvedUrl("../horizon.conf"))
            }
        }

        RowLayout {
            Kirigami.FormData.label: root.onThemes ? "Save my colours as:" : "Save my setup as:"
            QQC2.TextField {
                id: nameField
                placeholderText: "Name"
                onAccepted: root.save()
                // Return here should not also press the window's OK button
                Keys.onReturnPressed: root.save()
                Keys.onEnterPressed: root.save()
            }
            QQC2.Button {
                icon.name: "document-save"
                text: "Save"
                enabled: nameField.text.trim() !== ""
                onClicked: root.save()
            }
        }
    }

    Kirigami.InlineMessage {
        Layout.fillWidth: true
        visible: root.error !== ""
        type: Kirigami.MessageType.Error
        text: root.error
    }

    QQC2.TabBar {
        id: tabs
        Layout.fillWidth: true
        QQC2.TabButton { text: "Styles" }
        QQC2.TabButton { text: "Themes (colours only)" }
    }

    QQC2.Label {
        Layout.fillWidth: true
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        opacity: .7
        text: "Click one to use it right away. For every other option, run horizon-config in a terminal."
    }

    QQC2.ScrollView {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: Kirigami.Units.gridUnit * 18
        QQC2.ScrollBar.horizontal.policy: QQC2.ScrollBar.AlwaysOff

        GridView {
            id: grid
            clip: true
            model: root.tiles.length
            readonly property int columns: Math.max(1, Math.floor(width / (Kirigami.Units.gridUnit * 13)))
            cellWidth: Math.floor(width / columns)
            cellHeight: Math.round((cellWidth - Kirigami.Units.largeSpacing * 2) * 9 / 16 + Kirigami.Units.gridUnit * 2.2)
            activeFocusOnTab: true

            delegate: QQC2.ItemDelegate {
                id: tile
                required property int index
                readonly property var entry: root.tiles[index] ?? { name: "", own: false, current: false, values: ({}) }

                width: grid.cellWidth
                height: grid.cellHeight
                padding: Kirigami.Units.largeSpacing
                highlighted: entry.current
                Accessible.name: entry.name
                onClicked: root.run([(root.onThemes ? "--theme=" : "--style=") + entry.name])

                contentItem: ColumnLayout {
                    spacing: Kirigami.Units.smallSpacing

                    // Drawn by the wallpaper's own shader at 960x540, then shrunk, so dots keep a sensible size.
                    Item {
                        id: frame
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true

                        Horizon {
                            width: 960 / Screen.devicePixelRatio
                            height: 540 / Screen.devicePixelRatio
                            transformOrigin: Item.TopLeft
                            scale: Math.max(frame.width / width, frame.height / height)
                            values: tile.entry.values
                            lightPhase: 10
                            layer.enabled: true
                            layer.smooth: true
                            layer.mipmap: true
                        }
                    }

                    QQC2.Label {
                        Layout.fillWidth: true
                        horizontalAlignment: Text.AlignHCenter
                        elide: Text.ElideRight
                        textFormat: Text.PlainText
                        font.bold: tile.entry.current
                        text: tile.entry.name + (tile.entry.own ? " (yours)" : "")
                    }
                }
            }
        }
    }
}
