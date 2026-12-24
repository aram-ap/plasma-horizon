// Shown in Desktop and Wallpaper settings: pick a style or theme, or save your own.
// configure.py does the reading and writing, so this page and the terminal editor always agree.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: root

    // set by Plasma
    property var configDialog
    property var wallpaperConfiguration
    property var parentLayout
    property alias formLayout: form

    property string cfg_Request // Plasma saves this on Apply and Requests.qml carries it out
    property string cfg_RequestDefault

    property var catalogue: ({ now: {}, styles: [], themes: [] })
    property var original: null // the settings when this page opened
    property var pending: null // what Apply will do: { name, themes, options }
    property string error: ""
    readonly property bool onThemes: tabs.currentIndex === 1
    readonly property var tiles: onThemes ? catalogue.themes : catalogue.styles
    readonly property var changes: original === null ? [] : Object.keys(original).filter(k => original[k] !== catalogue.now[k])

    spacing: Kirigami.Units.smallSpacing

    // Shows values on the desktop without saving them. null goes back to the saved settings.
    function preview(values) {
        if (wallpaperConfiguration?.Preview !== undefined) // missing until Horizon is the wallpaper in use
            wallpaperConfiguration.Preview = values === null ? "" : JSON.stringify({ at: Date.now(), values: values });
    }

    // Previews values now and asks for options, which lead to the same, to be used on Apply.
    // Plasma enables Apply while cfg_Request differs from the saved one.
    function choose(name, options, values) {
        preview(values);
        pending = { name: name, themes: onThemes, options: options };
        cfg_Request = JSON.stringify({ at: Date.now(), options: options });
    }

    function chooseNothing() {
        preview(null);
        pending = null;
        cfg_Request = wallpaperConfiguration?.Request ?? "";
    }

    // Plasma calls this on Apply and OK, just before it reads cfg_Request.
    function saveConfig() {
        if (pending !== null) {
            cfg_Request = JSON.stringify({ at: Date.now(), options: pending.options });
            pending = null;
            refresh.restart(); // the preview stays until then, so the desktop doesn't flicker
        }
    }

    // Saving a style adds to the list and changes nothing on the desktop, so it doesn't wait for Apply.
    function saveAs() {
        const name = nameField.text.trim();
        if (name !== "") {
            runner.run([(onThemes ? "--save-theme=" : "--save-style=") + name], true);
            nameField.clear();
        }
    }

    Component.onCompleted: runner.run([], true)

    // Cancel, OK, closing the window or switching to another page all end the preview.
    Component.onDestruction: preview(null)
    Window.onVisibilityChanged: if (Window.visibility === Window.Hidden) preview(null)

    Timer {
        id: refresh
        interval: 600 // the wallpaper is changing the settings meanwhile
        onTriggered: {
            if (root.pending === null)
                root.preview(null);
            runner.run([], true);
        }
    }

    Runner {
        id: runner
        onFinished: (output, error) => {
            root.error = error;
            if (error !== "")
                return;
            root.catalogue = JSON.parse(output);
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
                onClicked: root.choose("what you had", root.changes.map(k => "--set=" + k + "=" + root.original[k]), root.original)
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
                onAccepted: root.saveAs()
                // Return here should not also press the window's OK button
                Keys.onReturnPressed: root.saveAs()
                Keys.onEnterPressed: root.saveAs()
            }
            QQC2.Button {
                icon.name: "document-save"
                text: "Save"
                enabled: nameField.text.trim() !== ""
                onClicked: root.saveAs()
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
        textFormat: Text.PlainText
        text: root.pending !== null ? "Showing " + root.pending.name + " on the desktop. Press Apply to keep it."
                                    : "Click one to see it on the desktop, then press Apply to keep it. For every other option, run horizon-config in a terminal."
    }

    // Plasma makes this page as tall as it asks to be. The Item keeps it from asking for room for every
    // tile, so the grid fills what is left of the window and scrolls by itself.
    Item {
        Layout.fillWidth: true
        Layout.fillHeight: true
        implicitHeight: Kirigami.Units.gridUnit * 12

        QQC2.ScrollView {
            anchors.fill: parent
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
                    readonly property bool picked: root.pending !== null && root.pending.themes === root.onThemes && root.pending.name === entry.name
                highlighted: root.pending !== null ? picked : entry.current
                    Accessible.name: entry.name
                    onClicked: {
                    if (entry.current)
                        root.chooseNothing();
                    else
                        root.choose(entry.name, [(root.onThemes ? "--theme=" : "--style=") + entry.name], entry.values);
                }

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
                                still: true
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
                            text: tile.entry.name + (tile.entry.own ? " (yours)" : "") + (tile.entry.current ? " (in use)" : "")
                        }
                    }
                }
            }
        }
    }
}
