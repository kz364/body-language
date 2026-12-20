"""Offline, read-only pick localization and placement checks from one fixed oblique camera.

Use one separated block of each color. Calibrate with the same object on the
same table, recording image centroids and measured robot-frame XY in mm.
This module never imports a robot controller.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

COLORS = ("red", "green")


class Uncertain(ValueError):
    """No reliable measurement. Do not use stale detections."""


def blobs(image, color, min_pixels=35):
    rgb = np.asarray(image.convert("RGB"), dtype=np.int16)
    c = COLORS.index(color)
    primary = rgb[:, :, c]
    other = np.maximum(rgb[:, :, 1 - c], rgb[:, :, 2])
    mask = (primary > 32) & (primary - other > 20) & (primary > 1.4 * other)
    # Work with connected components rather than averaging unrelated patches.
    out = []
    for y, x in zip(*np.nonzero(mask)):
        if not mask[y, x]:
            continue
        stack = [(int(x), int(y))]
        mask[y, x] = False
        pts = []
        while stack:
            u, v = stack.pop()
            pts.append((u, v))
            for i, j in ((u - 1, v), (u + 1, v), (u, v - 1), (u, v + 1)):
                if 0 <= i < mask.shape[1] and 0 <= j < mask.shape[0] and mask[j, i]:
                    mask[j, i] = False
                    stack.append((i, j))
        if len(pts) >= min_pixels:
            a = np.asarray(pts)
            lo = a.min(axis=0)
            hi = a.max(axis=0)
            out.append(
                dict(
                    center=a.mean(axis=0).tolist(),
                    pixels=len(a),
                    box=[*lo.tolist(), *hi.tolist()],
                )
            )
    return out


def detect(image, color):
    items = blobs(image, color)
    if len(items) != 1:
        raise Uncertain(f"{color}: expected one visible block, found {len(items)}")
    b = items[0]
    x, y, u, v = b["box"]
    if x == 0 or y == 0 or u >= image.width - 1 or v >= image.height - 1:
        raise Uncertain(f"{color}: cropped")
    return b


def project(h, xy):
    p = h @ np.array([*xy, 1.0])
    if abs(p[2]) < 1e-8:
        raise Uncertain("Singular camera projection")
    return p[:2] / p[2]


def fit(rows):
    a = []
    for u, v, x, y in rows:
        a.extend(
            [
                [u, v, 1, 0, 0, 0, -x * u, -x * v, -x],
                [0, 0, 0, u, v, 1, -y * u, -y * v, -y],
            ]
        )
    if len(rows) < 4 or np.linalg.matrix_rank(a) < 8:
        raise Uncertain("Need four non-collinear reference pairs")
    h = np.linalg.svd(a, full_matrices=True)[2][-1].reshape(3, 3)
    if np.linalg.matrix_rank(h) < 3:
        raise Uncertain("Degenerate camera geometry")
    return h


def inside(point, polygon):
    p = np.asarray(polygon, float)
    if p.ndim != 2 or p.shape[1] != 2 or len(p) < 3:
        raise Uncertain("Expected convex work polygon")
    edge = np.roll(p, -1, axis=0) - p
    d = point - p
    cross = edge[:, 0] * d[:, 1] - edge[:, 1] * d[:, 0]
    return bool(np.all(cross > 0) or np.all(cross < 0))


def calibrate(cfg):
    h = fit(cfg["fit"])
    if len(cfg["check"]) < 2:
        raise Uncertain("Need two held-out checks")
    err = max(
        float(np.linalg.norm(project(h, [u, v]) - [x, y]))
        for u, v, x, y in cfg["check"] + cfg["fit"]
    )
    if not np.isfinite(err) or err > cfg["max_error_mm"]:
        raise Uncertain(f"Calibration residual {err:.2f} mm")
    return h, err


def locate(image, cfg):
    if list(image.size) != cfg["size"]:
        raise Uncertain("Camera resolution changed")
    h, err = calibrate(cfg)
    report = {}
    for color in COLORS:
        b = detect(image, color)
        xy = project(h, b["center"])
        if not inside(xy, cfg["workspace_mm"]):
            raise Uncertain(f"{color} outside calibrated area")
        report[color] = dict(**b, xy_mm=xy.tolist())
    separation = np.linalg.norm(
        np.subtract(report["red"]["xy_mm"], report["green"]["xy_mm"])
    )
    if separation < cfg["min_separation_mm"] + 2 * err:
        raise Uncertain("Objects too close")
    return report


def verify(cfg, color, before, lift, carry, after, settled):
    """Check evidence at prescribed phases. A single camera cannot prove depth."""
    h, err = calibrate(cfg)
    if any(
        list(im.size) != cfg["size"] for im in (before, lift, carry, after, settled)
    ):
        raise Uncertain("Frame size mismatch")
    initial = locate(before, cfg)[color]
    target = np.array(cfg["goals_mm"][color])
    start = np.array(initial["xy_mm"])
    tol = cfg["goal_radius_mm"]
    if np.linalg.norm(start - target) <= tol + err:
        raise Uncertain("Already at destination")
    src = np.array(initial["center"])
    dest = project(np.linalg.inv(h), target)
    rise = cfg["min_rise_px"]
    for im, anchor in ((lift, src), (carry, dest)):
        observed = detect(im, color)
        if observed["pixels"] < 0.45 * initial["pixels"]:
            raise Uncertain("Occluded block")
        u, v = observed["center"]
        if abs(anchor[0] - u) > cfg["lateral_px"] or anchor[1] - v < rise:
            raise Uncertain("Missing raised block at pickup or delivery")
    end = [np.array(locate(im, cfg)[color]["xy_mm"]) for im in (after, settled)]
    if (
        max(np.linalg.norm(p - target) for p in end) + err > tol
        or np.linalg.norm(end[0] - end[1]) > cfg["max_error_mm"]
    ):
        raise Uncertain("Unstable or misplaced block")
    return dict(color=color, visual_checks_passed=True, final_xy_mm=end[-1].tolist())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("image", type=Path)
    p.add_argument("--calibration", type=Path)
    p.add_argument("--overlay", type=Path)
    p.add_argument("--verify", choices=COLORS)
    p.add_argument(
        "--phases", type=Path, nargs=4, metavar=("LIFT", "CARRY", "AFTER", "SETTLED")
    )
    a = p.parse_args()
    image = Image.open(a.image).convert("RGB")
    cfg = json.loads(a.calibration.read_text()) if a.calibration else None
    if a.verify:
        if not (cfg and a.phases):
            p.error("--verify needs --calibration and --phases")
        result = verify(
            cfg, a.verify, image, *[Image.open(f).convert("RGB") for f in a.phases]
        )
    else:
        result = locate(image, cfg) if cfg else {c: blobs(image, c) for c in COLORS}
    if a.overlay:
        draw = ImageDraw.Draw(image)
        for c in COLORS:
            for b in blobs(image, c):
                draw.rectangle(b["box"], outline="white", width=2)
                draw.text(
                    b["box"][:2], c, fill="white", stroke_width=1, stroke_fill="black"
                )
        image.save(a.overlay)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
