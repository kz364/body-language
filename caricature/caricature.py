"""Face photo -> caricature line drawing -> pen strokes on the table (metres, robot frame).

    uv run python caricature.py [photo.jpg] [--exaggerate 1.8] [--no-hat] [--out out/]

With no photo it uses the public-domain 1863 Gardner portrait of Abraham Lincoln.

Pipeline
  1. MediaPipe FaceLandmarker: 478 face landmarks.
  2. Caricature: align MediaPipe's canonical (average) face to the landmarks, then push every
     landmark away from the average:  E = mean + k * (face - mean).  Classic "caricature generator"
     trick: whatever is unusual about this face gets more unusual.
  3. A smooth warp (thin-plate spline through the landmark displacements) carries everything
     else (hair, beard, ears) along with the exaggerated face.
  4b. Optional stovepipe hat, drawn on top; lines it covers are removed.
  4. Lines: head silhouette, hairline and beard edge from MediaPipe's hair/face segmenter; eyes,
     brows, nose, lips, irises from the landmarks; plus a few stock caricature lines
     (forehead wrinkles, cheek folds).
  5. Clean-up for the robot: smooth, simplify, drop tiny strokes, order to minimise pen travel,
     scale into the arm's comfortable drawing area.

Outputs (in --out): strokes.json (pen-down polylines, metres), moves.json (timed moves for
execution, see moves.py), preview.png.
"""
import argparse
import json
import urllib.request
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision
from PIL import Image
from scipy.interpolate import RBFInterpolator
from scipy.ndimage import binary_fill_holes, gaussian_filter, gaussian_filter1d, label
from skimage.measure import approximate_polygon, find_contours

import moves

ROOT = Path(__file__).parent
DL = ROOT / "models"            # downloaded on first run, not committed
MODEL_URLS = {
    "face_landmarker.task": "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
                            "face_landmarker/float16/1/face_landmarker.task",
    "selfie_multiclass.tflite": "https://storage.googleapis.com/mediapipe-models/image_segmenter/"
                                "selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite",
    "canonical_face_model.obj": "https://raw.githubusercontent.com/google-ai-edge/mediapipe/master/"
                                "mediapipe/modules/face_geometry/data/canonical_face_model.obj",
    "lincoln.jpg": "https://commons.wikimedia.org/w/index.php?title=Special:FilePath/"
                   "Abraham_Lincoln_O-77_matte_collodion_print.jpg&width=1000",
}


def ensure_models():
    DL.mkdir(exist_ok=True)
    for name, url in MODEL_URLS.items():
        if not (DL / name).exists():
            print("downloading", name)
            req = urllib.request.Request(url, headers={"User-Agent": "body-language-caricature/0.1"})
            with urllib.request.urlopen(req, timeout=60) as r:
                (DL / name).write_bytes(r.read())


# Drawing area on the table (robot frame, metres): x away from the robot, y to its left.
# Default drawing area. 15 cm tall for the hat. Sized from the simulated SO-101 and from
# read-only `rua preview-pose` checks on host3-robot18 (straight down, tool 40 mm up: x 120-300 mm).
AREA_X = (0.12, 0.27)
AREA_Y = (-0.055, 0.055)

C = vision.FaceLandmarksConnections
FEATURES = {
    "left_eye": C.FACE_LANDMARKS_LEFT_EYE, "right_eye": C.FACE_LANDMARKS_RIGHT_EYE,
    "left_brow": C.FACE_LANDMARKS_LEFT_EYEBROW, "right_brow": C.FACE_LANDMARKS_RIGHT_EYEBROW,
    "lips": C.FACE_LANDMARKS_LIPS, "nose": C.FACE_LANDMARKS_NOSE,
}
HAIR, FACE = 1, 3   # selfie_multiclass categories: 0 bg, 1 hair, 2 body skin, 3 face skin, 4 clothes


# --------------------------------------------------------------------------- perception
def detect(img_rgb):
    mpimg = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(img_rgb))
    fl = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(DL / "face_landmarker.task")), num_faces=1))
    res = fl.detect(mpimg)
    if not res.face_landmarks:
        raise SystemExit("no face found")
    h, w = img_rgb.shape[:2]
    lm = np.array([[p.x * w, p.y * h] for p in res.face_landmarks[0]])
    seg = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
        base_options=BaseOptions(model_asset_path=str(DL / "selfie_multiclass.tflite")),
        output_category_mask=True))
    cat = seg.segment(mpimg).category_mask.numpy_view().squeeze().copy()
    return lm, cat


def canonical_face():
    v = [l.split()[1:4] for l in (DL / "canonical_face_model.obj").read_text().splitlines()
         if l.startswith("v ")]
    v = np.array(v, float)[:468]
    return np.c_[v[:, 0], -v[:, 1]]           # image coords: y down


def similarity_fit(src, dst):
    """Best s,R,t with dst ≈ s R src + t (Umeyama)."""
    ms, md = src.mean(0), dst.mean(0)
    A, B = src - ms, dst - md
    U, S, Vt = np.linalg.svd(B.T @ A / len(A))
    D = np.diag([1, np.sign(np.linalg.det(U @ Vt))])
    R = U @ D @ Vt
    s = np.trace(np.diag(S) @ D) / (A ** 2).sum(1).mean()
    return lambda p: s * p @ R.T + (md - s * ms @ R.T)


# --------------------------------------------------------------------------- geometry helpers
def chain(edges):
    """Turn an undirected edge list into polylines (closed loops repeat their first point)."""
    adj = {}
    for e in edges:
        a, b = (e.start, e.end) if hasattr(e, "start") else e
        adj.setdefault(a, []).append(b); adj.setdefault(b, []).append(a)
    unused = {tuple(sorted((a, b))) for a in adj for b in adj[a]}
    paths = []
    while unused:
        ends = [n for n in adj if len(adj[n]) == 1 and any(tuple(sorted((n, m))) in unused for m in adj[n])]
        start = ends[0] if ends else next(iter(unused))[0]
        path, cur = [start], start
        while True:
            nxt = [m for m in adj[cur] if tuple(sorted((cur, m))) in unused]
            if not nxt:
                break
            unused.discard(tuple(sorted((cur, nxt[0])))); cur = nxt[0]; path.append(cur)
        paths.append(path)
    return paths


def mask_contours(mask, sigma=4.0):
    f = gaussian_filter(mask.astype(float), sigma)
    return [c[:, ::-1] for c in find_contours(np.pad(f, 1), 0.5)]   # (x, y), padding closes edges


def minus_near(paths, drawn, d=12.0):
    """Remove the parts of `paths` that lie within d px of lines already drawn (no double lines)."""
    if not drawn:
        return paths
    ref = np.vstack(drawn)
    out = []
    for p in paths:
        keep = np.array([np.min(np.sum((ref - q) ** 2, 1)) > d * d for q in p])
        lab, n = label(keep)
        out += [p[lab == i] for i in range(1, n + 1)]
    return out


def smooth(p, sigma):
    closed = len(p) > 3 and np.linalg.norm(p[0] - p[-1]) < 1e-6
    mode = "wrap" if closed else "nearest"
    q = np.c_[gaussian_filter1d(p[:, 0], sigma, mode=mode), gaussian_filter1d(p[:, 1], sigma, mode=mode)]
    if closed:
        q[-1] = q[0]
    return q


def arc(a, b, bulge, n=20):
    """Quadratic curve from a to b, bowed sideways by `bulge` (fraction of length)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    m = (a + b) / 2 + bulge * np.array([-(b - a)[1], (b - a)[0]])
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * a + 2 * (1 - t) * t * m + t ** 2 * b


def bezier(a, c, b, n=40):
    t = np.linspace(0, 1, n)[:, None]
    a, c, b = (np.asarray(v, float) for v in (a, c, b))
    return (1 - t) ** 2 * a + 2 * (1 - t) * t * c + t ** 2 * b


def line(a, b, n=40):
    return np.linspace(np.asarray(a, float), np.asarray(b, float), n)


def add_hat(car, exag):
    """Stovepipe hat sitting on the (caricatured) head; hides every line above the brim."""
    from matplotlib.path import Path as MPath
    sil = car["silhouette"][0]
    top_y, forehead_y, chin_y = sil[:, 1].min(), exag[10, 1], exag[152, 1]
    head_h = chin_y - top_y
    brim_y = top_y + 0.5 * (forehead_y - top_y)
    band = np.abs(sil[:, 1] - brim_y) < 0.02 * head_h
    x0, x1 = sil[band, 0].min(), sil[band, 0].max()
    cx, w = (x0 + x1) / 2, x1 - x0
    bw, t = 0.62 * w, 0.07 * w                 # brim half-width, brim thickness
    cw0, cw1, H = 0.40 * w, 0.43 * w, 0.65 * head_h   # crown half-width (base, top), height

    L, R = (cx - bw, brim_y - 1.5 * t), (cx + bw, brim_y - 1.5 * t)      # brim tips curl up
    brim = np.vstack([bezier(L, (cx, brim_y + 2.2 * t), R), bezier(R, (cx, brim_y - 0.6 * t), L)[1:]])
    base_y, top = brim_y - 0.1 * t, brim_y - H
    crown = np.vstack([line((cx - cw0, base_y), (cx - cw1, top)),
                       bezier((cx - cw1, top), (cx, top - 0.08 * w), (cx + cw1, top))[1:],
                       line((cx + cw1, top), (cx + cw0, base_y))[1:]])
    band_y = brim_y - 0.22 * H
    band_w = cw0 + (cw1 - cw0) * 0.22
    hat_band = bezier((cx - band_w, band_y), (cx, band_y + 0.1 * w), (cx + band_w, band_y))

    # hide: anything inside the brim, inside the crown, or above the brim's top edge
    brim_path, crown_path = MPath(brim), MPath(np.vstack([crown, crown[:1]]))
    brim_top = bezier(R, (cx, brim_y - 0.6 * t), L, 200)
    def hidden(p):
        above = p[:, 1] < np.interp(p[:, 0], brim_top[::-1, 0], brim_top[::-1, 1], left=np.inf, right=np.inf)
        return above | brim_path.contains_points(p) | crown_path.contains_points(p)
    out = {}
    for n, ps in car.items():
        kept = []
        for q in ps:
            keep = ~hidden(q)
            lab, k = label(keep)
            kept += [q[lab == i] for i in range(1, k + 1) if (lab == i).sum() >= 2]
        out[n] = kept
    out["hat"] = [crown, brim, hat_band]
    return out


def length(p):
    return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())


def order_strokes(strokes, start=np.zeros(2)):
    """Greedy nearest-neighbour ordering, reversing strokes where that shortens pen-up travel."""
    left, out, cur = list(strokes), [], start
    while left:
        best = min(range(len(left)), key=lambda i: min(np.linalg.norm(left[i][0] - cur),
                                                       np.linalg.norm(left[i][-1] - cur)))
        s = left.pop(best)
        if np.linalg.norm(s[-1] - cur) < np.linalg.norm(s[0] - cur):
            s = s[::-1]
        out.append(s); cur = s[-1]
    return out


# --------------------------------------------------------------------------- main
def build(image_path, k, hat=True):
    img = np.asarray(Image.open(image_path).convert("RGB"))
    gray = img.mean(2)
    lm, cat = detect(img)
    face468 = lm[:468]

    # 2. caricature landmarks
    mean = similarity_fit(canonical_face(), face468)(canonical_face())
    exag = mean + k * (face468 - mean)
    disp = exag - face468
    warp_fn = RBFInterpolator(face468[::3], disp[::3], kernel="thin_plate_spline", smoothing=50.0)
    warp = lambda p: p + warp_fn(p)

    # 4a. segmentation lines (in the original photo's coordinates; warped later)
    head = (cat == HAIR) | (cat == FACE)
    lab, n = label(head)
    head = lab == lab[int(lm[1, 1]), int(lm[1, 0])]           # the blob containing the nose
    head = binary_fill_holes(head)
    hair = head & (cat == HAIR)
    nose_y, chin_y = lm[1, 1], lm[152, 1]
    yy = np.arange(img.shape[0])[:, None]
    xx = np.arange(img.shape[1])[None, :]
    dark = gaussian_filter(gray, 6) < 85
    # Beard: dark face-skin pixels below the lower lip, or on the jaw sides beside the mouth
    # (keeps the mouth's own shadow out of the beard).
    mouth_l, mouth_r, lip_low = lm[61, 0], lm[291, 0], lm[17, 1]
    pad = 0.35 * (mouth_r - mouth_l)
    beside_mouth = ((xx < mouth_l - pad) | (xx > mouth_r + pad)) & (yy > nose_y + 0.3 * (chin_y - nose_y))
    beard = head & (cat == FACE) & dark & ((yy > lip_low + 0.1 * (chin_y - lip_low)) | beside_mouth)
    lb, nb = label(beard)
    if nb:
        sizes = np.bincount(lb.ravel()); sizes[0] = 0
        beard = binary_fill_holes(lb == sizes.argmax())

    named = {}   # name -> list of (N,2) polylines in photo pixels
    named["silhouette"] = [max(mask_contours(head, 5), key=len)]
    drawn = list(named["silhouette"])
    named["hairline"] = minus_near(mask_contours(hair, 5), drawn); drawn += named["hairline"]
    named["beard"] = minus_near(mask_contours(beard, 6), drawn) if nb else []
    drawn += named["beard"]

    # Texture: a few hair strands (iso-lines of the photo's brightness inside the hair) and short
    # beard hatches.  Kept sparse on purpose - each stroke costs a pen lift (~1.5 s).
    rng = np.random.default_rng(0)
    # Hair strands: curves running across the top of the hair, part-way between the top of the
    # head and the hairline (cleaner than tracing the photo's texture).
    cols = np.nonzero(hair.any(0))[0]
    top = np.full(img.shape[1], np.nan); hl = np.full(img.shape[1], np.nan)
    face_px = head & ~hair
    for x in cols:
        hy = np.nonzero(hair[:, x])[0]
        fy = np.nonzero(face_px[hy[0]:, x])[0]
        if len(fy):
            top[x], hl[x] = hy[0], hy[0] + fy[0]
    thick = hl - top
    ok = np.nonzero(thick > 0.25 * np.nanmax(thick))[0]
    strands = []
    if len(ok) > 10:
        x0, x1 = ok.min(), ok.max()
        for f, a0, a1 in [(0.35, 0.05, 0.55), (0.4, 0.45, 0.95), (0.65, 0.15, 0.7), (0.7, 0.6, 0.98)]:
            xs = np.arange(int(x0 + a0 * (x1 - x0)), int(x0 + a1 * (x1 - x0)))
            xs = xs[~np.isnan(thick[xs])]
            ys = gaussian_filter1d(top[xs] + f * thick[xs], 25)
            ys += 0.04 * np.nanmax(thick) * np.sin(np.linspace(0, 2.5 * np.pi, len(xs)) + 4 * f)
            strands.append(np.c_[xs, ys][::6])
    named["hair_strands"] = strands
    hatches = []
    by, bx = np.nonzero(gaussian_filter(beard.astype(float), 10) > 0.95)
    if len(bx):
        face_w = np.linalg.norm(lm[234] - lm[454])
        for i in rng.choice(len(bx), size=min(40, len(bx)), replace=False):
            p0 = np.array([bx[i], by[i]], float)
            if hatches and min(np.linalg.norm(h[0] - p0) for h in hatches) < 0.09 * face_w:
                continue
            # strokes splay outward from the chin centre, like beard growth
            ang = np.pi / 2 + 0.6 * np.clip((p0[0] - lm[152, 0]) / (face_w / 2), -1, 1) * -1
            d = np.array([np.cos(ang), np.sin(ang)]) * 0.1 * face_w
            hatches.append(arc(p0, p0 + d, 0.15 * rng.choice([-1, 1]), n=6))
    named["beard_hatch"] = hatches[:14]

    # 4b. landmark features
    for name, edges in FEATURES.items():
        named[name] = [lm[p] for p in chain(edges)]
    for name, idx in [("left_iris", range(474, 478)), ("right_iris", range(469, 473))]:
        c, r = lm[list(idx)].mean(0), np.linalg.norm(lm[list(idx)] - lm[list(idx)].mean(0), axis=1).mean()
        t = np.linspace(0, 2 * np.pi, 16)
        named[name] = [c + 0.75 * r * np.c_[np.cos(t), np.sin(t)]]

    # 4c. stock caricature lines: cheek folds (nose wing -> past mouth corner), forehead wrinkles
    named["folds"] = []
    for wing, corner in [(129, 61), (358, 291)]:
        out_dir = lm[wing] - lm[1]; out_dir /= np.linalg.norm(out_dir)
        a = lm[wing] + 0.25 * np.linalg.norm(lm[wing] - lm[1]) * out_dir
        b = lm[corner] + (lm[corner] - lm[13]) * 0.35 + np.array([0, 0.25]) * np.linalg.norm(lm[corner] - lm[13])
        named["folds"].append(arc(a, b, 0.12 if wing == 129 else -0.12))
    brow_y = min(lm[105, 1], lm[334, 1])
    top = lm[10, 1]
    for f, half in [(0.35, 0.55), (0.55, 0.5), (0.75, 0.42)]:
        y = brow_y - f * (brow_y - top)
        cx, w = lm[10, 0], half * np.linalg.norm(lm[234] - lm[454]) / 2
        named.setdefault("wrinkles", []).append(arc((cx - w, y), (cx + w, y), -0.06))

    # 3. warp everything into the caricature
    car = {n: [warp(p) for p in ps] for n, ps in named.items()}
    for n in FEATURES:     # features use the exact exaggerated landmarks rather than the smooth warp
        car[n] = [exag[p] for p in chain(FEATURES[n])]
    if hat:
        car = add_hat(car, exag)
    return img, named, car


def to_table(car, area_x=AREA_X, area_y=AREA_Y, smooth_px=2.5):
    """Fit the drawing into the area, centred. Image up -> robot +x (away from the base),
    image right -> robot -y, so it reads correctly standing behind the robot."""
    pts = np.vstack([p for ps in car.values() for p in ps])
    lo, hi = pts.min(0), pts.max(0)
    s = min((area_y[1] - area_y[0]) / (hi[0] - lo[0]), (area_x[1] - area_x[0]) / (hi[1] - lo[1]))
    cx, cy = (lo[0] + hi[0]) / 2, (area_y[0] + area_y[1]) / 2
    x0 = (area_x[0] + area_x[1]) / 2 - (hi[1] - lo[1]) * s / 2
    def tf(p):
        return np.c_[x0 + (hi[1] - p[:, 1]) * s, cy - (p[:, 0] - cx) * s]
    strokes, names = [], []
    for n, ps in car.items():
        for p in ps:
            q = tf(smooth(p, smooth_px) if len(p) > 8 else p)
            q = approximate_polygon(q, tolerance=0.0003)        # 0.3 mm
            if len(q) >= 2 and length(q) > 0.003:               # drop strokes under 3 mm
                strokes.append(q); names.append(n)
    return strokes, s


def main():
    ap = argparse.ArgumentParser(description="Face photo -> caricature -> pencil moves")
    ap.add_argument("image", nargs="?", help="face photo (default: Lincoln example)")
    ap.add_argument("--exaggerate", type=float, default=1.8, help="1 = no caricature")
    ap.add_argument("--no-hat", action="store_true", help="leave off the stovepipe hat")
    ap.add_argument("--area", type=float, nargs=4, metavar=("X0", "X1", "Y0", "Y1"),
                    default=[*AREA_X, *AREA_Y], help="drawing area on the paper, metres, RUA world frame")
    ap.add_argument("--lift", type=float, default=moves.DEFAULTS["lift_m"], help="pencil-up hover height, m")
    ap.add_argument("--draw-speed", type=float, default=moves.DEFAULTS["draw_speed"], help="m/s on paper")
    ap.add_argument("--out", default=str(ROOT / "out"), help="output folder")
    args = ap.parse_args()
    ensure_models()
    image = args.image or str(DL / "lincoln.jpg")
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    area_x, area_y = tuple(args.area[:2]), tuple(args.area[2:])

    img, named, car = build(image, args.exaggerate, hat=not args.no_hat)
    strokes, _ = to_table(car, area_x, area_y)
    strokes = order_strokes(strokes, start=np.array([area_x[0], (area_y[0] + area_y[1]) / 2]))
    (out / "strokes.json").write_text(json.dumps([s.round(5).tolist() for s in strokes]))
    doc = moves.export([s.tolist() for s in strokes], out / "moves.json", source=Path(image).name,
                       lift_m=args.lift, draw_speed=args.draw_speed)
    sm = doc["summary"]
    print(f"{sm['strokes']} strokes, {sm['pen_down_m']*100:.0f} cm of line, {sm['moves']} moves, "
          f"~{sm['nominal_seconds']:.0f} s nominal; area x {area_x} y {area_y} m")

    fig, axs = plt.subplots(1, 3, figsize=(15, 6.5))
    axs[0].imshow(img); axs[0].set_title("photo + extracted lines")
    for ps in named.values():
        for p in ps:
            axs[0].plot(p[:, 0], p[:, 1], "r", lw=1)
    axs[1].set_title(f"caricature (exaggeration {args.exaggerate})")
    for ps in car.values():
        for p in ps:
            axs[1].plot(p[:, 0], p[:, 1], "k", lw=1.5)
    axs[1].invert_yaxis(); axs[1].set_aspect("equal")
    ax = axs[2]
    ax.set_title(f"moves.json: {sm['strokes']} strokes; grey = pencil-up travel")
    prev = None
    for m in doc["moves"]:
        if prev is not None:
            a, b = prev["to"], m["to"]
            if m["kind"] == "draw":
                ax.plot([-a[1] * 100, -b[1] * 100], [a[0] * 100, b[0] * 100], "k", lw=1.3)
            elif m["kind"] == "travel":
                ax.plot([-a[1] * 100, -b[1] * 100], [a[0] * 100, b[0] * 100], color="#bbbbbb", lw=0.6, ls="--")
        prev = m
    ax.add_patch(plt.Rectangle((-area_y[1] * 100, area_x[0] * 100), (area_y[1] - area_y[0]) * 100,
                               (area_x[1] - area_x[0]) * 100, fill=False, color="tab:blue", lw=0.8))
    ax.set_aspect("equal"); ax.set_xlabel("-y (cm, robot's right →)"); ax.set_ylabel("x (cm, forward from base)")
    for a in axs[:2]:
        a.set_xticks([]); a.set_yticks([])
    fig.tight_layout(); fig.savefig(out / "preview.png", dpi=110); plt.close(fig)
    print("wrote", out / "strokes.json", out / "moves.json", out / "preview.png")


if __name__ == "__main__":
    main()
