# SO-101 marker calibration · 20 December 2026

## Execution checks after the logo run

See the [measured errors](../run/logo/README.md). The nominal XY region
bounds interpolation. It does not certify reliable travel at every point.
Preserve the near edge for future enlargement and check increasing X
before drawing. Do not press harder to compensate for an endpoint error.

The portrait CLI uses untimed short ink moves capped at 5°/s. It checks
the selected arm, holding state, interlocks, grip and measured tool XYZ
at job boundaries. Start with the pen already raised. A lift below 85 mm
or a tool error of 9 mm or more stops dispatch. These are operational
checks from this setup, not force measurements. Never auto-resume after
a stop. Verify position, pen clearance and control before recovery.
The separate upright calibration workflow is unchanged.

## Drawing defaults

The CLI, caricature workflow and web page use `portrait20` on
`host3-robot2-arm1`. Use `--paper 150` for a sheet starting at X 150 mm.
The frame and ink must fit inside nominal tip X 225–320 and Y ±32 mm.
The planner interpolates between constant-height lines in the CSV, uses
the measured lift and quaternion, and adds zero pressure. It splits
strokes at X reversals before encoding. Range numbers refer to those
split strokes. No automatic retries follow failed portrait jobs.

Missing or modified data, a different arm, incompatible pressure or lift,
and out-of-bounds paths block the portrait job. Review the mesh and CSV
digest together when recalibrating. The software cannot verify the grip,
sheet height or actual ink. Check short horizontal and inward marks
under supervision after a sheet or grip change. The center can skip.
For the separate upright setup, explicitly select `--profile upright`
and measure fresh first-touch points. Upright ticks and drawing require
at least three non-collinear measurements.

## Large Lincoln layout

The large Lincoln run used **one stationary A4 sheet, long edge across the
arm**, with the top of the hat toward robot +Y. Its 43 source strokes
occupied a nominal **240 × 112.8 mm** rectangle (43.4% of A4 including
white space). This was a separate, supervised 20° experiment. The outline
had gaps, some stroke ends hooked and fine eye details merged. The last
pen lift completed before the operator stopped the inspection move.

### Why the web drawing is small

The current [profile](portrait_calibration.py) already tilts the marker 20°.
It limits tip X to 225–320 mm and Y to ±32 mm. The 95 × 64 mm region
includes a 4 mm frame allowance on each side, leaving 87 × 56 mm for ink.
At `--paper 150`, [the workflow](caricature_flow.py) reserves a fixed
2:3 box before the image exists. Blank space inside the box also scales.

| Layout | Height × width, viewed upright |
| --- | ---: |
| Default 2:3 box, automatic orientation | 84 × 56 mm |
| Same box, forced 90° in the current profile | 56 × 37 mm |
| Tight Lincoln stroke bounds in the current profile | 87 × 41 mm |
| Historical Lincoln run with extended coverage | 240 × 112.8 mm |

For an existing generated portrait, compare these **offline previews** from
`rua-sim/`. Substitute the completed run's timestamp and measured near edge.
Use a distinct filename so the previews have their own output folder.
The second pass fits the visible strokes. Inspect each preview before
the next command overwrites it. Both commands omit timing for comparison.

```sh
cp cloud-obs/flow_YYYYMMDD_HHMMSS/caricature.json cloud-obs/size_check.json
python draw_strokes.py cloud-obs/size_check.json --paper 150 --box 0.15 0.10 preview --no-message
python draw_strokes.py cloud-obs/size_check.json --paper 150 preview --no-message
```

The boxed command expects workflow coordinates in metres (X 0…0.15,
Y ±0.05). For the original Lincoln JSON with X starting at 0.12 m, use
the second command directly. It recentres the artwork from its bounds.

Keep the physical paper offset accurate. Changing `--paper`, `--reach` or
`--area` cannot extend the measured height map. A tight fit changes frame
placement, so generate the picture first and use one layout for ticks and ink.

### Reconstruct the large layout offline

1. Measure the sheet edges in robot coordinates. X points forward, Y left.
   For the trial the nominal paper was X ≈ 150–360 and Y ≈ ±148.5 mm.
   Reserve at least 10 mm around the sheet and check tape and nearby objects.
2. Compute one bounding box across **all** source strokes. Convert metres to
   millimetres. Let `u` be source X (portrait up), `v` source Y (portrait
   left), and `uc, vc` their bounding-box midpoints. Fit uniformly, then
   rotate 90° and translate. The trial used these nominal tip coordinates.

   ```python
   scale = min(240 / (u_max - u_min), 112.8 / (v_max - v_min))
   x_tip = 282 - (v - vc) * scale
   y_tip =       (u - uc) * scale
   ```

   Lincoln's source measured 149.96 × 70.48 mm. The result spans X
   225.6–338.4 and Y −120…+120 mm. A full 2:3 image fits at **169.2 ×
   112.8 mm** in this same envelope. A 240 mm tall 2:3 image needs 160 mm
   of X travel. Preserve aspect ratio and crop unused whitespace first.
3. Use [`pose(x_tip, y_tip, z)`](portrait_calibration.py) for the tool
   transform. It already accounts for the 38.8 mm pan origin and 71 mm
   marker offset. The trial commanded a 90.72 mm lift and used short
   direct moves at 6°/s. Keep the current profile's 5°/s limit.

### Extend calibration before drawing at this size

The trial's size came from its larger XY envelope. Its estimated radial
height model produced uneven ink. The current CSV covers only part of that
envelope. **No current CLI flag enables a calibrated 240 mm portrait.**

- Measure fresh horizontal and inward strokes across the expanded footprint,
  especially both Y extremes, X beyond 320 and the corners. Include any
  registration ticks and timing frame sides. With 4 mm of frame allowance
  the Lincoln layout needs X 221.6–342.4 and Y ±124 mm.
- Inspect ink and lifts. Use clean constant-height lines to extend the
  measured triangles in a separate profile. Review its data digest, bounds
  and lift together. Raising `YMAX` alone leaves holes in the mesh.
- Update [`fit_paper`](draw_strokes.py) to place the centre explicitly and
  check actual stroke points. The present 325 mm radial cap also excludes
  part of the trial. Check every ink, travel, lift, tick and camera pose
  with RUA preview before motion. A reachable pose still needs an ink test.
- Retain inward splitting before pause placement. Recheck both cameras,
  grip, local contact and a clean lift on the current sheet before drawing.
  Stop on skipping, hooking, paper lift or a shifted marker.

## Portrait demo · 20° outward lean

[33 fresh-sheet marks and wrist observations](portrait-20deg.csv).
This setup follows the Lincoln marker orientation and lift. The upright notes below
belong to a different pose. Use these **commanded writing Z** values
directly for local checks. Do not subtract a second press allowance or
feed them to a first-touch plane fitter.

| Nominal pen tip X, Y (mm) | Commanded tool Z (mm) | Result |
| --- | ---: | --- |
| 224, −32 and 225, +81 | 73.3 | Horizontal lines |
| 221, −51 and 235, +98 | 73.3 | Inward lines with some bend |
| 247, −7 | 73.4 | Horizontal line |
| 249, +15 | 73.6 | Inward line |
| 275, −80 and −61 | 76.0 | Horizontal and inward lines respectively |
| 275, +65 | 76.3 | Inward line |
| 325, −49 | 77.8 | Horizontal line |
| 320, +66 | 78.8 | Horizontal line |

**For the demo** favor isolated strokes drawn toward the arm (decreasing
X). Reverse a simple outward path before assigning pauses if stroke order
allows it. Lift between strokes. Four 4 mm outward probes gave dots, so
there is no verified continuous outward setting. Avoid pressing harder to
force a forward stroke. Stop on paper lift, skipping, a hooked line or
marker movement. Recheck horizontal and inward lines on each new sheet.

The earlier portrait requested about 69–70 mm near the base. The higher
near values above left ink with less commanded penetration. At X 275 near
Y 0 some horizontal marks were blank or faint even at Z 75–75.5. A single
height or smooth plane is unreliable here. The samples cover the portrait
region only. They do not establish a full-page force map. Ink was judged
visually after lifting. A line indicates visible ink, not measured force
or a guarantee against snagging.

**Frame convention.** The CSV gives nominal tip centers, not tool XY.
For a tip (x,y) use radial direction t = atan2(y, x − 38.8) and subtract
71 sin(20°) × (cos t, sin t) from XY to obtain tool XY in mm. The
orientation is Rz(t) Ry(−20°) applied to the down pose with 90° jaw yaw.
The RUA history and these probes used commanded lift Z 90.72 mm.
Recheck reach including lifts before execution. Camera inspection was
unreachable at one close pose. The held gripper reading was about 0.0466.

## Earlier upright setup

**Upright ink confirmed locally. The full page is uncalibrated.** Do not use
the following tool positions as `--cal` inputs. RUA reports the tool frame
between the fingers. The marker tip extends beyond it.

## Measurements on host3-robot18

RUA arm `host3-robot2-arm1`, blue marker secured with green bands, gripper
opening reported as 0.0474. Positions are XYZ in mm in the robot frame.
Tilt is measured from straight down. The two upright targets used
`approach=down`, jaw yaw 90°, and a joint speed limit of 6°/s.

| Event | Commanded XYZ | Measured XYZ | Tilt |
| --- | --- | --- | --- |
| Before restart, operator reported contact | Unknown | 298.5, −0.8, 67.5 | 27.5° |
| Disabled after restart, tip against sheet | None | 292.49, −0.01, 55.23 | 24.5° |
| Lift at retained orientation | 292.49, −0.01, 88 | 288.10, −0.38, 77.81 | 21.8° |
| Upright hover | 210, 0, 85 | 210.31, −0.07, 81.02 | 1.0° |
| First upright probe beside artwork | 210, 32, 75 | 208.07, 30.46, 72.75 | 1.3° |

The two upright Z errors were −3.98 and −2.25 mm. A single offset would
miss that variation. The angled contact poses cannot establish upright touch.

## Post-restart ink tests

All targets below are commanded mm. Each stroke ran 12 mm along +X.
The wrist camera showed the marks after the tip lifted.

| Start XYZ | End XYZ | Observation |
| --- | --- | --- |
| 210, 32, 75 | 222, 32, 72.6 | No clear new ink |
| 210, 38, 72 | 222, 38, 69.6 | Short ink mark near the low end |
| 190, −32, 72 | 202, −32, 69.6 | Short ink mark near the low end |

We tested writing at commanded Z **69.6** and lifting to **82**.
The first arc left ink. At target (222.89, 16, 69.6) the arm reported
(218.71, 17.24, 66.30). These results do not establish the exact onset
of contact or a six-point plane.

RUA exposes `ArmState.measured_joint_efforts`. Five stationary hover
samples were identical, but the arm pose differed during writing. We have
no calibrated pen force threshold. Finger flex and marker slip can hide
contact. Confirm ink visually and avoid driving to a stall.

## Calibrating a drawing

1. Confirm control, clearance and supervision at the cutoff. Inspect both
   fresh views and measured state after a restart, grip change or paper shift.
   The side phone was registered as `front` this session. Verify its identity
   before using it for decoding. Keep the wrist view (`host3_arm18_wrist`)
   and telemetry on the drawing side only.
2. Use [draw_strokes.py](draw_strokes.py) to preview the frame. Recheck
   clearance and initial touch locally before running marks. Its default
   guesses come from a previous setup.
3. On each 12 mm fading mark, the target drops 0.2 mm per mm of travel.
   For ink starting d mm from the high end, estimate commanded touch Z as
   starting Z − 0.2 × d. A blank or fully inked mark does not bracket onset.
4. Supply the six local X,Y,commanded-touch-Z triples to `ticks --cal`.
   Inspect all six for continuous ink and clean lifts before using the same
   calibration for `draw`. Repeat if the marker slips or the paper moves.

[Earlier grip measurements](https://github.com/kz364/body-language/blob/9995bba/rua-sim/ROBOT.md)
recorded touch at commanded Z 74.3 near X 222, measured Z about 71–71.5.
Keep those results separate from this session.

## Smiley trial

[Download the measured tool poses](marker-2026-12-20.csv). The CSV contains
selected settled samples. Empty command cells mean no known target.
The 48 mm smiley centered at (205, 0) showed both eyes, a curved mouth and
a gap on the left outline. At commanded Z 69.6, sampled tool Z ranged from
66.30 to 67.67. Treat these as tracking measurements, never as contact
heights to feed back into the planner.

RUA rejected a timed move with no travel, then rejected a timed curved
segment in a separate run. Short straight segments and pauses between
jobs completed the remaining drawing. The interrupted timing cannot
validate communication.

### Unframed logo exception after the ten-stroke trial

The initial clearance check stays at 85 mm. For openai-logo only, when
checking a known 90.72 mm raised target, the separate height floor is
75 mm. The unchanged XYZ error limit requires measured Z strictly above
81.72 mm even with perfect XY tracking. Sideways shift during lift must
still be under 4 mm. Commanded travel height, ink heights and other
drawings are unchanged. The final logo lift passed at 84.94 mm. See FINDINGS.md.
