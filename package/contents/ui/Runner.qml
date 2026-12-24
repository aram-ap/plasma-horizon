// Runs configure.py, which does all the reading and writing of settings, styles and themes.
import QtQuick
import org.kde.plasma.plasma5support as P5Support

P5Support.DataSource {
    id: runner
    engine: "executable"

    // output: what it printed. error: what went wrong, or "".
    signal finished(string output, string error)

    function quoted(s) { return "'" + String(s).replace(/'/g, "'\\''") + "'"; }

    // Applies the options, if any. With list, also prints every style, theme and setting as JSON.
    function run(options, list) {
        const script = "python3 " + quoted(decodeURIComponent(String(Qt.resolvedUrl("../configure.py")).replace(/^file:\/\//, "")));
        const steps = [];
        if (options.length)
            steps.push(script + " " + options.map(quoted).join(" ") + (list ? " >/dev/null" : ""));
        if (list)
            steps.push(script + " --json");
        connectSource(steps.join(" && "));
    }

    onNewData: (source, data) => {
        disconnectSource(source);
        const failed = data["exit code"] !== 0;
        finished(data.stdout, !failed ? "" : data.stderr.trim().split("\n").pop().replace(/^configure\.py: error: /, "") || "Python 3 is needed to change styles.");
    }
}
