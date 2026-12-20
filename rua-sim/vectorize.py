"""Turn a black-on-white line drawing (an image) into pen strokes.

  python vectorize.py drawing.png strokes.json [--preview strokes.png]

Output is the strokes.json that draw_strokes.py reads: a list of polylines of [x, y] in metres, x up the
picture from 0 to --height, y to the picture's left, centred on 0. The whole image is the box, so
pass draw_strokes.py --box HEIGHT WIDTH to keep the picture where it sits in the image.
Needs numpy and Pillow only.
"""
import argparse, json, math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw


def thin(b):
    """Zhang-Suen thinning: reduce every line to one pixel wide."""
    b = np.pad(b.astype(np.uint8), 1)
    while True:
        changed = False
        for phase in (0, 1):
            n = [np.roll(b, s, (0, 1)) for s in ((1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1))]
            p2, p3, p4, p5, p6, p7, p8, p9 = n                       # up, up-right, right, ... clockwise
            count = sum(n)
            turns = sum((n[i] == 0) & (n[(i + 1) % 8] == 1) for i in range(8))
            cut = (b == 1) & (count >= 2) & (count <= 6) & (turns == 1)
            cut &= ((p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)) if phase == 0 else ((p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0))
            if cut.any(): b[cut] = 0; changed = True
        if not changed: return b[1:-1, 1:-1].astype(bool)


def trace(skel):
    """Walk the one-pixel lines into polylines of (row, col)."""
    pix = set(zip(*np.nonzero(skel)))
    def nb(p):
        r, c = p
        out = [(r + dr, c + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1) if (dr or dc) and (r + dr, c + dc) in pix]
        # where a straight neighbour exists, skip the diagonal that would cut the same corner
        return [q for q in out if q[0] == r or q[1] == c or not ((r, q[1]) in pix or (q[0], c) in pix)]
    adj = {p: nb(p) for p in pix}
    used, lines = set(), []
    def walk(a, b):
        line = [a, b]; used.add(frozenset((a, b)))
        while len(adj[line[-1]]) == 2:
            nxt = [q for q in adj[line[-1]] if q != line[-2]]
            if not nxt or frozenset((line[-1], nxt[0])) in used: break
            used.add(frozenset((line[-1], nxt[0]))); line.append(nxt[0])
        return line
    for p in [p for p in pix if len(adj[p]) != 2]:                 # from every end and junction
        for q in adj[p]:
            if frozenset((p, q)) not in used: lines.append(walk(p, q))
    for p in pix:                                                   # what is left are closed loops
        for q in adj[p]:
            if frozenset((p, q)) not in used:
                loop = walk(p, q)
                if loop[-1] != loop[0] and loop[0] in adj[loop[-1]]: loop.append(loop[0])
                lines.append(loop)
    return lines


def simplify(pts, eps):
    """Ramer-Douglas-Peucker."""
    if len(pts) < 3: return list(pts)
    if pts[0] == pts[-1]:                                           # a closed loop: simplify it as two halves
        h = len(pts) // 2
        return simplify(pts[:h + 1], eps)[:-1] + simplify(pts[h:], eps)
    keep = [0, len(pts) - 1]; stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        (ax, ay), (bx, by) = pts[i], pts[j]; d = math.hypot(bx - ax, by - ay) or 1e-9
        far, k = 0.0, None
        for m in range(i + 1, j):
            dist = abs((bx - ax) * (ay - pts[m][1]) - (ax - pts[m][0]) * (by - ay)) / d
            if dist > far: far, k = dist, m
        if k is not None and far > eps: keep.append(k); stack += [(i, k), (k, j)]
    return [pts[i] for i in sorted(keep)]


def merge(lines, gap=3.0, max_turn=70.0):
    """Join lines that meet end to end into longer strokes, straightest continuation first.

    Tracing cuts every line where it crosses or touches another; this carries the pen on through.
    """
    lines = [list(ln) for ln in lines]
    def heading(ln, at_end):                                        # direction of travel leaving / arriving at an end
        a, b = (ln[-1], ln[max(0, len(ln) - 6)]) if at_end else (ln[min(5, len(ln) - 1)], ln[0])
        return math.atan2(a[0] - b[0], a[1] - b[1])
    while True:
        best = None
        for i in range(len(lines)):
            for j in range(len(lines)):
                if i == j: continue
                for fi in (0, 1):                                   # use line i forwards or reversed, then line j
                    for fj in (0, 1):
                        a = lines[i][::-1] if fi else lines[i]; b = lines[j][::-1] if fj else lines[j]
                        d = math.dist(a[-1], b[0])
                        if d > gap: continue
                        turn = abs((math.degrees(heading(b, False) - heading(a, True)) + 180) % 360 - 180)
                        if turn <= max_turn and (best is None or (turn, d) < best[0]): best = ((turn, d), i, j, fi, fj)
        if best is None: return lines
        _, i, j, fi, fj = best
        a = lines[i][::-1] if fi else lines[i]; b = lines[j][::-1] if fj else lines[j]
        joined = a + (b[1:] if a[-1] == b[0] else b)
        lines = [ln for k, ln in enumerate(lines) if k not in (i, j)] + [joined]


def order(lines, join):
    """Nearest-end-first order, flipping lines as needed, and joining lines that meet end to end."""
    left, out, pos = list(lines), [], (0.0, 0.0)
    while left:
        i, flip = min(((i, f) for i in range(len(left)) for f in (0, 1)), key=lambda t: math.dist(pos, left[t[0]][-1 if t[1] else 0]))
        ln = left.pop(i); ln = ln[::-1] if flip else ln
        if out and math.dist(out[-1][-1], ln[0]) <= join: out[-1] += ln[1:] if out[-1][-1] == ln[0] else ln
        else: out.append(list(ln))
        pos = out[-1][-1]
    return out


def vectorize(image, height_m=0.15, work_px=420, dark=128, min_mm=6.0, max_strokes=120):
    """Image (path or PIL image) -> (strokes in metres, (height_m, width_m))."""
    im = (Image.open(image) if not isinstance(image, Image.Image) else image).convert("RGBA")
    im = Image.alpha_composite(Image.new("RGBA", im.size, (255, 255, 255, 255)), im).convert("L")
    s = work_px / im.height
    im = im.resize((max(1, round(im.width * s)), work_px), Image.LANCZOS)
    ink = np.asarray(im) < dark
    if ink.mean() > 0.5: ink = ~ink                                 # white lines on black: flip
    if not ink.any(): raise ValueError("the image has no dark lines to draw")
    mm = height_m * 1000 / work_px                                  # mm per working pixel
    lines = merge([ln for ln in trace(thin(ink)) if len(ln) > 1])   # long strokes: carry on through crossings
    lines = [simplify(ln, 0.8) for ln in lines]
    length = lambda ln: sum(math.dist(p, q) for p, q in zip(ln, ln[1:])) * mm
    lines = order([ln for ln in lines if len(ln) > 1], join=2.5)
    lines = [simplify(ln, 0.8) for ln in lines if length(ln) >= min_mm]
    if len(lines) > max_strokes: lines = order(sorted(lines, key=length, reverse=True)[:max_strokes], join=2.5)
    if not lines: raise ValueError("no line in the image is long enough to draw")
    H, W = ink.shape
    strokes = [[[round((H - r) * mm / 1000, 5), round((W / 2 - c) * mm / 1000, 5)] for r, c in ln] for ln in lines]
    return strokes, (height_m, round(W * mm / 1000, 5))


def preview(strokes, box, path, px_per_mm=4):
    H, W = box[0] * 1000, box[1] * 1000
    im = Image.new("RGB", (int(W * px_per_mm), int(H * px_per_mm)), (252, 250, 244)); dr = ImageDraw.Draw(im)
    for i, st in enumerate(strokes):
        pts = [((W / 2 - y * 1000) * px_per_mm, (H - x * 1000) * px_per_mm) for x, y in st]
        dr.line(pts, fill=(30, 40, 70), width=3, joint="curve"); dr.text(pts[0], str(i + 1), fill=(200, 60, 60))
    im.save(path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("image"); ap.add_argument("out")
    ap.add_argument("--height", type=float, default=0.15, help="picture height in metres at file scale")
    ap.add_argument("--max-strokes", type=int, default=120)
    ap.add_argument("--preview")
    a = ap.parse_args()
    strokes, box = vectorize(a.image, a.height, max_strokes=a.max_strokes)
    Path(a.out).write_text(json.dumps(strokes))
    if a.preview: preview(strokes, box, a.preview)
    line = sum(math.dist(p, q) for st in strokes for p, q in zip(st, st[1:]))
    print(f"{len(strokes)} strokes, {line:.2f} m of line, box {box[0]} x {box[1]} m -> {a.out}")
