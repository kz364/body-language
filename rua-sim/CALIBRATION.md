# SO-101 marker calibration · 20 December 2026

**Upright contact remains unverified after the controller restart.** Do not use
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
