# Working in parallel on BODY LANGUAGE

Start from current `origin/main` on a separate branch per task, for example
`codex/drawing-marker` or `codex/communication-rhythm`. Check `git status` first.
Keep unrelated edits and recordings out of your commits. Use separate checkouts
if two agents are editing concurrently on the same machine.

## Read before continuing the hardware demo

Keep [portrait20](rua-sim/CALIBRATION.md) as the drawing default. Never
apply upright pressure to the measured writing heights. Plan holds after
splitting strokes at X reversals. Omitted or blank drawing messages send
HI followed by STOP. Preserve STOP when changing the sender or receivers.


Start with [FINDINGS.md](FINDINGS.md) for the last physical trials,
known failure modes and what remains unverified. The team is testing
whether a robot can transmit text through pauses while drawing an ordinary
picture. Keep drawing independent of the message. The rainbow experiment
uses one character per arc. Treat hardware access and clearance as
session-specific. Never reuse a previous handoff or pose as authorization.

Update the trial log in FINDINGS.md after each hardware experiment. Include
the drawing, protocol, actual result, interruptions and camera-only readout.
Keep the answer key and this log out of Bob's input.

## Default video format

Show the phone side view with decoding on the left and the synchronized
wrist feed on the right. Record both continuously in the same take using
[dual_capture.py](dual_capture.py). See the [video workflow](FINDINGS.md#video-workflow).
Bob receives only the phone view. Add the wrist view in editing after
decoding. Keep displayed pauses in real seconds even on a sped-up export.

## Interrupted drawings

Read the [logo take and observed errors](run/logo/README.md) and
[packet handoff](rua-sim/PACKETS.md). Preserve the camera-only boundary.
Do not count scheduled pauses as completed. A packet checkpoint belongs
to the sender and never authorizes motion. Keep the near edge fixed when
enlarging, validate additional reach away from the base, and check the
actual lift before lateral travel.

## Current one-way demo

Follow [DEMO.md](DEMO.md) first. Alice and Bob share the seven-hold alphabet
code in `shared_demo.py`. Communication owns that file and `test_shared_demo.py`.
Use only the phone_side stream for Bob. Keep wrist images, commanded targets,
telemetry, credentials and the secret out of his process. No fallback cameras. Bob reports text or unclear locally. Never send a
light, acknowledgement or retry request back to Alice in this demo.
Use the existing drawing-owned RUA stream and maintain course corrections.
Run `uv run --extra mujoco python -m unittest test_shared_demo` locally. Zero-shot Level 4 is a future experiment.

For planned moves follow [the hardware handoff](DEMO.md#planned-strokes-on-the-physical-so-101).
RUA solves IK. Use `planned_holds.play` with drawing-approved interior
points and verified completion. Never send a timed stationary move. Split
timed ink curves in the drawing planner. Abort a failed attempt without
automatic replay. Run `python -m unittest test_planned_holds` offline.

## Who changes what

| Area | Primary files | Responsibility |
| --- | --- | --- |
| Drawing and motion | `rua_marker.py`, `rua_backend.py`, `test_rua.py` | Artwork, stroke order, path planning, IK, timing limits, interpolation, motion checks and RUA execution |
| Communication | `level4.py`, `test_level4.py`, `communication.py`, `agents.py`, `observer.py`, `uncertainty.py`, `test_communication.py`, `test_observer.py` | Alice's timing policy, camera measurements, Bob's inference and feedback |
| Shared integration | `experiment.py`, `assigned.py`, public timing interface, dependencies and README | Coordinate edits with the other team before changing shared behavior |

Keep new code and tests in your own area where possible. For a shared change,
name one editor in the PR, show the proposed input and output, and add a
contract test. Keep existing callers working until both teams have migrated.
Report tests run and any unverified assumptions in the PR.

## Drawing instructions flow through communication

Read [Level 4](LEVEL4.md) before editing either side. Experimental code and
tests are included on main.
Communication owns `live_timing.py`, `pencil_camera.py` and their tests too.
Choose the interface that matches the drawing controller.

- For RUA interactive pose streams, drawing owns the single job. Pass each fresh
  target through `TimingFilter.update` with measured motion, monotonic sample
  time, drawing revision and explicit interior hold permission. Plan Alice's
  rhythm before streaming. Never wait on a model in the control loop.
- On a hold, freeze path progression while continuing to sample. A fresh
  correction increments the drawing revision and takes priority. Never replay
  a cached pose or assume target admission means arrival. Propagate failures
  to the drawing owner. Leave holds off unless the drawing team approves them.
- For planned segments, use `RollingSession` one action at a time when course
  corrections are expected. Never assume the full drawing is known. The
  batch handoff below also supports preplanned jobs.

## Planned segment handoff after IK

1. Drawing supplies ordered `Segment(target, Stroke(nominal, minimum, maximum, pause_allowed))` values in seconds. Equal durations lock speed. Only allow a pause where holding the **previous pose** is acceptable.
2. Call `communicate(trajectory, message, policy=alice)`. Alice receives timing limits and the message and returns one `(seconds, pause_before)` pair per segment. Preserve every target unchanged and in order. Never alter joint angles, add marks or reorder strokes to send a message.
3. Drawing consumes each `TimedMove`, waiting `pause_before` before moving to `target` over `seconds`. Reject invalid schedules before execution. Use the Hebbian RUA SDK for all motion. The current marker replay is a separate baseline.
4. Compare elapsed time against the same task at nominal timing. For the new Level 4 module, report overhead including between-job decisions without a cutoff. In segment mode only allow intentional pauses at approved interior waypoints. See [Level 4](LEVEL4.md). Legacy experiments keep their original scoring rules.

Bob knows the signal uses speed, pauses and rhythm across jobs. Use camera
positions and angles to estimate timing. Keep the secret, sender policy,
execution logs and telemetry out of Bob's observations. Level 4 has no shared
codebook. ON means understood and OFF requests clarification between jobs.

## Test independently

- Drawing can pass `policy=lambda limits, message: [(s.nominal, 0) for s in limits]` to exercise the handoff without an encoder. Run `python -m unittest test_rua test_communication`.
- Communication can use opaque dummy targets and saved side-camera frames without IK or a robot. Run `python -m unittest test_live_timing test_rolling test_level4 test_communication test_observer`. The default binary policy is a wiring example only.
- Before merging shared changes, run both checks in the project environment. See [the README](README.md#drawing-team-handoff) for the handoff example.

Keep tests offline by default. Coordinate exclusive hardware access with the
operator before any live run. Never interrupt another team's RUA session.
Keep cloud tokens, local credentials and private run data out of Git.
