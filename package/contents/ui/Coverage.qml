// True while a maximized or fullscreen window hides this screen's desktop.
import QtQuick
import org.kde.taskmanager as TaskManager

Item {
    id: coverage

    property alias screenGeometry: tasks.screenGeometry
    property int count: 0
    readonly property bool covered: count > 0

    TaskManager.VirtualDesktopInfo { id: desktops }
    TaskManager.ActivityInfo { id: activities }

    TaskManager.TasksModel {
        id: tasks
        groupMode: TaskManager.TasksModel.GroupDisabled
        virtualDesktop: desktops.currentDesktop
        activity: activities.currentActivity
        filterByVirtualDesktop: true
        filterByActivity: true
        filterByScreen: true
    }

    Instantiator {
        model: tasks
        delegate: QtObject {
            required property var model
            readonly property bool covers: model.IsWindow === true && !model.IsMinimized && !model.IsHidden && (model.IsMaximized === true || model.IsFullScreen === true)
            property bool counted: false
            function update(on) {
                if (on !== counted) {
                    counted = on;
                    coverage.count += on ? 1 : -1;
                }
            }
            onCoversChanged: update(covers)
            Component.onCompleted: update(covers)
            Component.onDestruction: update(false)
        }
    }
}
