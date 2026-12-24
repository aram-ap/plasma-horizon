// Run ./install.sh --preview to try settings in a window.
import QtQuick
import QtQuick.Window
import "package/contents/ui"

Window {
    width: 1280
    height: 720
    visible: true
    title: "Wallpaper preview"

    Horizon {
        anchors.fill: parent
        configFile: Qt.resolvedUrl("horizon.conf")
    }
}
