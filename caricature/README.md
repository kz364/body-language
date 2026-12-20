# Caricature → pencil moves

Takes a face photo, draws a line caricature and exports the pencil moves as
`moves.json` for the execution side. This folder plans artwork, stroke order
and nominal timing. It sends no robot commands. Execution owns the tool offset,
orientation, IK, contact depth, motion checks and every RUA call.

![Photo, caricature and the exported moves](docs/preview.png)

## Run

It uses its own uv project because MediaPipe needs Python 3.12. The repo root
uses 3.14. Run it from this folder:

```sh
cd caricature
uv run python caricature.py                  # Lincoln example (public-domain 1863 portrait)
uv run python caricature.py face.jpg         # any front-facing photo
uv run python caricature.py --no-hat --exaggerate 2.2
uv run python caricature.py --area 0.12 0.27 -0.055 0.055   # x0 x1 y0 y1, metres
uv run python -m unittest test_moves         # offline contract tests
```

The first run downloads three MediaPipe model files and the example photo
into `models/`. That folder is not committed. Results go to `out/`:

| File | Contents |
| --- | --- |
| `moves.json` | Ordered, timed pencil moves. This is the handoff to execution. |
| `strokes.json` | The pencil-down polylines alone, `[[[x, y], ...], ...]` in metres |
| `preview.png` | Photo with extracted lines, the caricature, and the exported moves |

With the defaults, Lincoln is 43 strokes, 1.2 m of line and 365 moves, about
61 s at nominal speed. The drawing is 15 × 7 cm, from 12 to 27 cm in front of
the base.

## `moves.json` (schema `body-language/drawing-moves`, version 1)

All positions are in the RUA world frame of the drawing arm, in metres. +x is
forward from the base, +y the robot's left and +z up. z = 0 is the paper.
Positions are the **pencil tip**, not the RUA tool point.

```json
{"kind": "lower", "stroke": 0, "to": [0.12, 0.00304, 0.0],
 "starts_on_paper": false, "ends_on_paper": true,
 "nominal": 0.2667, "minimum": 0.1733, "maximum": 0.4, "pause_allowed": true}
```

Each move goes from the previous move's `to` to its own `to`. Every stroke is
`travel` (pencil up, 8 mm above the paper), `lower`, one or more `draw`
segments, then `lift`. The first `travel` is the approach from wherever the arm
is and has a fixed 2 s nominal.

Timing uses the fields of `communication.Stroke`. Draw moves allow 0.8–1.5×
nominal at 4 cm/s. Air moves allow 0.65–1.5×. `pause_allowed` is true only
when the **previous** pose has the pencil in the air, before `travel` and
`lower`. A pause on the paper can leave a dot, so draw and lift moves never
allow one. `moves.load()` rejects files that break these rules.

To feed the communication handoff, map each move to your RUA target. Run this
from the repo root so `communication` imports:

```python
import sys; sys.path.insert(0, "caricature")
import moves
from communication import communicate

doc = moves.load("caricature/out/moves.json")
segments = moves.to_segments(doc, target=lambda m: my_rua_pose(m["to"]))
timed = communicate(segments, message, policy=alice)
```

`test_moves.py` checks this conversion against `communication.schedule`.

## Notes for execution

- **Tool offset.** RUA's tool point is the midpoint between the finger pads.
  Add the measured pencil stick-out along the gripper approach to every `to`.
- **Reach on host3-robot18.** Read-only `rua preview-pose` checks with the
  gripper pointing straight down found exact solutions over x = 12–30 cm with
  the tool 40 mm above the paper. At 80 mm the range was 16–26 cm and at 120 mm
  there were none. A pencil held along the approach axis therefore needs a
  short stick-out. Holding it horizontally across the jaws, pointing down,
  reached almost none of the area. Pick a jaw yaw inside the reported
  `jaw_yaw_ranges`. Yaw 90° worked across the area. Yaw 0° needs more wrist
  roll than the arm has.
- **Contact.** z = 0 is the nominal paper surface. Press depth, touch-off and
  compliance are execution's call. A MuJoCo study found that a rigidly held pen
  pressed 0.5 mm reaches about 20 N and saturates the servos. A grip that lets
  the pencil slide back about 2 N, or a spring holder, kept the force at 0.5–1.6 N
  with 0.2 mm line error at 4 cm/s.
- **Area.** If the chin (x = 12 cm) or the hat top (x = 27 cm) is out of reach
  on the real arm, regenerate with a smaller `--area`. The whole drawing
  scales to fit.

## How the caricature is made

1. MediaPipe FaceLandmarker finds 478 landmarks.
2. Exaggeration: MediaPipe's canonical face is aligned to the landmarks, then
   every landmark is pushed away from the mean, `mean + k (face − mean)`, with k = 1.8 by default.
   A thin-plate-spline warp carries hair, beard and ears along.
3. Lines: head silhouette, hairline and beard edge from the multiclass hair and
   face segmenter. Eyes, brows, nose, lips and irises come from the landmarks.
   Cheek folds, forehead wrinkles, hair strands, beard hatching and the
   optional stovepipe hat are added as stock caricature lines.
4. Clean-up: smoothing and 0.3 mm simplification. Strokes under 3 mm are
   dropped. A greedy nearest-neighbour order with reversal reduces pencil-up
   travel.

Hair and beard texture are synthetic, not traced from the photo. Expect a
front-facing, well-lit face. Glasses and strong side angles are untested.
