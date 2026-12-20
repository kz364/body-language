# BODY LANGUAGE • Shared timing demo

Communication is one-way. Alice and Bob share a language before drawing begins. The receiver gets **only
the phone_side video** and its cadence. The message is in how the pencil moves.
Zero-shot communication is future work.

Use the [communication branch](https://github.com/kz364/body-language/tree/codex/level4-timing)
for [shared_demo.py](https://github.com/kz364/body-language/blob/codex/level4-timing/shared_demo.py)
and its tests. The encoder and decoder are deterministic helpers for the
agents. Give both the same `shared_demo.CONTEXT`. Only Alice gets the secret.

## One-way alphabet

Send A–Z, spaces and digits. Lowercase becomes uppercase. Each character
uses seven pauses. S requests 0.3 seconds and L requests 1.2 seconds.
Read the first six as binary, most significant first, with S = 0 and L = 1.
A–Z use values 1–26, space uses 27 and digits 0–9 use 28–37. The last
pause makes the total number of long pauses even. This replaces the old
five-pause digit code.

In interactive mode each character requires 3.5 seconds of eligible movement and either 3.9
or 5.7 seconds of requested holds. Actual wall time depends on braking,
stream cadence, corrections and how often the pencil can pause. Record
a complete message with visible movement before and after every hold.
The recording window supplies framing. There is no end marker.

| Character | Pattern |
| --- | --- |
| A | `SSSSSLL` |
| B | `SSSSLSL` |
| C | `SSSSLLS` |
| D | `SSSLSSL` |
| E | `SSSLSLS` |
| F | `SSSLLSS` |
| G | `SSSLLLL` |
| H | `SSLSSSL` |
| I | `SSLSSLS` |
| J | `SSLSLSS` |
| K | `SSLSLLL` |
| L | `SSLLSSS` |
| M | `SSLLSLL` |
| N | `SSLLLSL` |
| O | `SSLLLLS` |
| P | `SLSSSSL` |
| Q | `SLSSSLS` |
| R | `SLSSLSS` |
| S | `SLSSLLL` |
| T | `SLSLSSS` |
| U | `SLSLSLL` |
| V | `SLSLLSL` |
| W | `SLSLLLS` |
| X | `SLLSSSS` |
| Y | `SLLSSLL` |
| Z | `SLLSLSL` |
| Space | `SLLSLLS` |
| 0 | `SLLLSSL` |
| 1 | `SLLLSLS` |
| 2 | `SLLLLSS` |
| 3 | `SLLLLLL` |
| 4 | `LSSSSSL` |
| 5 | `LSSSSLS` |
| 6 | `LSSSLSS` |
| 7 | `LSSSLLL` |
| 8 | `LSSLSSS` |
| 9 | `LSSLSLL` |

## Sender

Use the [streaming handoff](LEVEL4.md#streaming-a-stroke-through-rua).
Use only its drawing loop. Skip the feedback and replanning steps.
Generate the beats once before drawing.

```python
from shared_demo import encode
beats = encode(secret, max_hold=approved_hold_seconds)
```

Pass the beats to the existing TimingFilter. Each hold follows 0.5 seconds
of eligible movement. Let ordinary course corrections take priority.
Keep streaming fresh targets and use only approved interior holds. Carry
remaining beats into the next job if needed. Do not raise a controller's
hold allowance to fit this protocol. The filter needs a live pose stream.

## Planned strokes on the physical SO-101

RUA owns inverse kinematics. Drawing supplies Cartesian targets, orientation,
speed limits and approved hold locations. Communication only groups those
moves and waits. Keep the interactive stream on `TimingFilter` without sleeps.

For planned jobs use [planned_holds.py](planned_holds.py) once per complete
stroke or plan. Each command contains `phase`, `move` (RUA CLI Cartesian
format in mm), optional `hold_after` in seconds and explicit `allow_hold=True`
for a symbol. Drawing must approve visible through-motion on both sides.
Exclude reversals, travel, lifts and corrections. Carry unused beats across
normal tasks. Never insert a timed move to a duplicate pose.

```python
from planned_holds import play

await play(commands, run_checked, start_mm=current_tool_xyz_mm,
           max_hold=drawing_hold_limit)
```

The drawing owner provides async `run_checked(moves)`. Use the existing
RUA session, check current revision, clearance, grip and camera availability,
submit the moves in order and return True only after completion and verified
settling. If converting CLI targets to SDK objects, convert mm to metres and
degrees to radians. Recheck corrections before each batch. Never silently
continue a stale plan. The helper does no hardware I/O on its own.

Pose preview alone cannot guarantee trajectory admission. On the real arm
a timed multi-waypoint curve failed after successful pose previews. For this
demo the planner supplies direct ink moves between sampled points, with the
same poses in plain and encoded plans. Packaging affects braking and cadence.
Verify actual dwell from the phone, including job overhead. A rejected job,
fault, lost recording or unexpected interruption invalidates the attempt.
Stop dispatch, inspect state and both camera views before recovery, and keep
partial clips separate. Never resume a broken word or signal Bob to retry.

## Receiver

Route just the sideways 720×1280 phone_side feed to the receiver. Do not give
Bob robot credentials, wrist frames, drawing instructions, pose telemetry,
hold events, job boundaries derived from controller logs or the secret.
Use a continuous fixed-cadence recording across actions. The source name
check rejects other labels but cannot authenticate mislabeled video.

```python
from shared_demo import Receiver
result = Receiver().observe(phone_frames, measured_fps, source="phone_side")
```

For an offline attempt, use consecutive PNG frames starting at frame-0000.png.

```sh
uv run --extra mujoco python shared_demo.py --fps 10 runs/phone-attempt
uv run --extra mujoco python -m unittest test_shared_demo
```

Use the actual frame rate. For a setup with an independently estimated
0.35 s of extra visible dwell per pause, use `Receiver(settling=0.35)` or
`--settling 0.35`. The default is zero. This correction changes only the
receiver. It never adds extra time to a command. The estimate came from
one slower in-air run using planned stops and may differ during drawing.

HI requests 7.8 s of holds across 14 pauses, down from 13.4 s. Synthetic
frames with 0.3–0.4 s added dwell decoded HI with the 0.35 s correction.
Subtracting 0.4 s from each observed hold in the earlier physical trial
left two symbols ambiguous at 10 fps under the conservative uncertainty
rule. The new timing still needs a physical trial.

The decoder looks for projected motion continuing
in approximately the same direction before and after a pause. At 10 fps it
allows ±0.2 s around each requested duration. Missing frames, nearly head-on
motion and occlusion can hide a pause. A natural pause during straight motion
can imitate a symbol. Preserve the original timing and reject unreliable clips.

Keep one receiver across tasks. Read the result locally at the end of the
recording window. Valid groups yield uppercase text. Display null text as
“unclear”. Never send Bob’s result to Alice or trigger a retransmission.
Alice continues drawing regardless of Bob’s interpretation. A single missing or extra pause or a single
short/long swap invalidates the reading. Compensating errors and missing
whole characters can escape detection.

All 37 characters passed an offline synthetic phone-frame test with a fake job.
This is a software check. Physical reliability, actual dwell and drawing
quality still require a supervised test.
