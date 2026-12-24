#!/usr/bin/env python3
"""Turns the website's circuit boards into textures for the circuit scene.
Only needed when a board changes: tools/make-boards.py ../aram-ap.github.io [board ...]
Needs rsvg-convert and ImageMagick.

board-NAME.png        red: copper. green: closeness to the net that owns the pixel in
                      the other file: 255 on its copper, fading out around it.
board-NAME-paths.png  red: the net's number, 0 for none. green, blue: high and low byte of the distance
                      along the net from its start, where 65535 is REACH times the board's longer side.
"""
import heapq, json, math, subprocess, sys, tempfile
from collections import defaultdict
from pathlib import Path

BOARDS = {"flight": "MFC_RSX_25", "wrist": "daredevil_wrist_module", "chris": "mini_chris_box"}
OUT = Path(__file__).resolve().parent.parent / "package/contents/images"
SIZE, REACH, HALO, MIN_WIDTH = 2048, 8, 30, 7
MIN_NET = 150  # shorter nets carry no lights; they would only flicker


def near(p, a, b):
    """Distance from p to the segment ab, and how far along it the nearest point is (0 to 1)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    q = dx * dx + dy * dy
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / q)) if q else 0
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy), t


def in_pad(p, x, y):
    if p[0] == 0: return math.hypot(x - p[1], y - p[2]) <= p[3]
    if p[0] == 1: return p[1] <= x <= p[1] + p[3] and p[2] <= y <= p[2] + p[4]
    pts, inside = list(zip(p[1::2], p[2::2])), False
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: inside = not inside
    return inside


def touches(p, x, y, reach):
    """Whether copper reaching `reach` around (x, y) touches the pad."""
    if p[0] == 0: return math.hypot(x - p[1], y - p[2]) <= p[3] + reach
    if in_pad(p, x, y): return True
    x0, y0, x1, y1 = pad_box(p)
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)] if p[0] == 1 else list(zip(p[1::2], p[2::2]))
    return any(near((x, y), a, c)[0] <= reach for a, c in zip(pts, pts[1:] + pts[:1]))


def pad_box(p):
    if p[0] == 0: return p[1] - p[3], p[2] - p[3], p[1] + p[3], p[2] + p[3]
    if p[0] == 1: return p[1], p[2], p[1] + p[3], p[2] + p[4]
    return min(p[1::2]), min(p[2::2]), max(p[1::2]), max(p[2::2])


def make(name, site):
    b = json.loads((site / f"src/home/board_{BOARDS[name]}.json").read_text())
    pos, up = [], []  # nodes, and a union-find over them

    def node(p): pos.append(p); up.append(len(up)); return len(up) - 1
    def find(i):
        while up[i] != i: up[i] = up[up[i]]; i = up[i]
        return i
    def join(i, j): up[find(i)] = find(j)

    segs, ends, runs = [], [], []  # [node, node, width, trace]; (node, trace, width); (nodes, width)
    for ti, t in enumerate(b["t"]):
        ids = [node(p) for p in zip(t[1::2], t[2::2])]
        runs.append((ids, t[0]))
        ends += [(ids[0], ti, t[0]), (ids[-1], ti, t[0])]
        segs += [[i, j, t[0], ti] for i, j in zip(ids, ids[1:]) if pos[i] != pos[j]]

    # ends that touch each other, or land on the side of another trace, are connected
    CELL = 100
    grid = defaultdict(set)
    for k, (i, j, w, _) in enumerate(segs):
        (x1, y1), (x2, y2) = pos[i], pos[j]
        for gx in range(int((min(x1, x2) - w) // CELL), int((max(x1, x2) + w) // CELL) + 1):
            for gy in range(int((min(y1, y2) - w) // CELL), int((max(y1, y2) + w) // CELL) + 1): grid[gx, gy].add(k)
    cuts = defaultdict(list)
    for e, ti, w in ends:
        x, y = pos[e]
        for k in grid[int(x // CELL), int(y // CELL)]:
            i, j, w2, tj = segs[k]
            if tj == ti: continue
            d, t = near((x, y), pos[i], pos[j])
            if d <= max(3, w2 * .4): cuts[k].append((t, e))
    links = defaultdict(list)
    for k, (i, j, *_ ) in enumerate(segs):
        chain, whole = [(0, i), *sorted(cuts[k]), (1, j)], math.dist(pos[i], pos[j])
        for (t1, n1), (t2, n2) in zip(chain, chain[1:]):
            links[n1].append((n2, (t2 - t1) * whole)); links[n2].append((n1, (t2 - t1) * whole))

    # a pad may be several overlapping shapes and an outline; they all light up together
    def short(i, j): links[i].append((j, 0)); links[j].append((i, 0))
    pads, boxes = [], [pad_box(p) for p in b["p"]]
    for p, (x0, y0, x1, y1) in zip(b["p"], boxes):
        hub = node(((x0 + x1) / 2, (y0 + y1) / 2))
        for (q, other), (u0, v0, u1, v1) in zip(pads, boxes):
            a0, b0, a1, b1 = max(x0, u0), max(y0, v0), min(x1, u1), min(y1, v1)
            if a0 <= a1 and b0 <= b1 and any(in_pad(p, x, y) and in_pad(q, x, y) for x in (a0 + (a1 - a0) * k / 6 for k in range(7))
                                             for y in (b0 + (b1 - b0) * k / 6 for k in range(7))): short(hub, other)
        for ids, w in runs:
            m = w / 2 + 1
            hit = [x0 - m <= pos[e][0] <= x1 + m and y0 - m <= pos[e][1] <= y1 + m and touches(p, *pos[e], m) for e in ids]
            for e in ids if all(hit) else [e for e, h in ((ids[0], hit[0]), (ids[-1], hit[-1])) if h]: short(hub, e)
        pads.append((p, hub))
    for n, ls in links.items():
        for m, _ in ls: join(n, m)

    nets = defaultdict(list)
    for n in range(len(pos)): nets[find(n)].append(n)

    def walk(start):
        dist, todo = {start: 0}, [(0, start)]
        while todo:
            d, n = heapq.heappop(todo)
            if d > dist[n]: continue
            for m, l in links[n]:
                if d + l < dist.get(m, math.inf): dist[m] = d + l; heapq.heappush(todo, (d + l, m))
        return dist

    # each net starts at one of its two farthest-apart ends, so lights make the longest trip
    dist, number, layer, count, longest = {}, {}, {}, 0, 0
    for net in sorted(nets.values(), key=lambda ns: min(pos[n] for n in ns)):
        far = walk(net[0]); a = max(far, key=far.get)
        far = walk(a); z = max(far, key=far.get)
        if far[z] < MIN_NET: continue
        count += 1
        longest = max(longest, far[z])
        if count % 2: far = walk(z)
        dist |= far
        for n in far: number[n], layer[n] = count * 97 % 255 + 1, count

    # draw: on copper the net on top owns the pixel, so crossings stay clean; around it, the closest does
    W, H = b["w"], b["h"]
    sx, sy, unit = SIZE / W, SIZE / H, 65535 / REACH / max(W, H)
    best, data, halo = [math.inf] * SIZE ** 2, bytearray(3 * SIZE ** 2), bytearray(SIZE ** 2)

    def put(at, rank, near, n, d):
        best[at] = rank
        halo[at] = near
        v = min(65535, round(d * unit))
        data[3 * at:3 * at + 3] = bytes((n, v >> 8, v & 255))

    for i, j, w, _ in segs:
        if i not in dist: continue
        a, c, r = pos[i], pos[j], max(w, MIN_WIDTH) / 2
        whole, da, dc, n, far = math.dist(a, c), dist[i], dist[j], number[i], r + HALO
        for py in range(max(0, int((min(a[1], c[1]) - far) * sy)), min(SIZE, int((max(a[1], c[1]) + far) * sy) + 1)):
            y = (py + .5) / sy
            # the part of this row within reach of the segment
            lo, hi = min(a[0], c[0]), max(a[0], c[0])
            if abs(c[1] - a[1]) > 1:
                slope, pad = (c[0] - a[0]) / (c[1] - a[1]), far * whole / abs(c[1] - a[1])
                mid = a[0] + (y - a[1]) * slope
                lo, hi = max(lo, mid - pad), min(hi, mid + pad)
            for px in range(max(0, int((lo - far) * sx)), min(SIZE, int((hi + far) * sx) + 1)):
                d, t = near(((px + .5) / sx, y), a, c)
                if d > far: continue
                at = py * SIZE + px
                rank = d / r - 2 * layer[i] if d <= r else d - r
                if rank < best[at]: put(at, rank, round(255 * min(1, 1 - (d - r) / HALO)), n, min(da + t * whole, dc + (1 - t) * whole))
    for p, e in pads:
        if e not in dist: continue
        x0, y0, x1, y1 = pad_box(p)
        for py in range(max(0, int(y0 * sy)), min(SIZE, int(y1 * sy) + 1)):
            for px in range(max(0, int(x0 * sx)), min(SIZE, int(x1 * sx) + 1)):
                if in_pad(p, (px + .5) / sx, (py + .5) / sy): put(py * SIZE + px, -math.inf, 255, number[e], dist[e])

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{SIZE}" height="{SIZE}" preserveAspectRatio="none" viewBox="0 0 {W} {H}">'
           '<rect width="100%" height="100%"/><g fill="none" stroke="#fff" stroke-linecap="round" stroke-linejoin="round">']
    pts = lambda v: " ".join(f"{x},{y}" for x, y in zip(v[::2], v[1::2]))
    svg += [f'<polyline points="{pts(t[1:])}" stroke-width="{max(t[0], MIN_WIDTH)}"/>' for t in b["t"]] + ['</g><g fill="#fff">']
    svg += [f'<circle cx="{p[1]}" cy="{p[2]}" r="{p[3]}"/>' if p[0] == 0 else
            f'<rect x="{p[1]}" y="{p[2]}" width="{p[3]}" height="{p[4]}"/>' if p[0] == 1 else
            f'<polygon points="{pts(p[1:])}"/>' for p in b["p"]] + ["</g></svg>"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "copper.svg").write_text("".join(svg))
        (tmp / "halo.pgm").write_bytes(b"P5 %d %d 255\n" % (SIZE, SIZE) + halo)
        (tmp / "paths.ppm").write_bytes(b"P6 %d %d 255\n" % (SIZE, SIZE) + data)
        subprocess.run(["rsvg-convert", tmp / "copper.svg", "-o", tmp / "copper.png"], check=True)
        subprocess.run(["magick", tmp / "copper.png", "-alpha", "off", "-colorspace", "gray", tmp / "halo.pgm", "(", "-clone", "0", "-evaluate", "set", "0", ")",
                        "-set", "colorspace", "sRGB", "-combine", "-strip", "-depth", "8", f"PNG24:{OUT / f'board-{name}.png'}"], check=True)
        subprocess.run(["magick", tmp / "paths.ppm", "-strip", "-depth", "8", f"PNG24:{OUT / f'board-{name}-paths.png'}"], check=True)
        back = subprocess.run(["magick", OUT / f"board-{name}-paths.png", "-depth", "8", "rgb:-"], check=True, capture_output=True).stdout
        assert back == data, "the path data changed on the way to PNG"
    print(f"{name}: {len(b['t'])} traces, {count} nets with lights, longest {longest / max(W, H):.2f} board lengths")


if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    for name in sys.argv[2:] or BOARDS: make(name, Path(sys.argv[1]))
