// The wallpaper itself. Reads its settings from an INI file and applies changes as they are saved.
// The settings, their ranges and their defaults are also listed in configure.py; keep the two in step.
import QtQuick
import QtQuick.Window
import QtCore

ShaderEffect {
    id: sky

    property url configFile
    property var values: null // settings to use instead of the ones in configFile
    property bool still: false // draw one picture that ignores the mouse
    property bool covered: false
    property Item inputItem: sky // where the mouse is watched

    readonly property var scenes: ["none", "planet", "horizon", "nebula", "hole", "dunes", "circuit", "stars"]
    readonly property var styles: ["halftone", "bayer8", "bayer4", "bayer2", "noise", "lines", "hatch", "ascii", "smooth", "weave"]
    readonly property var ramps: ({ ascii: " .:-=+*#%@", blocks: " ░▒▓█", binary: "  01", dots: " ·•●" })
    readonly property var boards: ({ flight: 2469 / 4000, wrist: 4000 / 3001, chris: 3131 / 4000 })

    // ---- uniforms (names match the shader) ----
    property real time: 20
    property real timeNext: 0
    property real timeFade: 0
    property real twinkle: 0
    property real pulse: 0
    readonly property real hue: hueShift + hueTurn
    property real scene: 4
    property real size: 1
    property real tilt: 0
    property real spin: 1
    property real flatness: 1
    property real disk: 1
    property real diskWidth: 1
    property real ring: 1
    property real beaming: 0
    property real light: 0
    property real bands: 1
    property real boardAspect: 1
    property real waves: 1
    property real lights: 0
    property real lightPhase: 0
    property real lightLength: .1
    property real lightPower: 1
    property real lightGlow: 0
    property real brightness: 1
    property real contrast: 1
    property real nebula: 0
    property real nebulaScale: 1
    property real stars: 0
    readonly property real starCell: devicePixels(pixelSize * starSize)
    property real starTwinkle: 1
    property real blend: 0
    property real nebulaTint: 0
    property real dither: 3
    readonly property real cell: ditherOn ? devicePixels(pixelSize) : 1
    property real tones: 2
    property real gap: 0
    property real strength: 1
    property real softness: 0
    readonly property real glyphCount: Math.max(1, ramp.length)
    property real glow: 0
    property real glowSize: 1
    property real scanlines: 0
    readonly property real scanlineSize: devicePixels(scanlineWidth)
    property real grain: 0
    property real vignette: 0
    readonly property size resolution: Qt.size(Math.max(1, Math.round(width * dpr)), Math.max(1, Math.round(height * dpr)))
    property point centre
    property point mouse
    property color background: "#1c1c1e"
    property color primary
    property color secondary
    property color ringColor
    property color starColor
    property color nebulaColor
    property vector4d click0
    property vector4d click1
    property vector4d click2
    property vector4d click3
    property vector4d click4
    property vector4d click5
    property vector4d click6
    property vector4d click7
    property vector4d click8
    property vector4d click9
    property vector4d click10
    property vector4d click11
    readonly property var glyphs: glyphTexture
    readonly property var board: boardImage
    readonly property var paths: pathsImage

    // ---- settings the shader does not see ----
    readonly property real dpr: Screen.devicePixelRatio
    property bool ditherOn: true
    property real pixelSize: 1
    property real starSize: 1
    property real scanlineWidth: 1
    property string ramp: ramps.ascii
    property string boardName: "flight"
    property real speed: 0
    property real pulseSpeed: 1
    property real lightSpeed: 1
    property real hueShift: 0
    property real hueCycle: 0
    property real hueTurn: 0
    property real fps: 30
    property bool pauseWhenCovered: true
    property real mouseGlow: 0
    property bool clickStars: false
    property real clickStarLife: 0

    blending: false
    fragmentShader: Qt.resolvedUrl("../shaders/horizon.frag.qsb")

    function devicePixels(v) { return Math.max(1, Math.round(v * dpr)); }

    // ---- clock ----
    // The noise loses float precision as time grows, so the clock wraps every `period`,
    // cross-fading into the start of the next lap over `fade`.
    readonly property real period: 3600
    readonly property real fade: 60
    property real lastTick: 0
    property bool settling: false // the mouse glow or a clicked star is still changing
    readonly property bool running: visible && !(pauseWhenCovered && covered) && (speed > 0 || hueCycle !== 0 || settling)

    function tick() {
        const now = Date.now(), seconds = Math.max(0, Math.min(100, now - lastTick)) / 1000, dt = seconds * speed;
        lastTick = now;
        if (dt > 0) {
            let t = time + dt;
            if (t >= period + fade)
                t -= period;
            time = t;
            timeNext = t - period;
            timeFade = Math.max(0, (t - period) / fade);
            twinkle = (twinkle + dt * 1.3) % (2 * Math.PI);
            pulse = (pulse + dt * 1.1 * pulseSpeed) % (2 * Math.PI);
            lightPhase = (lightPhase + dt * .2 * lightSpeed) % 256;
        }
        if (hueCycle !== 0)
            hueTurn = (hueTurn + seconds * hueCycle * Math.PI / 180) % (2 * Math.PI);

        // mouse glow and clicked stars ease at the same rate at any frame rate
        const ease = 1 - Math.exp(-seconds * 6), want = hover.hovered ? mouseGlow : 0;
        const p = hover.point.position, dx = p.x * dpr - mouse.x, dy = (height - p.y) * dpr - mouse.y;
        const moving = hover.hovered && mouseGlow > 0 && Math.abs(dx) + Math.abs(dy) > 1;
        if (moving)
            mouse = glow < .01 ? Qt.point(mouse.x + dx, mouse.y + dy) : Qt.point(mouse.x + dx * ease * 1.6, mouse.y + dy * ease * 1.6);
        glow = Math.abs(want - glow) < .004 ? want : glow + (want - glow) * ease;
        settling = drawClicks(now) || moving || glow !== want;
    }

    onRunningChanged: lastTick = Date.now()

    Timer {
        running: sky.running && sky.fps > 0
        interval: Math.max(1, Math.round(1000 / Math.max(1, sky.fps)))
        repeat: true
        onTriggered: sky.tick()
    }

    FrameAnimation {
        running: sky.running && sky.fps <= 0
        onTriggered: sky.tick()
    }

    // ---- mouse ----
    HoverHandler {
        id: hover
        parent: sky.inputItem
        enabled: sky.mouseGlow > 0
        onPointChanged: sky.settling = true
        onHoveredChanged: sky.settling = true
    }

    // Handlers behind an item that takes the click never see it, so this sits in front of everything.
    // It only observes: icons and widgets still get their clicks.
    Item {
        parent: sky.inputItem
        anchors.fill: parent
        z: 1e6
        visible: sky.clickStars
        PointHandler {
            acceptedButtons: Qt.LeftButton
            onActiveChanged: if (active) sky.addStar(point.position.x, point.position.y)
        }
    }

    property var clicks: [] // up to 12 of { x, y, at }

    function addStar(x, y) {
        clicks.push({ x: x * dpr, y: (height - y) * dpr, at: Date.now() });
        if (clicks.length > 12)
            clicks.shift();
        settling = true;
    }

    // Returns whether any star is still growing or due to fade.
    function drawClicks(now) {
        const life = clickStarLife * 1000;
        if (!clickStars)
            clicks = [];
        else if (life > 0)
            clicks = clicks.filter(s => now - s.at < life);
        let changing = false;
        for (let i = 0; i < 12; i++) {
            const s = clicks[i];
            let z = 0;
            if (s) {
                const age = now - s.at;
                z = Math.max(.05, Math.min(1, age / 350, life > 0 ? (life - age) / 1000 : 1));
                changing = changing || life > 0 || age < 350;
            }
            sky["click" + i] = s ? Qt.vector4d(s.x, s.y, z, 0) : Qt.vector4d(0, 0, 0, 0);
        }
        return changing;
    }

    // ---- textures ----
    Image {
        id: boardImage
        visible: false
        asynchronous: sky.still
        source: sky.scene === 6 ? Qt.resolvedUrl("../images/board-" + sky.boardName + ".png") : ""
    }

    // Holds numbers, not a picture, so it must never be smoothed.
    Image {
        id: pathsImage
        visible: false
        asynchronous: sky.still
        smooth: false
        source: sky.scene === 6 ? Qt.resolvedUrl("../images/board-" + sky.boardName + "-paths.png") : ""
    }

    // One square per character of the ramp, drawn at the exact size of a dither cell.
    Rectangle {
        id: glyphSheet
        visible: false
        color: "black"
        width: sky.glyphCount * height
        height: sky.cell / sky.dpr
        Row {
            Repeater {
                model: sky.dither === 7 ? sky.ramp.length : 0
                Text {
                    required property int index
                    width: glyphSheet.height
                    height: glyphSheet.height
                    text: sky.ramp[index]
                    textFormat: Text.PlainText
                    color: "white"
                    font { family: "monospace"; weight: Font.DemiBold; pixelSize: Math.max(1, Math.round(glyphSheet.height * .97)) }
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }
    }

    ShaderEffectSource {
        id: glyphTexture
        visible: false
        sourceItem: glyphSheet
        textureSize: Qt.size(sky.glyphCount * sky.cell, sky.cell)
        smooth: false
    }

    // ---- settings ----
    // Only ever read from: the file belongs to the user.
    Settings {
        id: file
        location: sky.configFile
    }

    // Unchanged files cost one stat() here.
    Timer {
        running: sky.values === null
        interval: 200
        repeat: true
        onTriggered: sky.load()
    }

    Component.onCompleted: load()
    onValuesChanged: load()

    function load() {
        if (values === null)
            file.sync();
        const text = (key, fallback) => {
            const v = values !== null ? values[key] : file.value(key, undefined);
            return v === undefined || v === null ? fallback : Array.isArray(v) ? v.join(",") : String(v);
        };
        const num = (key, fallback, lo, hi) => {
            const s = text(key, "").trim(), v = Number(s);
            return s !== "" && isFinite(v) ? Math.min(hi, Math.max(lo, v)) : fallback;
        };
        const col = (key, fallback) => {
            const s = text(key, "").trim();
            return /^#[0-9a-f]{6}$/i.test(s) ? s : fallback;
        };
        const flag = (key, fallback) => {
            const s = text(key, "").trim();
            return /^(true|yes|on|1)$/i.test(s) ? true : /^(false|no|off|0)$/i.test(s) ? false : fallback;
        };
        const choice = (key, list, fallback) => {
            const i = list.indexOf(text(key, "").trim().toLowerCase());
            return i < 0 ? list.indexOf(fallback) : i;
        };
        const rad = Math.PI / 180;

        background = col("colors/background", "#1c1c1e");
        primary = col("colors/primary", "#ededf0");
        secondary = col("colors/secondary", "#c9c9cf");
        ringColor = col("colors/ring", "transparent");
        starColor = col("colors/stars", primary);
        nebulaColor = col("colors/nebula", secondary);
        nebulaTint = col("colors/nebula", "") === "" ? 0 : .65; // auto keeps the website's mix
        blend = num("colors/blend", .7, 0, 1);

        const id = choice("scene/type", scenes, "hole"), at = scenes[id];
        scene = id;
        switch (at) {
        case "hole":
            place(at, .81, .55, .66, 18.3);
            flatness = num("hole/flatness", 4.2, 1, 20);
            disk = num("hole/disk", 1, 0, 3);
            diskWidth = num("hole/disk_width", 1, .1, 4);
            ring = num("hole/ring", 1, 0, 3);
            beaming = num("hole/beaming", .45, -1, 1);
            spin = num("hole/spin", 1, -10, 10);
            break;
        case "planet":
            place(at, .75, .5, .35, 0);
            light = num("planet/light", 137, -360, 360) * rad;
            bands = num("planet/bands", 5.2, .5, 20);
            spin = num("planet/spin", 1, -10, 10);
            break;
        case "horizon":
            place(at, .5, .6, .7, 0);
            ring = num("horizon/glow", 1, 0, 3);
            spin = num("horizon/spin", 1, -10, 10);
            break;
        case "dunes":
            place(at, .5, .6, .6, 0);
            spin = num("dunes/spin", 1, -10, 10);
            break;
        case "circuit":
            place(at, .5, .5, .35, 0);
            boardName = Object.keys(boards)[choice("circuit/board", Object.keys(boards), "flight")];
            boardAspect = boards[boardName];
            waves = num("circuit/waves", .35, 0, 1);
            pulseSpeed = num("circuit/pulse", 1, 0, 10);
            lights = num("circuit/lights", .6, 0, 1);
            lightSpeed = num("circuit/light_speed", 1, 0, 10);
            lightLength = num("circuit/light_length", .12, .01, .4);
            lightPower = num("circuit/light_power", 1, 0, 2);
            lightGlow = num("circuit/light_glow", .5, 0, 1);
            break;
        }

        function place(at, x, y, scale, angle) {
            centre = Qt.point(num(at + "/x", x, -1, 2), num(at + "/y", y, -1, 2));
            size = num(at + "/size", scale, .02, 5);
            tilt = num(at + "/tilt", angle, -180, 180) * rad;
        }

        nebula = num("nebula/amount", .75, 0, 3);
        nebulaScale = num("nebula/scale", 1, .1, 10);
        stars = num("stars/amount", 1, 0, 20);
        starSize = num("stars/size", 1, 1, 20);
        starTwinkle = num("stars/twinkle", 1, 0, 1);
        brightness = num("light/brightness", .95, 0, 3);
        contrast = num("light/contrast", .95, .1, 5);

        ditherOn = flag("dither/enabled", true);
        dither = ditherOn ? choice("dither/style", styles, "bayer2") : styles.indexOf("smooth");
        strength = num("dither/strength", 1, 0, 1);
        pixelSize = num("dither/pixel_size", 1, 1, 100);
        tones = Math.round(num("dither/tones", 2, 1, 32));
        gap = num("dither/gap", .15, 0, .8);
        softness = num("dither/softness", .6, 0, 1);
        const chars = text("dither/characters", "ascii");
        ramp = ramps[chars.trim()] ?? (chars.length > 1 ? chars.slice(0, 64) : ramps.ascii);

        mouseGlow = num("effects/mouse_glow", 1, 0, 3);
        glowSize = num("effects/mouse_glow_size", .34, .02, 2);
        clickStars = flag("effects/click_stars", true);
        clickStarLife = num("effects/click_star_life", 20, 0, 3600);
        scanlines = num("effects/scanlines", 0, 0, 1);
        scanlineWidth = num("effects/scanline_size", 1, 1, 20);
        grain = num("effects/grain", 0, 0, 1);
        vignette = num("effects/vignette", 0, 0, 1);
        hueShift = num("effects/hue_shift", 0, -180, 180) * rad;
        hueCycle = num("effects/hue_cycle", 0, -180, 180);
        if (hueCycle === 0)
            hueTurn = 0;

        speed = num("animation/speed", 1.5, 0, 20);
        fps = num("animation/fps", 30, 0, 500);
        pauseWhenCovered = flag("animation/pause_when_covered", true);

        if (still) {
            speed = hueCycle = mouseGlow = 0;
            clickStars = false;
        }
    }
}
