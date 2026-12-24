// Shown in Desktop and Wallpaper settings. All options live in horizon.conf.
import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

Kirigami.FormLayout {
    id: root
    twinFormLayouts: parentLayout
    property alias formLayout: root

    QQC2.Button {
        Kirigami.FormData.label: "Settings:"
        icon.name: "document-edit"
        text: "Open horizon.conf"
        onClicked: Qt.openUrlExternally(Qt.resolvedUrl("../horizon.conf"))
    }

    QQC2.Label {
        text: "Saved changes appear straight away. For a live editor with themes,\nrun horizon-config in a terminal."
    }
}
