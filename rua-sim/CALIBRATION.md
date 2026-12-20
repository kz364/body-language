# SO-101 marker calibration · 20 December 2026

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

## Portrait demo · 20° outward lean

[33 fresh-sheet marks and wrist observations](portrait-20deg.csv).
This setup reproduces the Lincoln RUA trace. The upright notes below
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
