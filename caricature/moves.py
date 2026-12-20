"""Pen strokes -> ordered, timed pencil moves for the execution side (moves.json).

This is the hand-off between the caricature generator and execution. It contains
geometry and nominal timing only. Execution owns the tool offset (pencil tip ->
RUA tool frame), orientation, IK, contact depth and every RUA call.

Frame: RUA world frame of the drawing arm, metres. +x forward from the base,
+y to the robot's left, +z up. z = 0 is the paper surface. Each position is
where the **pencil tip** should be.

Each move goes from the previous move's `to` to its own `to`:

    travel  pencil up, hover from the end of one stroke to above the next start
    lower   straight down onto the paper at the stroke start
    draw    pencil on paper, one straight segment of the stroke
    lift    straight up off the paper at the stroke end

`starts_on_paper` / `ends_on_paper` say whether the pencil touches the paper at
the previous pose and at `to`. Execution decides how far to press.

Timing follows communication.Stroke: `nominal`, `minimum` and `maximum` seconds,
plus `pause_allowed`, which means waiting at the **previous** pose before this
move is harmless. Pauses are allowed only while the pencil is in the air.
A pause with the pencil on the paper can leave a dot.

    uv run python moves.py out/strokes.json -o out/moves.json
"""
import argparse
import json
import math
from pathlib import Path

SCHEMA = "body-language/drawing-moves"
VERSION = 1

DEFAULTS = dict(
    lift_m=0.008,           # hover height while the pencil is up
    draw_speed=0.04,        # m/s on paper (verified in MuJoCo at 2-20 cm/s)
    travel_speed=0.08,      # m/s in the air
    vertical_speed=0.03,    # m/s lowering and lifting
    min_seconds=0.05,       # shortest move we ask for
    approach_seconds=2.0,   # first move: from wherever the arm is to above the first stroke
    draw_range=(0.8, 1.5),  # allowed fraction of nominal while drawing
    air_range=(0.65, 1.5),  # allowed fraction of nominal in the air
)


def _dist(a, b):
    return math.dist(a, b)


def _move(kind, to, length, speed, rng, pause_allowed, cfg, stroke, nominal=None):
    nominal = max(length / speed, cfg["min_seconds"]) if nominal is None else nominal
    return dict(kind=kind, stroke=stroke, to=[round(v, 5) for v in to],
                starts_on_paper=kind in ("draw", "lift"), ends_on_paper=kind in ("draw", "lower"),
                nominal=round(nominal, 4), minimum=round(nominal * rng[0], 4),
                maximum=round(nominal * rng[1], 4), pause_allowed=pause_allowed)


def clean(strokes, min_step=0.0005):
    """Drop repeated points and strokes that collapse to a single point."""
    out = []
    for s in strokes:
        pts = [tuple(map(float, s[0]))]
        for p in s[1:]:
            p = tuple(map(float, p))
            if _dist(p, pts[-1]) >= min_step:
                pts.append(p)
        if len(pts) >= 2:
            out.append(pts)
    return out


def plan(strokes, start=None, **overrides):
    """strokes: ordered list of polylines [[x, y], ...] in metres (pencil tip on paper).
    start: optional [x, y, z] where the pencil tip is before the first move."""
    cfg = {**DEFAULTS, **overrides}
    lift = cfg["lift_m"]
    moves = []
    cur = None if start is None else tuple(start)
    for i, s in enumerate(clean(strokes)):
        hover = (*s[0], lift)
        if cur is not None and _dist(cur, hover) > 1e-6:
            moves.append(_move("travel", hover, _dist(cur, hover), cfg["travel_speed"],
                               cfg["air_range"], True, cfg, i))
        elif cur is None:
            # First target: execution gets there however it likes (approach move).
            moves.append(_move("travel", hover, 0.0, cfg["travel_speed"], cfg["air_range"], True, cfg, i,
                               nominal=cfg["approach_seconds"]))
        moves.append(_move("lower", (*s[0], 0.0), lift, cfg["vertical_speed"], cfg["air_range"], True, cfg, i))
        for a, b in zip(s, s[1:]):
            moves.append(_move("draw", (*b, 0.0), _dist(a, b), cfg["draw_speed"], cfg["draw_range"], False, cfg, i))
        moves.append(_move("lift", (*s[-1], lift), lift, cfg["vertical_speed"], cfg["air_range"], False, cfg, i))
        cur = (*s[-1], lift)
    return moves, cfg


def summarize(moves):
    pen_down = sum(_dist(a["to"], b["to"]) for a, b in zip(moves, moves[1:]) if b["kind"] == "draw")
    return dict(moves=len(moves), strokes=len({m["stroke"] for m in moves}),
                pen_down_m=round(pen_down, 4), nominal_seconds=round(sum(m["nominal"] for m in moves), 2),
                by_kind={k: sum(m["kind"] == k for m in moves) for k in ("travel", "lower", "draw", "lift")})


def export(strokes, path, source=None, start=None, **overrides):
    strokes = clean(strokes)
    moves, cfg = plan(strokes, start=start, **overrides)
    xy = [p for s in strokes for p in s]
    doc = dict(
        schema=SCHEMA, version=VERSION, source=source,
        frame="RUA world frame, metres: +x forward, +y robot's left, +z up; z=0 is the paper; "
              "positions are the pencil tip",
        bounds=dict(x=[min(p[0] for p in xy), max(p[0] for p in xy)],
                    y=[min(p[1] for p in xy), max(p[1] for p in xy)]),
        settings={k: list(v) if isinstance(v, tuple) else v for k, v in cfg.items()},
        summary=summarize(moves),
        strokes=[[[round(x, 5), round(y, 5)] for x, y in s] for s in strokes],
        moves=moves,
    )
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(doc, indent=1))
    return doc


def load(path):
    doc = json.loads(Path(path).read_text())
    if doc.get("schema") != SCHEMA or doc.get("version") != VERSION:
        raise ValueError(f"not a {SCHEMA} v{VERSION} file")
    for m in doc["moves"]:
        if not (0 < m["minimum"] <= m["nominal"] <= m["maximum"]):
            raise ValueError(f"bad timing in {m}")
        if not all(math.isfinite(v) for v in m["to"]):
            raise ValueError(f"non-finite target in {m}")
        if m["starts_on_paper"] and m["pause_allowed"]:
            raise ValueError(f"pause allowed with the pencil on paper in {m}")
    return doc


def to_segments(doc, target=lambda move: move["to"]):
    """Convert to communication.Segment values (run from the repo root).
    `target` maps a move to whatever execution uses as a target (e.g. a RUA pose)."""
    from communication import Segment, Stroke
    return [Segment(target(m), Stroke(m["nominal"], m["minimum"], m["maximum"], m["pause_allowed"]))
            for m in doc["moves"]]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("strokes", help="JSON list of polylines [[x, y], ...] in metres")
    ap.add_argument("-o", "--out", default="out/moves.json")
    ap.add_argument("--lift", type=float, default=DEFAULTS["lift_m"], help="hover height, m")
    ap.add_argument("--draw-speed", type=float, default=DEFAULTS["draw_speed"], help="m/s")
    args = ap.parse_args()
    strokes = json.loads(Path(args.strokes).read_text())
    doc = export(strokes, args.out, source=args.strokes, lift_m=args.lift, draw_speed=args.draw_speed)
    print(json.dumps(doc["summary"]), "->", args.out)


if __name__ == "__main__":
    main()
