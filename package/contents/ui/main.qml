import QtQuick
import QtQuick.Window
import org.kde.plasma.plasmoid

WallpaperItem {
    id: root

    accentColor: hole.primary

    Horizon {
        id: hole
        anchors.fill: parent
        configFile: Qt.resolvedUrl("../horizon.conf")
        values: requests.preview
        covered: windows.covered
        // The desktop's icons and widgets sit above the wallpaper, so watch the mouse from the window.
        inputItem: root.Window.contentItem ?? hole
    }

    Requests {
        id: requests
        request: root.configuration.Request ?? ""
        previewText: root.configuration.Preview ?? ""
    }

    Coverage {
        id: windows
        screenGeometry: root.parent?.screenGeometry ?? Qt.rect(0, 0, 0, 0)
    }
}
