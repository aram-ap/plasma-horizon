#!/usr/bin/env python3
"""Live editor for the Horizon wallpaper. Every change is written to horizon.conf at once,
and the desktop follows. Run it with no arguments for the editor, or see --help."""
import argparse, colorsys, json, os, random, re, select, signal, sys, tempfile, termios, time, tty, unicodedata
from collections import namedtuple
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONF = HERE / "horizon.conf"
THEMES = HERE / "themes" / "colors.conf"
LOOKS = HERE / "themes" / "looks.conf"
MY_STYLES = HERE / "themes" / "my-looks.conf"
MY_THEMES = HERE / "themes" / "my-themes.conf"

# ---------------------------------------------------------------- settings
# One table drives the editor, the command line and the comments in horizon.conf.
# Horizon.qml reads the same keys and holds the same defaults and limits.
Setting = namedtuple("Setting", "key label kind default lo hi step help", defaults=(None, None, None, ""))

SCENES = ["hole", "planet", "horizon", "nebula", "dunes", "circuit", "stars", "none"]
STYLES = ["bayer2", "bayer4", "bayer8", "weave", "noise", "halftone", "lines", "hatch", "ascii", "smooth"]
RAMPS = ["ascii", "blocks", "binary", "dots"]


def N(key, label, default, lo, hi, step, help=""): return Setting(key, label, "num", default, lo, hi, step, help)
def C(key, label, default, help=""): return Setting(key, label, "color", default, help=help)
def B(key, label, default, help=""): return Setting(key, label, "bool", default, help=help)
def E(key, label, default, options, help=""): return Setting(key, label, "enum", default, options, help=help)


def place(s, x, y, size, tilt=None):
    rows = [N(f"{s}/x", "Left / right", x, -1, 2, .01, "Centre across the screen: 0 is the left edge, 1 the right."),
            N(f"{s}/y", "Up / down", y, -1, 2, .01, "Centre down the screen: 0 is the top edge, 1 the bottom."),
            N(f"{s}/size", "Size", size, .02, 5, .01, "Scale relative to the screen's shorter side.")]
    if tilt is not None:
        rows.append(N(f"{s}/tilt", "Tilt", tilt, -180, 180, 1, "Rotation in degrees, anticlockwise."))
    return rows


SPIN = "Movement relative to the overall speed. Negative runs backwards, 0 stops it."
SCENE_ROWS = {
    "hole": place("hole", .81, .55, .66, 18.3) + [
        N("hole/flatness", "Edge-on", 4.2, 1, 20, .1, "How edge-on the disk looks: 1 is face-on, 4.2 the website, 10 very thin."),
        N("hole/disk", "Disk light", 1, 0, 3, .05, "Brightness of the disk. 0 removes it."),
        N("hole/disk_width", "Disk width", 1, .1, 4, .05, "How far the disk reaches out."),
        N("hole/ring", "Ring light", 1, 0, 3, .05, "Brightness of the ring around the hole. 0 removes it."),
        N("hole/beaming", "Beaming", .45, -1, 1, .05, "How much brighter one side of the disk is. Negative swaps sides."),
        N("hole/spin", "Spin", 1, -10, 10, .1, SPIN)],
    "planet": place("planet", .75, .5, .35, 0) + [
        N("planet/light", "Sun angle", 137, -360, 360, 5, "Direction of the light in degrees: 0 is right, 90 above, 180 left."),
        N("planet/bands", "Cloud bands", 5.2, .5, 20, .2, "How many bands cross the planet."),
        N("planet/spin", "Spin", 1, -10, 10, .1, SPIN)],
    "horizon": place("horizon", .5, .6, .7, 0) + [
        N("horizon/glow", "Edge glow", 1, 0, 3, .05, "Brightness of the atmosphere along the edge."),
        N("horizon/spin", "Spin", 1, -10, 10, .1, SPIN)],
    "dunes": place("dunes", .5, .6, .6)[1:] + [
        N("dunes/spin", "Drift", 1, -10, 10, .1, SPIN)],
    "circuit": [E("circuit/board", "Board", "flight", ["flight", "wrist", "chris"],
                  "flight (MFC RSX 25), wrist (Daredevil) or chris (Mini Chris Box).")] + place("circuit", .5, .5, .35, 0) + [
        N("circuit/lights", "Trace lights", .6, 0, 1, .05, "How many lights run along the traces. 0 turns them off."),
        N("circuit/light_speed", "Light speed", 1, 0, 10, .1, "How fast the lights run, relative to the overall speed."),
        N("circuit/light_length", "Light trail", .12, .01, .4, .01, "Length of the trail behind each light."),
        N("circuit/light_power", "Light power", 1, 0, 2, .05, "Brightness of the lights."),
        N("circuit/light_glow", "Light glow", .5, 0, 1, .05, "How much each light spills onto the board around it."),
        N("circuit/waves", "Waves", .35, 0, 1, .05, "Strength of the rings of light spreading over the board. The website design used 1."),
        N("circuit/pulse", "Wave speed", 1, 0, 10, .1, "Speed of the waves. 0 stops them.")],
}
NEBULA_ROWS = [
    N("nebula/amount", "Nebula", .75, 0, 3, .05, "Strength of the haze behind the scene. 0 turns it off."),
    N("nebula/scale", "Nebula detail", 1, .1, 10, .1, "Higher makes smaller, busier clouds.")]
STAR_ROWS = [
    N("stars/amount", "Stars", 1, 0, 20, .1, "Number of stars. 0 turns them off."),
    N("stars/size", "Star size", 1, 1, 20, 1, "Star size in dither dots."),
    N("stars/twinkle", "Twinkle", 1, 0, 1, .05, "How much stars change in brightness.")]
SCENE_ROW = E("scene/type", "Scene", "hole", SCENES, "What to draw: " + ", ".join(SCENES) + ".")

COLOR_ROWS = [
    C("colors/background", "Background", "#1c1c1e", "The colour behind everything."),
    C("colors/primary", "Primary", "#ededf0", "Main light: the inner disk, land and traces."),
    C("colors/secondary", "Secondary", "#c9c9cf", "Second light: the outer disk, clouds and pulses."),
    C("colors/ring", "Ring", "auto", "The hole's ring, the horizon's edge and the lights on the circuit. auto uses the scene's colours."),
    C("colors/stars", "Stars", "auto", "auto uses the primary colour."),
    C("colors/nebula", "Nebula", "auto", "auto uses the secondary colour."),
    N("colors/blend", "Blend", .7, 0, 1, .05, "How much of the secondary colour shows."),
    N("effects/hue_shift", "Hue shift", 0, -180, 180, 5, "Turns every colour around the colour wheel, in degrees."),
    N("effects/hue_cycle", "Hue cycle", 0, -180, 180, 1, "Keeps turning the colours, in degrees per second.")]
DITHER_ROWS = [
    B("dither/enabled", "Dithering", True, "Off draws smooth light at full resolution."),
    E("dither/style", "Style", "bayer2", STYLES, "The pattern: " + ", ".join(STYLES) + "."),
    N("dither/strength", "Strength", 1, 0, 1, .05, "Mixes the pattern with smooth light: 1 is all pattern."),
    N("dither/pixel_size", "Dot size", 1, 1, 100, 1, "Pixels per dot. 1 is the website, 3 to 6 is chunky; ascii needs 8 or more."),
    N("dither/tones", "Tones", 2, 1, 32, 1, "Brightness steps, for the bayer, weave and noise styles."),
    N("dither/gap", "Gap", .15, 0, .8, .05, "Space between dots. Shows once the dot size is about 4."),
    N("dither/softness", "Softness", .6, 0, 1, .05, "How much faint areas fade toward the background."),
    Setting("dither/characters", "Characters", "text", "ascii", RAMPS,
            help="For the ascii style: ascii, blocks, binary, dots, or your own, dark to light.")]
LIGHT_ROWS = [
    N("light/brightness", "Brightness", .95, 0, 3, .05, "Overall light."),
    N("light/contrast", "Contrast", .95, .1, 5, .05, "Above 1 deepens dark areas, below 1 lifts them.")]
EFFECT_ROWS = [
    N("effects/mouse_glow", "Mouse glow", 1, 0, 3, .05, "Light that follows the mouse over the desktop. 0 turns it off."),
    N("effects/mouse_glow_size", "Glow size", .34, .02, 2, .02, "Radius of the mouse glow."),
    B("effects/click_stars", "Click stars", True, "Clicking the desktop adds a star."),
    N("effects/click_star_life", "Star lifetime", 20, 0, 3600, 5, "Seconds a clicked star lasts. 0 keeps the latest 12."),
    N("effects/scanlines", "Scanlines", 0, 0, 1, .05, "Dark lines like an old monitor. The website uses 0.05."),
    N("effects/scanline_size", "Scanline size", 1, 1, 20, 1, "Thickness of the scanlines in pixels."),
    N("effects/grain", "Film grain", 0, 0, 1, .02, "Speckle over the whole picture."),
    N("effects/vignette", "Vignette", 0, 0, 1, .05, "Darkens the corners.")]
MOTION_ROWS = [
    N("animation/speed", "Speed", 1.5, 0, 20, .1, "1.5 is the website. 0 freezes the scene."),
    N("animation/fps", "Frame rate", 30, 0, 500, 5, "Frames per second. 0 follows the monitor."),
    B("animation/pause_when_covered", "Pause if hidden", True, "Stops drawing while a maximized or fullscreen window hides the desktop.")]

ALL = [SCENE_ROW, *COLOR_ROWS, *(r for rows in SCENE_ROWS.values() for r in rows), *NEBULA_ROWS, *STAR_ROWS,
       *LIGHT_ROWS, *DITHER_ROWS, *EFFECT_ROWS, *MOTION_ROWS]
BY_KEY = {s.key: s for s in ALL}
# A style leaves these alone unless it names them: they are about your screen, not the picture.
KEPT_BY_STYLES = {s.key for s in MOTION_ROWS} | {r.key for rows in SCENE_ROWS.values() for r in rows}


def show(value):
    if isinstance(value, bool): return "true" if value else "false"
    if isinstance(value, (int, float)): return f"{round(value, 4):g}" if abs(value) < 1e5 else str(value)
    return value


def parse(s, text):
    """The value of `text` for setting `s`, or None if it isn't valid."""
    t = text.strip()
    if s.kind == "num":
        try: v = float(t)
        except ValueError: return None
        return min(s.hi, max(s.lo, v)) if v == v and abs(v) != float("inf") else None
    if s.kind == "bool":
        return True if t.lower() in ("true", "yes", "on", "1") else False if t.lower() in ("false", "no", "off", "0") else None
    if s.kind == "enum": return t.lower() if t.lower() in s.lo else None
    if s.kind == "color":
        if t.lower() == "auto" and s.default == "auto": return "auto"
        m = re.fullmatch(r"#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})", t)
        if not m: return None
        h = m[1].lower()
        return "#" + (h if len(h) == 6 else "".join(c * 2 for c in h))
    return t if t in RAMPS else text if len(text) > 1 and text.isprintable() else None


# ---------------------------------------------------------------- files
LINE = re.compile(r"\s*([^=;#\[][^=]*?)\s*=\s*(.*?)\s*$")


def unquote(v):
    if len(v) > 1 and v[0] == v[-1] == '"': v = re.sub(r"\\(.)", r"\1", v[1:-1])
    return v[1:] if v.startswith("@@") else v


def quote(v):
    if v.startswith("@"): v = "@" + v
    return v if re.fullmatch(r"[\w#.+-]+", v) else '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def sections(path):
    """An INI file as {section: {key: text}}, in file order."""
    out, sec = {}, ""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if m := re.fullmatch(r"\s*\[(.+)\]\s*", line): sec = m[1]; out.setdefault(sec, {})
            elif m := LINE.match(line): out.setdefault(sec, {})[m[1]] = unquote(m[2])
    return out


def write(path, text):
    """Replaces the file in one step, so the wallpaper never reads half of it."""
    path = Path(os.path.realpath(path))
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="." + path.name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f: f.write(text)
        os.chmod(tmp, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def default_conf():
    out = ["# Horizon wallpaper settings.",
           "# Save this file and the desktop updates at once. For a live editor, run ./configure.py.",
           "# Delete a line (or mistype a value) and that setting falls back to its default.",
           "# Comments go on their own line."]
    sec = None
    for s in sorted(ALL, key=lambda s: list(dict.fromkeys(a.key.split("/")[0] for a in ALL)).index(s.key.split("/")[0])):
        name, key = s.key.split("/")
        if name != sec:
            sec = name
            out += ["", f"[{name}]"]
            if name in SCENE_ROWS: out.append(f"# Used while the scene is {name}.")
        rng = f" {show(s.lo)} to {show(s.hi)}." if s.kind == "num" else ""
        out += [f"# {s.help}{rng}", f"{key} = {quote(show(s.default))}"]
    return "\n".join(out) + "\n"


class Conf:
    """horizon.conf, edited in place so comments and layout survive."""

    def __init__(self, path=CONF):
        self.path = path
        if not path.exists(): write(path, default_conf())
        self.stamp = None
        self.reload()

    def reload(self):
        st = self.path.stat()
        if (st.st_mtime_ns, st.st_size) == self.stamp: return False
        self.stamp = (st.st_mtime_ns, st.st_size)
        raw = {f"{sec}/{k}": v for sec, keys in sections(self.path).items() for k, v in keys.items()}
        self.values = {}
        for s in ALL:
            v = parse(s, raw[s.key]) if s.key in raw else None
            self.values[s.key] = s.default if v is None else v
        return True

    def update(self, changes):
        self.reload()
        changes = {k: v for k, v in changes.items() if self.values[k] != v}
        if not changes: return
        lines, left, sec, ends = self.path.read_text(encoding="utf-8").splitlines(), dict(changes), "", {}
        for i, line in enumerate(lines):
            if m := re.fullmatch(r"\s*\[(.+)\]\s*", line): sec = m[1]; ends[sec] = i
            elif m := LINE.match(line):
                ends[sec] = i
                key = f"{sec}/{m[1]}"
                if key in changes:
                    lines[i] = f"{m[1]} = {quote(show(changes[key]))}"
                    left.pop(key, None)
        for key, v in reversed(left.items()):
            sec, name = key.split("/")
            line = f"{name} = {quote(show(v))}"
            if sec in ends:
                lines.insert(ends[sec] + 1, line)
                ends = {s: i + (i > ends[sec]) for s, i in ends.items()}
            else:
                lines += ["", f"[{sec}]", line]
                ends[sec] = len(lines) - 1
        write(self.path, "\n".join(lines) + "\n")
        self.reload()


def read_theme(raw):
    out = {}
    for s in COLOR_ROWS[:6]:
        v = parse(s, raw.get(s.key.split("/")[1], ""))
        out[s.key] = s.default if v is None else v
    return out


def themes():
    """Every colour theme by name, your own first."""
    out = {}
    for path in (MY_THEMES, THEMES):
        for name, raw in sections(path).items():
            if name: out.setdefault(name, read_theme(raw))
    return out


def styles():
    """Every style by name, your own first."""
    colors, out = themes(), {}
    for path in (MY_STYLES, LOOKS):
        for name, raw in sections(path).items():
            if not name or name in out: continue
            v = {s.key: s.default for s in ALL if s.key not in KEPT_BY_STYLES}
            v |= colors.get(raw.get("theme"), {})
            for k, text in raw.items():
                if k in BY_KEY and (p := parse(BY_KEY[k], text)) is not None: v[k] = p
            out[name] = v
    return out


def style_text(values):
    """What a saved style holds: everything that differs from the defaults, the scene's own settings and the speed."""
    scene = values["scene/type"]
    return {k: show(v) for k, v in values.items()
            if (k not in KEPT_BY_STYLES and v != BY_KEY[k].default) or k.startswith(scene + "/") or k in ("scene/type", "animation/speed")}


def theme_text(values):
    return {s.key.split("/")[1]: show(values[s.key]) for s in COLOR_ROWS[:6] if values[s.key] != "auto"}


def mine(path): return {n: kv for n, kv in sections(path).items() if n}


def write_mine(path, saved):
    what = "Styles" if path == MY_STYLES else "Colour themes"
    write(path, f"# {what} saved from the editor.\n" + "".join(
        f"\n[{n}]\n" + "".join(f"{k} = {quote(v)}\n" for k, v in kv.items()) for n, kv in saved.items()))


def clean_name(name): return " ".join(re.sub(r"[\[\]\\]", "", name).split())


def taken(path, name):
    """The built-in name this would clash with, if any. Names are matched without case."""
    return next((n for n in sections(LOOKS if path == MY_STYLES else THEMES) if n and n.lower() == name.lower()), None)


def save_mine(path, name, kv):
    """Saves under name, replacing one of yours that differs only by case."""
    saved = mine(path)
    old = next((n for n in saved if n.lower() == name.lower()), None)
    if old is None: saved[name] = kv
    else: saved = {name if n == old else n: kv if n == old else v for n, v in saved.items()}
    write_mine(path, saved)


def catalogue():
    """Everything the wallpaper settings page shows, as JSON. Every tile holds all its settings, as text."""
    now = Conf().values
    text = lambda v: {k: show(x) for k, x in v.items()}
    tiles = lambda items, path: [{"name": n, "own": n in mine(path), "current": all(now[k] == x for k, x in v.items()), "values": text(now | v)}
                                 for n, v in items.items()]
    return json.dumps({"now": text(now), "styles": tiles(styles(), MY_STYLES), "themes": tiles(themes(), MY_THEMES)})


# ---------------------------------------------------------------- colour and chance
def rgb(h): return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
def to_hsl(h): r, g, b = (c / 255 for c in rgb(h)); a, l, s = colorsys.rgb_to_hls(r, g, b); return [a * 360, s * 100, l * 100]
def from_hsl(h, s, l): return "#" + "".join(f"{round(c * 255):02x}" for c in colorsys.hls_to_rgb(h % 360 / 360, l / 100, s / 100))


def random_colors():
    h, r = random.random() * 360, random.uniform
    far = h + random.choice((25, 40, 150, 180, 210, -30))
    return {"colors/background": from_hsl(h + r(-30, 30), r(15, 50), r(3, 11)),
            "colors/primary": from_hsl(h, r(50, 100), r(75, 92)),
            "colors/secondary": from_hsl(far, r(50, 95), r(48, 68)),
            "colors/ring": random.choice(("auto", "#ffffff", from_hsl(h, 100, 90))),
            "colors/stars": "auto",
            "colors/nebula": from_hsl(far + r(-40, 40), r(40, 80), r(45, 65))}


def random_dither():
    style = random.choice(STYLES[:-1])
    size = random.randint(9, 18) if style == "ascii" else random.randint(4, 9) if style in ("halftone", "lines", "hatch") else random.randint(1, 5)
    return {"dither/enabled": True, "dither/style": style, "dither/pixel_size": size, "dither/tones": random.randint(1, 4),
            "dither/gap": random.choice((0, .15, .3)), "dither/softness": round(random.uniform(.1, .8), 2),
            "dither/strength": 1, "dither/characters": random.choice(RAMPS)}


def random_scene():
    scene = random.choice(SCENES[:-1])
    out = {"scene/type": scene, "nebula/amount": round(random.uniform(.3, 1.3), 2)}
    u = lambda a, b: round(random.uniform(a, b), 2)
    if scene == "hole": out |= {"hole/x": u(.2, .8), "hole/y": u(.35, .6), "hole/size": u(.25, .75), "hole/tilt": round(u(-40, 40)), "hole/flatness": u(2.5, 8)}
    if scene == "planet": out |= {"planet/x": u(.2, .8), "planet/y": u(.3, .7), "planet/size": u(.15, .5), "planet/tilt": round(u(-30, 30)), "planet/light": round(u(20, 160)), "planet/bands": u(3, 9)}
    if scene == "horizon": out |= {"horizon/y": u(.4, .8), "horizon/size": u(.5, 1.2)}
    if scene == "dunes": out |= {"dunes/y": u(.45, .75), "dunes/size": u(.3, .9)}
    if scene == "circuit": out |= {"circuit/board": random.choice(("flight", "wrist", "chris")), "circuit/size": u(.35, .8)}
    return out


# ---------------------------------------------------------------- terminal
KEYS = {"\x1b[A": "up", "\x1b[B": "down", "\x1b[C": "right", "\x1b[D": "left", "\x1bOA": "up", "\x1bOB": "down", "\x1bOC": "right",
        "\x1bOD": "left", "\x1b[1;2C": "RIGHT", "\x1b[1;2D": "LEFT", "\x1b[1;5C": "RIGHT", "\x1b[1;5D": "LEFT", "\t": "tab",
        "\x1b[Z": "backtab", "\r": "enter", "\n": "enter", "\x7f": "backspace", "\x08": "backspace", "\x1b[3~": "delete",
        "\x1b[H": "home", "\x1b[F": "end", "\x1b[1~": "home", "\x1b[4~": "end", "\x1b[5~": "pgup", "\x1b[6~": "pgdn", "\x1b": "esc", "\x03": "quit"}
SEQ = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1bO.|[\s\S]")

DIM, BOLD, INV = "2", "1", "7"
WHOLE = "whole"  # style of an invisible piece whose action covers the whole line

# A mouse event. kind: press, drag, release, right, up or down (the wheel).
# off is how far into the clicked thing it is, size the width of that thing.
Mouse = namedtuple("Mouse", "kind x y off size", defaults=(0, 1))
MOUSE = re.compile(r"\x1b\[<(\d+);(\d+);(\d+)([Mm])")


def read_mouse(code):
    m = MOUSE.fullmatch(code)
    if not m: return None
    b, x, y = (int(v) for v in m.groups()[:3])
    if b & 64: kind = {0: "up", 1: "down"}.get(b & 3)
    elif m[4] == "m": kind = "release"
    elif b & 32: kind = "drag" if b & 3 == 0 else None
    else: kind = {0: "press", 2: "right"}.get(b & 3)
    return Mouse(kind, x - 1, y - 1) if kind else None


def width(s): return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


class Screen:
    def __enter__(self):
        self.fd = sys.stdin.fileno()
        self.old = termios.tcgetattr(self.fd)
        tty.setraw(self.fd)
        self.wake_r, self.wake_w = os.pipe()
        os.set_blocking(self.wake_w, False)
        signal.signal(signal.SIGWINCH, lambda *_: os.write(self.wake_w, b"x"))
        for sig in (signal.SIGTERM, signal.SIGHUP): signal.signal(sig, lambda *_: sys.exit(1))
        self.pending = []
        sys.stdout.write("\x1b[?1049h\x1b[?25l\x1b[?1000h\x1b[?1002h\x1b[?1006h")
        return self

    def __exit__(self, *_):
        sys.stdout.write("\x1b[?1006l\x1b[?1002l\x1b[?1000l\x1b[0m\x1b[?25h\x1b[?1049l")
        sys.stdout.flush()
        termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)

    def key(self, timeout):
        """The next key or Mouse event, or None on a timeout or resize."""
        if not self.pending:
            ready = select.select([self.fd, self.wake_r], [], [], timeout)[0]
            if self.wake_r in ready: os.read(self.wake_r, 64)
            if self.fd not in ready: return None
            data = os.read(self.fd, 4096)
            if not data: return "quit"
            while data[-1] & 0x80 or data.endswith(b"\x1b"):  # the rest of a character or key code may still be coming
                if not select.select([self.fd], [], [], .03)[0]: break
                data += os.read(self.fd, 4096)
            self.pending = SEQ.findall(data.decode("utf-8", "ignore"))
            if not self.pending: return None
        k = self.pending.pop(0)
        if k.startswith("\x1b[<"):
            ev = read_mouse(k)
            while ev and ev.kind == "drag" and self.pending and (later := read_mouse(self.pending[0])) and later.kind == "drag":
                ev = later  # only the latest position matters
                self.pending.pop(0)
            return ev or ""
        return KEYS.get(k, k if k.isprintable() else "")

    def draw(self, lines):
        """lines: lists of (text, style) or (text, style, action) pieces. Anything past the edge is cut.
        Returns where the actions are, as (y, x, width, action)."""
        cols, rows = os.get_terminal_size(self.fd)
        out, spots = ["\x1b[?2026h\x1b[H"], []
        for y, line in enumerate(lines[:rows]):
            x = 0
            for text, style, *action in line:
                if style == WHOLE:
                    spots.append((y, 0, cols, action[0]))
                    continue
                while width(text) > cols - x: text = text[:-1]
                w = width(text)
                if action and action[0] and w:
                    # neighbouring pieces with one action are one thing, such as both halves of a bar
                    if spots and spots[-1][0] == y and spots[-1][3] is action[0] and sum(spots[-1][1:3]) == x:
                        spots[-1] = (y, spots[-1][1], spots[-1][2] + w, action[0])
                    else: spots.append((y, x, w, action[0]))
                x += w
                out.append(f"\x1b[0;{style}m{text}" if style else f"\x1b[0m{text}")
            out.append("\x1b[0m\x1b[K" + ("\r\n" if y < min(rows, len(lines)) - 1 else ""))
        out.append("\x1b[J\x1b[?2026l")
        sys.stdout.write("".join(out))
        sys.stdout.flush()
        return spots


def fg(h): return "38;2;%d;%d;%d" % rgb(h)
def bg(h): return "48;2;%d;%d;%d" % rgb(h)


# ---------------------------------------------------------------- the editor
TABS = ["Styles", "Themes", "Scene", "Colours", "Dither", "Effects", "Motion"]
HELP = [
    ("up / down, k / j", "move"), ("left / right, h / l", "change the value"), ("shift + left / right, H / L", "change it in big steps"),
    ("tab, shift + tab, 1 to 7", "switch tabs"), ("enter", "type a value, flip a switch, open a colour, keep a style or theme"),
    ("backspace", "put the default back"), ("space", "dithering on or off"), ("x", "surprise me: randomise this tab"),
    ("u / r", "undo / redo"), ("s", "save everything as your own style; on the Themes tab, just the colours"),
    ("n / delete", "rename or delete one of your own styles or themes"),
    ("click", "pick a tab, row or option; click a style again to keep it"),
    ("drag, or wheel over a value", "change it; the wheel elsewhere moves"),
    ("right click", "put the default back (shift + drag still selects text)"),
    ("o", "back to how it was when you opened the editor"), ("q", "quit; changes are already saved")]


class App:
    def __init__(self):
        self.conf = Conf()
        self.start = dict(self.conf.values)
        self.undo, self.redo, self.last = [], [], (None, 0)
        self.tab, self.rows, self.top = 0, [0] * len(TABS), [0] * len(TABS)
        self.message = ""
        self.mode = None       # None, "type", "color", "help"
        self.before = None     # settings to return to while browsing styles or themes
        self.browsed = None    # the style or theme being previewed
        self.using = [None, None]  # your own style and theme last kept or saved, offered when saving again
        self.spots, self.held = [], None  # what can be clicked, and what is being dragged
        self.load_lists()

    def load_lists(self):
        self.lists, self.own = (styles(), themes()), (set(mine(MY_STYLES)), set(mine(MY_THEMES)))

    @property
    def values(self): return self.conf.values

    # ---- changing things
    def change(self, changes, group=None):
        """Applies changes and remembers them for undo. Quick repeats of one group undo together."""
        changes = {k: v for k, v in changes.items() if self.values[k] != v}
        if not changes: return
        now = time.monotonic()
        if not (group and self.last[0] == group and now - self.last[1] < 1):
            self.undo.append(dict(self.values))
        self.last = (group, now)
        self.redo.clear()
        self.conf.update(changes)

    def step_history(self, source, target, word):
        self.stop_browsing()
        if not source:
            self.message = f"Nothing to {word}."
            return
        target.append(dict(self.values))
        self.conf.update(source.pop())
        self.last = (None, 0)

    # ---- browsing styles and themes: shown on the desktop as you move, kept only on enter
    def names(self):
        """The rows of a list tab. None is the first row, which saves what you have."""
        return [None, *self.lists[self.tab]]

    def picked(self): return self.names()[self.rows[self.tab]]

    def browse(self):
        name = self.picked()
        if name is None:
            self.stop_browsing()
            return
        if self.before is None: self.before = dict(self.values)
        self.browsed = name
        self.conf.update(self.before | self.lists[self.tab][name])

    def stop_browsing(self):
        if self.before is not None:
            self.conf.update(self.before)
            self.before = self.browsed = None

    def keep(self):
        if self.before is None: self.browse()
        if self.before is None: return
        name, new = self.browsed, dict(self.values)
        before, self.before, self.browsed = self.before, None, None
        if new != before:
            self.undo.append(before)
            self.redo.clear()
            self.last = (None, 0)
        if name in self.own[self.tab]: self.using[self.tab] = name
        self.message = f"Kept {name}."

    # ---- rows
    def settings(self):
        """The rows of the current tab: settings, or headings as plain text."""
        scene, v = self.values["scene/type"], self.values
        if self.tab == 2:
            rows = [SCENE_ROW, *SCENE_ROWS.get(scene, [])]
            if scene not in ("stars", "none"): rows += ["Nebula", *NEBULA_ROWS]
            return rows + ["Stars", *STAR_ROWS]
        if self.tab == 3: return [*COLOR_ROWS[:7], "All colours", *COLOR_ROWS[7:]]
        if self.tab == 4: return DITHER_ROWS
        if self.tab == 5: return ["Light", *LIGHT_ROWS, "Mouse", *EFFECT_ROWS[:4], "Screen", *EFFECT_ROWS[4:]]
        return MOTION_ROWS

    def unused(self, s):
        """Whether a setting has no effect right now, so it can be dimmed."""
        v, k = self.values, s.key
        style, on = v["dither/style"], v["dither/enabled"]
        if k.startswith("dither/") and k != "dither/enabled":
            if not on and k != "dither/softness": return True
            if k == "dither/characters": return style != "ascii"
            if k == "dither/tones": return style not in ("bayer2", "bayer4", "bayer8", "weave", "noise")
            if k == "dither/gap": return style not in ("bayer2", "bayer4", "bayer8", "weave", "noise") or v["dither/pixel_size"] < 3
            if k == "dither/strength": return style == "smooth"
        if k == "effects/mouse_glow_size": return v["effects/mouse_glow"] == 0
        if k == "effects/click_star_life": return not v["effects/click_stars"]
        if k.startswith("circuit/light_"): return v["circuit/lights"] == 0
        if k == "circuit/pulse": return v["circuit/waves"] == 0
        if k == "effects/scanline_size": return v["effects/scanlines"] == 0
        if k == "nebula/scale": return v["nebula/amount"] == 0
        if k in ("stars/size", "stars/twinkle"): return v["stars/amount"] == 0
        if k == "colors/ring": return v["scene/type"] not in ("hole", "horizon", "circuit")
        return False

    def current(self):
        rows = self.settings()
        i = min(self.rows[self.tab], len(rows) - 1)
        while isinstance(rows[i], str): i += 1
        self.rows[self.tab] = i
        return rows[i]

    def move(self, d):
        n = len(self.names()) if self.tab < 2 else len(self.settings())
        if not n: return
        i = self.rows[self.tab]
        if self.tab < 2:
            self.rows[self.tab] = max(0, min(n - 1, i + d)) if abs(d) > 1 else (i + d) % n
            self.browse()
            return
        rows, one = self.settings(), 1 if d > 0 else -1
        i = max(0, min(n - 1, i + d)) if abs(d) > 1 else (i + d) % n
        while isinstance(rows[i], str): i = (i + one) % n
        self.rows[self.tab] = i

    def adjust(self, s, d, big):
        v = self.values[s.key]
        if s.kind == "num":
            step = s.step * (10 if big else 1)
            v = min(s.hi, max(s.lo, round(round(v / s.step) * s.step + d * step, 6)))
        elif s.kind == "bool": v = not v
        elif s.kind == "enum": v = s.lo[(s.lo.index(v) + d) % len(s.lo)]
        elif s.kind == "text": v = RAMPS[(RAMPS.index(v) + d) % len(RAMPS)] if v in RAMPS else RAMPS[0]
        elif s.kind == "color":
            if v == "auto": v = self.resolved(s.key)
            h, sat, l = to_hsl(v)
            if sat < 5: self.message = "This is a grey. Press enter to set its hue and saturation."
            v = from_hsl(h + d * (30 if big else 5), sat, l)
        self.change({s.key: v}, s.key)

    def resolved(self, key):
        """A colour with auto replaced by what is drawn."""
        v = self.values[key]
        if v != "auto": return v
        return self.values["colors/secondary" if key == "colors/nebula" else "colors/primary"]

    # ---- typing
    def ask(self, prompt, text, done):
        self.mode, self.prompt, self.text, self.done = "type", prompt, text, done

    def type_value(self, s):
        def done(text):
            v = parse(s, text)
            if v is None:
                self.message = f"“{text}” isn't valid for {s.label.lower()}."
            else: self.change({s.key: v})
        v = self.values[s.key]
        self.ask(f"{s.label}: ", v if s.kind == "text" and v not in RAMPS else "", done)

    def save(self):
        """Saves a style, or just the colours on the Themes tab."""
        tab = 1 if self.tab == 1 else 0
        path, what = (MY_THEMES, "theme") if tab else (MY_STYLES, "style")
        if self.before is not None: self.keep()

        def store(name):
            save_mine(path, name, theme_text(self.values) if tab else style_text(self.values))
            self.load_lists()
            self.using[tab] = name
            self.rows[tab] = [None, *self.lists[tab]].index(name)
            self.message = f"Saved {name}. It's in the {TABS[tab]} tab."

        def done(text):
            name = clean_name(text)
            clash = taken(path, name)
            old = next((n for n in self.own[tab] if n.lower() == name.lower()), None)
            if not name: self.message = "Not saved: it needs a name."
            elif clash: self.message = f"{clash} is built in. Pick another name."
            elif old and old != self.using[tab]:
                self.ask(f"You already have {old}. Replace it? y/n: ", "",
                         lambda a: store(name) if a.strip().lower() in ("y", "yes") else setattr(self, "message", "Not saved."))
            else: store(name)
        self.ask("Save these colours as: " if tab else "Save this style as: ", self.using[tab] or "", done)

    def own_pick(self, verb):
        """The selected row if it is one of yours."""
        name = self.picked()
        if name in self.own[self.tab]: return name
        self.message = f"Only {TABS[self.tab].lower()} you saved can be {verb}."

    def rename(self):
        tab, path, old = self.tab, (MY_STYLES, MY_THEMES)[self.tab], self.own_pick("renamed")
        if old is None: return

        def done(text):
            name = clean_name(text)
            if not name or name == old: self.message = "Not renamed."
            elif taken(path, name) or any(n != old and n.lower() == name.lower() for n in self.own[tab]): self.message = f"{name} is already in use."
            else:
                self.stop_browsing()
                write_mine(path, {name if n == old else n: kv for n, kv in mine(path).items()})
                self.load_lists()
                if self.using[tab] == old: self.using[tab] = name
                self.message = f"Renamed {old} to {name}."
        self.ask("New name: ", old, done)

    def delete(self):
        tab, path, name = self.tab, (MY_STYLES, MY_THEMES)[self.tab], self.own_pick("deleted")
        if name is None: return

        def done(answer):
            if answer.strip().lower() not in ("y", "yes"): return
            self.stop_browsing()
            write_mine(path, {n: kv for n, kv in mine(path).items() if n != name})
            self.load_lists()
            if self.using[tab] == name: self.using[tab] = None
            self.rows[tab] = 0
            self.message = f"Deleted {name}. Your wallpaper is unchanged."
        self.ask(f"Delete {name}? y/n: ", "", done)

    def randomise(self):
        parts = {0: (random_scene, random_colors, random_dither), 1: (random_colors,), 2: (random_scene,), 3: (random_colors,), 4: (random_dither,)}.get(self.tab)
        if not parts:
            self.message = "Nothing to randomise on this tab."
            return
        self.stop_browsing()
        changes = {}
        for f in parts: changes |= f()
        self.change(changes)
        self.message = "Randomised. Press x for another or u to undo."

    # ---- keys
    def press(self, k):
        self.message = ""
        if self.mode == "type":
            if k == "enter":
                self.mode = None
                self.done(self.text)
            elif k in ("esc", "quit"): self.mode = None
            elif k == "backspace": self.text = self.text[:-1]
            elif len(k) == 1: self.text += k
            return True
        if k == "quit" or (k == "q" and not self.mode):
            self.stop_browsing()
            return False
        if self.mode == "help":
            self.mode = None
            return True
        if self.mode == "color": return self.press_color(k)

        if k in ("tab", "backtab") or (k.isdigit() and 1 <= int(k) <= len(TABS)):
            self.stop_browsing()
            self.tab = int(k) - 1 if k.isdigit() else (self.tab + (1 if k == "tab" else -1)) % len(TABS)
        elif k in ("up", "k"): self.move(-1)
        elif k in ("down", "j"): self.move(1)
        elif k == "pgup": self.move(-10)
        elif k == "pgdn": self.move(10)
        elif k == "home": self.move(-999)
        elif k == "end": self.move(999)
        elif k == "?": self.mode = "help"
        elif k == "u": self.step_history(self.undo, self.redo, "undo")
        elif k == "r": self.step_history(self.redo, self.undo, "redo")
        elif k == "x": self.randomise()
        elif k == "s": self.save()
        elif k == "o":
            self.stop_browsing()
            self.change(self.start)
            self.message = "Back to how it was when you opened the editor."
        elif k == " ":
            self.stop_browsing()
            self.change({"dither/enabled": not self.values["dither/enabled"]})
            self.message = "Dithering " + ("on." if self.values["dither/enabled"] else "off.")
        elif self.tab < 2: self.press_list(k)
        else: self.press_row(k)
        return True

    def press_list(self, k):
        if k == "enter":
            if self.picked() is None: self.save()
            else: self.keep()
        elif k == "esc":
            if self.before is not None: self.message = "Put back what you had."
            self.stop_browsing()
        elif k == "delete": self.delete()
        elif k == "n": self.rename()

    def press_row(self, k):
        s = self.current()
        if k in ("left", "h", "right", "l", "LEFT", "H", "RIGHT", "L"):
            self.adjust(s, 1 if k in ("right", "l", "RIGHT", "L") else -1, k in ("LEFT", "H", "RIGHT", "L"))
        elif k in ("backspace", "delete"):
            self.change({s.key: s.default})
            self.message = f"{s.label} is back to {show(s.default)}."
        elif k == "enter":
            if s.kind in ("bool", "enum"): self.adjust(s, 1, False)
            elif s.kind == "color":
                self.open_color(s)
            else: self.type_value(s)

    def press_color(self, k):
        s, d = self.current(), {"left": -1, "h": -1, "right": 1, "l": 1, "LEFT": -10, "H": -10, "RIGHT": 10, "L": 10}.get(k)
        if d:
            if self.channel == 0: self.hsl[0] = (self.hsl[0] + d * 3) % 360
            else: self.hsl[self.channel] = max(0, min(100, self.hsl[self.channel] + d))
            self.change({s.key: from_hsl(*self.hsl)}, s.key)
        elif k in ("up", "k", "down", "j", "tab"): self.channel = (self.channel + (-1 if k in ("up", "k") else 1)) % 3
        elif k == "#":
            def done(text):
                v = parse(s, text)
                if v is None: self.message = f"“{text}” isn't a colour. Try #ff8800."
                else: self.change({s.key: v})
            self.ask(f"{s.label}: ", "#", done)
        elif k == "a" and s.default == "auto":
            self.change({s.key: "auto"})
            self.mode = None
        elif k in ("enter", "esc", "q"): self.mode = None
        return True

    # ---- mouse
    def mouse(self, ev):
        """Returns False to quit, like press."""
        if ev.kind in ("drag", "release"):
            if self.held and ev.kind == "drag":
                action, x, size = self.held
                action(ev._replace(off=max(0, min(size - 1, ev.x - x)), size=size))
            if ev.kind == "release": self.held = None
            return True
        # exact spots come before ones that cover a whole line
        hits = sorted((w, x, a) for y, x, w, a in self.spots if y == ev.y and x <= ev.x < x + w) if self.spots else []
        hint = bool(self.spots) and ev.y == self.hint_line
        if self.mode == "help" or (self.mode == "type" and not hint): return self.press("esc") if ev.kind == "press" else True
        self.message = "" if ev.kind in ("press", "right") else self.message
        for w, x, action in hits:
            done = action(ev._replace(off=ev.x - x, size=w))
            if done == "pass": continue
            if ev.kind == "press" and not hint: self.held = (action, x, w)
            return done is not False
        if ev.kind in ("up", "down") and self.mode is None: self.move(-1 if ev.kind == "up" else 1)
        return True

    def on_key(self, key):
        """Clicking a key hint presses the key."""
        return lambda ev: self.press(key) if ev.kind == "press" else "pass"

    def on_tab(self, i):
        def act(ev):
            if ev.kind != "press": return "pass"
            self.stop_browsing()
            self.mode, self.tab = None, i
        return act

    def on_choice(self, i):
        def act(ev):
            if ev.kind == "drag": return
            if ev.kind != "press": return "pass"
            again = i == self.rows[self.tab] and self.before is not None
            self.rows[self.tab] = i
            if again: self.keep()
            else: self.browse()
            if i == 0: self.save()
        return act

    def on_row(self, s, i, change=None):
        """Selects a row, then hands the event to change if there is one."""
        def act(ev):
            if ev.kind in ("up", "down"):
                if change is None or self.mode: return "pass"
                self.rows[self.tab] = i
                self.adjust(s, 1 if ev.kind == "up" else -1, False)
                return
            if self.mode == "color" and (i != self.rows[self.tab] or ev.kind == "right"): self.mode = None
            self.rows[self.tab] = i
            if ev.kind == "right":
                self.change({s.key: s.default})
                self.message = f"{s.label} is back to {show(s.default)}."
            elif change: change(ev)
        return act

    def on_slider(self, i):
        """A colour slider."""
        def act(ev):
            self.channel = i
            if ev.kind in ("press", "drag"): self.hsl[i] = ev.off / max(1, ev.size - 1) * (359 if i == 0 else 100)
            elif ev.kind in ("up", "down"):
                d = 1 if ev.kind == "up" else -1
                self.hsl[i] = (self.hsl[i] + d * 3) % 360 if i == 0 else max(0, min(100, self.hsl[i] + d))
            else: return "pass"
            s = self.current()
            self.change({s.key: from_hsl(*self.hsl)}, s.key)
        return act

    def open_color(self, s):
        self.mode, self.channel, self.hsl = "color", 0, to_hsl(self.resolved(s.key))

    # ---- drawing
    def stretched(self, s): return s.lo >= 0 and s.hi > 3

    def row(self, s, on, cols, i):
        on_press = lambda f: self.on_row(s, i, lambda ev: f() if ev.kind == "press" else None)
        v, lead = self.values[s.key], ("› " if on else "  ", BOLD)
        label = (f"{s.label:<17}", BOLD if on else DIM if self.unused(s) else "")
        lead = ("", WHOLE, self.on_row(s, i)), lead
        changed = ("•" if v != s.default else " ", DIM)
        if s.kind == "num":
            n = max(8, min(28, cols - 50))
            # wide ranges are mostly unused at the top, so the bar is stretched toward the low end
            q = (v - s.lo) / (s.hi - s.lo)
            fill = round((q ** .5 if self.stretched(s) else q) * n)
            type_it, bar = on_press(lambda: self.type_value(s)), self.on_row(s, i, lambda ev: self.slide(s, ev))
            return [*lead, label, changed, (f" {show(v):>7}  ", BOLD if on else "", type_it), ("━" * fill, fg(self.resolved("colors/secondary")) if self.visible_accent() else "", bar), ("─" * (n - fill), DIM, bar)]
        if s.kind == "color":
            pick = on_press(lambda: self.open_color(s))
            return [*lead, label, changed, (f" {v:>7}  ", BOLD if on else "", pick), ("      ", bg(self.resolved(s.key)), pick)]
        if s.kind == "bool": return [*lead, label, changed, ("  ● on " if v else "  ○ off", BOLD if on else "", on_press(lambda: self.adjust(s, 1, False)))]
        if s.kind == "enum":
            if 21 + sum(len(o) + 2 for o in s.lo) > cols:
                return [*lead, label, changed, (f"  ‹ {v} ›", BOLD if on else "", on_press(lambda: self.adjust(s, 1, False))), (f"  {s.lo.index(v) + 1} of {len(s.lo)}", DIM)]
            out = [*lead, label, changed, (" ", "")]
            for o in s.lo: out.append((f" {o} ", INV if o == v else DIM, on_press(lambda o=o: self.change({s.key: o}))))
            return out
        return [*lead, label, changed, (f"  {v}", BOLD if on else "", on_press(lambda: self.type_value(s)))]

    def slide(self, s, ev):
        """Sets a number from a place on its bar."""
        if ev.kind not in ("press", "drag"): return
        q = ev.off / max(1, ev.size - 1)
        v = s.lo + (q * q if self.stretched(s) else q) * (s.hi - s.lo)
        self.change({s.key: min(s.hi, max(s.lo, round(round(v / s.step) * s.step, 6)))}, s.key)

    def visible_accent(self):
        return max(rgb(self.resolved("colors/secondary"))) > 90

    def swatch(self, theme):
        cells = []
        for key in ("background", "primary", "secondary", "nebula"):
            v = theme[f"colors/{key}"]
            cells.append(("   ", bg(theme["colors/secondary"] if v == "auto" else v)))
        return cells

    def body(self, cols):
        if self.mode == "help": return [[], *([(f"  {a:<32}", BOLD), (b, "")] for a, b in HELP), [], [("  Press any key to go back.", DIM)]], 0
        if self.tab < 2:
            out = []
            for i, name in enumerate(self.names()):
                on = i == self.rows[self.tab]
                line, lead = ("", WHOLE, self.on_choice(i)), ("› " if on else "  ", BOLD)
                if name is None:
                    out.append([line, lead, ("+ Save what I have now as my own " + ("theme" if self.tab else "style"), BOLD if on else "")])
                    continue
                v = self.lists[self.tab][name]
                note = "" if self.tab else f"  {v['scene/type']:<9}{v['dither/style'] if v['dither/enabled'] else 'no dither':<10}"
                if name in self.own[self.tab]: note += "  yours"
                label = name if width(name) <= 24 else name[:23] + "…"
                out.append([line, lead, (label + " " * (25 - width(label)), BOLD if on else ""), *self.swatch(v), (note, DIM)])
            return out, self.rows[self.tab]
        cur = self.current()
        rows = self.settings()
        out = [[(f"  {s}", DIM)] if isinstance(s, str) else self.row(s, s is cur, cols, i) for i, s in enumerate(rows)]
        at = self.rows[self.tab]
        if self.mode == "color":
            names, tops = ("Hue", "Saturation", "Lightness"), (360, 100, 100)
            sub = []
            for i, name in enumerate(names):
                n, q, slider = 30, self.hsl[i] / tops[i], self.on_slider(i)
                bar = []
                for j in range(n):
                    h = list(self.hsl)
                    h[i] = j / (n - 1) * tops[i]
                    if i == 0: h[1], h[2] = 90, 55
                    bar.append(("┃" if j == round(q * (n - 1)) else " ", bg(from_hsl(*h)) + ";1;" + ("30" if h[2] > 50 else "97"), slider))
                sub.append([("    › " if i == self.channel else "      ", BOLD), (f"{name:<13}", BOLD if i == self.channel else ""), (f"{self.hsl[i]:>4.0f}  ", ""), *bar])
            out[at + 1:at + 1] = sub
            at += self.channel + 1
        return out, at

    def draw(self, screen):
        cols, rows = os.get_terminal_size(screen.fd)
        head = [("  ", "")]
        for i, t in enumerate(TABS): head += [(f" {t} " if cols >= 66 else f" {t[:5]} ", INV if i == self.tab else DIM, self.on_tab(i))]
        body, at = self.body(cols)
        room = max(1, rows - 6)
        top = max(0, min(self.top[self.tab], max(0, len(body) - room)))
        top = max(at - room + 1, min(top, at))
        self.top[self.tab] = top
        view = body[top:top + room]
        view += [[]] * (room - len(view))
        more = f"  {at + 1} of {len(body)}" if len(body) > room else ""

        if self.mode == "type": info, keys = [(f"  {self.prompt}", BOLD), (self.text, ""), ("█", "")], "enter accept   esc cancel"
        elif self.message: info, keys = [(f"  {self.message}", "")], None
        elif self.mode == "color": info, keys = [("  Press # to type a colour code" + (", or a for auto." if self.current().default == "auto" else "."), DIM)], None
        elif self.mode == "help": info, keys = [], ""
        elif self.tab < 2:
            info = [(f"  Showing {self.browsed}. Enter keeps it, esc puts yours back." if self.before is not None else
                     "  Press enter to name and save it." if self.picked() is None else
                     "  Move to try one on the desktop. Themes change only the colours." if self.tab else "  Move to try one on the desktop.", DIM)]
            keys = None
        else: info, keys = [("  " + self.current().help, DIM)], None
        if keys is None:
            keys = ("up/down channel   left/right change   enter done" if self.mode == "color" else
                    ("up/down try   enter keep   n rename   delete   s save   ? help   q quit" if self.picked() in self.own[self.tab] else
                     "up/down try   enter keep   x random   u undo   s save   ? help   q quit") if self.tab < 2 else
                    "left/right change   enter edit   x random   u undo   s save   ? help   q quit")
        # each hint starts with its key, so it can be clicked
        hints, pressable = [], {"enter", "esc", "x", "u", "s", "n", "delete", "?", "q"}
        for hint in filter(None, keys.split("   ")):
            key = hint.split()[0]
            hints += [("  " if not hints else "   ", ""), (hint, DIM, self.on_key(key) if key in pressable else None)]
        self.hint_line = min(rows, room + 6) - 1
        self.spots = screen.draw([head, [], *view, [(more, DIM)], info, [], hints])

    def run(self):
        with Screen() as screen:
            try:
                while True:
                    self.draw(screen)
                    k = screen.key(1)
                    if k is None: self.conf.reload()  # someone else may have edited the file
                    elif not (self.mouse(k) if isinstance(k, Mouse) else self.press(k)): break
            finally:
                self.stop_browsing()  # also when the terminal is closed mid-preview


def main():
    ap = argparse.ArgumentParser(description="Live editor for the Horizon wallpaper. Run it without options to open the editor.")
    ap.add_argument("--list", action="store_true", help="list the styles and themes")
    ap.add_argument("--json", action="store_true", help="print the styles, themes and current settings, for the wallpaper settings page")
    ap.add_argument("--style", "--look", metavar="NAME", help="switch to a style")
    ap.add_argument("--theme", metavar="NAME", help="switch to a colour theme")
    ap.add_argument("--set", metavar="KEY=VALUE", action="append", default=[], help="change one setting, such as dither/style=ascii")
    ap.add_argument("--random", action="store_true", help="randomise the scene, colours and dither")
    ap.add_argument("--reset", action="store_true", help="put every setting back to its default")
    ap.add_argument("--save-style", metavar="NAME", help="save the current settings as your own style, after any other changes")
    ap.add_argument("--save-theme", metavar="NAME", help="save the current colours as your own theme")
    a = ap.parse_args()

    if a.json:
        print(catalogue())
        return
    if a.list:
        for title, names, path in (("Styles:", styles(), MY_STYLES), ("\nThemes:", themes(), MY_THEMES)):
            own = mine(path)
            print(title, *(n + " (yours)" * (n in own) for n in names), sep="\n  ")
        return
    changes = {s.key: s.default for s in ALL} if a.reset else {}
    if a.random: changes |= random_scene() | random_colors() | random_dither()
    for name, options, what in ((a.style, styles(), "style"), (a.theme, themes(), "theme")):
        if name is None: continue
        found = {n.lower(): v for n, v in options.items()}.get(name.lower())
        if found is None: ap.error(f"no {what} called {name!r}; see --list")
        changes |= found
    for item in a.set:
        key, eq, text = item.partition("=")
        s = BY_KEY.get(key.strip())
        if not s: ap.error(f"no setting called {key!r}; they are listed in {CONF}")
        v = parse(s, text) if eq else None
        if v is None: ap.error(f"{text!r} isn't valid for {key}")
        changes[s.key] = v
    saves = [(path, clean_name(n), text) for path, n, text in
             ((MY_STYLES, a.save_style, style_text), (MY_THEMES, a.save_theme, theme_text)) if n is not None]
    for path, name, _ in saves:
        if not name: ap.error("a saved style or theme needs a name")
        if clash := taken(path, name): ap.error(f"{clash} is built in; pick another name")
    if changes or saves:
        conf = Conf()
        conf.update(changes)
        for path, name, text in saves:
            save_mine(path, name, text(conf.values))
            print(f"Saved {name}.")
        return
    if not (sys.stdin.isatty() and sys.stdout.isatty()): ap.error("the editor needs a terminal")
    App().run()


if __name__ == "__main__":
    main()
