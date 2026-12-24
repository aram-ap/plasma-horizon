// Follows the settings page in Plasma: shows what is picked there, and carries it out on Apply or OK.
// It runs here, in the wallpaper, because OK closes the settings window at once.
import QtQuick

Loader {
    id: requests

    property string request // what to apply, as JSON: { at, options }
    property string previewText // what to show meanwhile, as JSON: { at, values }, or ""
    property var preview: null // the settings to draw instead of horizon.conf, or null

    property bool ready: false
    property bool busy: false // applying, so the preview stays up until horizon.conf has caught up

    active: false // loaded on the first request, so the wallpaper itself needs nothing extra
    source: Qt.resolvedUrl("Runner.qml")

    function carryOut() {
        const options = JSON.parse(request).options;
        active = true;
        if (item) {
            busy = true;
            item.run(options, false);
        } else {
            console.warn("Horizon: could not start configure.py");
        }
    }

    function showPreview() {
        if (previewText !== "")
            preview = JSON.parse(previewText).values;
        else if (!busy)
            preview = null;
    }

    onRequestChanged: if (ready && request !== "") carryOut()
    onPreviewTextChanged: if (ready) showPreview()

    // Both texts stay in Plasma's config, so at login they are old ones: a preview is ignored, and a request
    // must not run again. A request is fresh only if Horizon was picked and applied together with a style.
    Component.onCompleted: {
        ready = true;
        if (request !== "" && Math.abs(Date.now() - JSON.parse(request).at) < 15000)
            carryOut();
    }

    Connections {
        target: requests.item
        function onFinished(output, error) {
            if (error !== "")
                console.warn("Horizon:", error);
            settle.restart();
        }
    }

    Timer {
        id: settle
        interval: 400 // the wallpaper rereads horizon.conf every 200 ms
        onTriggered: {
            requests.busy = false;
            requests.showPreview();
        }
    }
}
