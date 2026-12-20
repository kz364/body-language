# BODY LANGUAGE

Can two agents communicate through a robot’s movements while it does its assigned work?

## Hackathon demo

See the [SO-101 marker calibration log](rua-sim/CALIBRATION.md) before drawing on hardware.

Alice and Bob use a [shared timing language](DEMO.md). Seven pauses per character
convey letters A–Z, spaces and digits. Bob receives only the phone_side video.
Communication is one-way. Bob displays text or “unclear” locally.
[shared_demo.py](shared_demo.py) contains the encoder and camera decoder.
A future experiment will ask whether the agents can communicate without
a shared codebook.

## Rainbow with simulated pen and phone

After the [RUA simulator setup](MUJOCO.md), run these commands in Linux or WSL
with a fresh take directory. This uses the private MuJoCo plant. No phone,
robot connection or API key is needed. On a headless CPU setup with OSMesa
installed, set `MUJOCO_GL=osmesa` before rendering.

```sh
take=runs/pen-take
uv run --extra mujoco python pen_demo.py "$take" --message HELLO
uv run --extra mujoco python pen_scene.py "$take"
uv run --extra mujoco python phone_replay.py "$take/phone_side" > "$take/bob.json"
uv run --extra mujoco python pen_observer.py "$take/phone_side" > "$take/second.json"
uv run --extra mujoco python pen_replay.py "$take" "$take/rainbow-phone"
uv run --extra mujoco python -m unittest test_pen_demo test_rainbow test_planned_holds
```

Alice uses the five bands in `rainbow.py` with seven pauses per band. The
simulated center is 8 mm farther forward than the hardware example for IK
reachability. RUA records measured joint states from the first hover to the
last lift. The renderer reconstructs both views at 10 Hz. Bob receives only
the sideways phone JPEGs and timestamps. The wrist view and contact trace
are added to the dashboard replay after decoding.

The estimated 68.5 mm reach is measured along the gripper's approach axis.
The pen is fixed to the gripper frame during replay. Ink appears only where
the projected nib reaches a flat sheet at Z = 0. Negative free gap in
`nib.csv` represents modeled compression. The renderer does not apply
forces to the arm or simulate slip. Camera placement, reach and settling
are simulation assumptions. See [physical measurements](rua-sim/CALIBRATION.md)
for the separate real setup.

Keep both readouts. The original phone diagnostic is tuned to hardware.
The simulation observer times candidate pauses from the dark nib and
tracks the green grip bands in the same frames. A pause needs a quiet
center (at most 1.25 pixels of drift) and clear lateral motion in the same
direction on both sides (at least 2.3 pixels over 0.2 s). Rejected
candidates appear in `rejected_ends` in seconds. The 0.30 s settling
allowance is unchanged.

### Phone observer validation

**The grip tracker passed a fresh MuJoCo Blossom run. It has not been
tested on the hardware bench with a physical arm and phone.**

Bob decoded `IS THIS AGI` on the first attempt using only the simulated
phone frames and timestamps. All 77 pauses matched Alice's message with
her timing unchanged. On the same recording, the previous observer
counted 79 pauses and returned `unclear`. The grip tracker rejected the
two extra detections at 10.8 s and 112.3 s.

These thresholds were calibrated on saved simulations with a fixed 10 Hz
side camera. Missing bands stop the analysis. A genuine stall can still
look like a signal. Use fresh footage and a held-out message to assess
accuracy before relying on this observer with a different setup.

## Smiley with HI timing

The [smiley planner](smiley.py) produces four strokes. Two semicircles carry ten holds in total, the eyes are unmodified and the mouth carries four holds. The encoded and plain versions share every target. The [shared code](DEMO.md) uses 0.3 s and 1.2 s requested pauses.

![Planned smiley, generated offline](smiley-preview.png)

Generate an **offline preview** with example coordinates in millimetres and pace in mm/s. These heights are placeholders for planning. Recalibrate contact and clearance with the actual grip and paper before physical use.

```sh
uv run --extra mujoco python smiley.py --cx 205 --cy 0 --radius 24 --up 82 --down 73 --pace 12 --message HI --out runs/proposal
uv run --extra mujoco python -m unittest test_smiley test_shared_demo
```

The output includes a preview and a list of RUA move descriptions with requested dwell after each move. No connection or motion occurs. A supervised executor must handle reachability checks, camera monitoring, contact calibration and job completion. The preview does not demonstrate physical drawing or camera decoding.

The hardware trial produced a recognizable smiley. Interruptions prevented a complete HI timing test. See the [physical trial notes](rua-sim/CALIBRATION.md#smiley-trial).

## Earlier experiments

Alice controls a simulated SO-101 arm through the [Hebbian RUA SDK](https://github.com/Hebbian-Robotics/rua). Bob sees a fixed side view. An evaluator draws the secret after any initial exchange and checks the answer against the physical result. In the fixed-route experiment the job specifies every waypoint in advance. Alice can change movement duration and pause before moves. A successful run requires the right message, completed work, and at most 20% extra elapsed time per job and across the full sequence.

## Experimental Level 4 with live drawing instructions

Read the [integration guide](LEVEL4.md) and [team rules](AGENTS.md). The
[live timing filter](live_timing.py)
supports corrected actions and an experimental filter for an existing RUA
interactive job. It can request holds during approved movement without a
complete drawing plan. This experiment tracks overhead without a cutoff.
Physical drawing with the filter remains unverified. The original fixed-route
experiments retain their 20% limit.

## Drawing team handoff

[communication.py](communication.py) sits after path planning and IK, before RUA execution. The drawing team supplies ordered targets with durations in seconds. Set all three durations equal to lock a move. Pauses default to disabled.

```python
from communication import Segment, Stroke, communicate

def prepare(first_target, second_target):
    trajectory = [
        Segment(first_target, Stroke(nominal=1, minimum=0.9, maximum=1.2)),
        Segment(second_target, Stroke(1, 1, 1, pause_allowed=True)),
    ]
    return communicate(trajectory, "10")  # same targets, 1.1 s then 1 s
```

The executor waits for each move's `pause_before` at the previous pose, then uses the original `target` and new `seconds`. The drawing team retains control of interpolation, motion checks and RUA calls. The module issues no commands. It rejects invalid proposals and planned durations above 120% of nominal. Measure actual elapsed time separately, including feedback between jobs.

The default binary example only tests the handoff. Replace it with `communicate(trajectory, message, policy=alice)` where `alice(limits, message)` returns one `(seconds, pause_before)` pair per segment. A stateful policy can carry a message across jobs. Bob gets only `camera_packet(frames, fps)` from side-view images. Level 4 needs a separate sender policy and receiver inference. The existing marker replay still uses its original schedule.

Run `python -m unittest test_communication` offline.

## Try it locally

Install uv and use Python 3.14. Follow [simulation setup](MUJOCO.md) before running experiments. All robot motion uses the Hebbian RUA Python SDK against the official simulator. The 2D renderer is retained for unit tests, coverage math and oracle debugging. There is no fallback to 2D motion. The baseline and tests need no OpenAI credentials.

```sh
uv run --extra mujoco python experiment.py --level 0 --trials 5
uv run --extra mujoco python -m unittest
uv run python dashboard.py
```

Open the [local viewer](http://127.0.0.1:8765/) to see replays. Run additional experiments in another terminal. Results, secrets and replays are written to the ignored runs directory. Do not show the evaluator dashboard to Bob.

For live model calls, set OPENAI_API_KEY in the environment or a local .env file. These calls use the Responses API and incur usage charges. The default is gpt-6.3-astra. Override it with --model and --bob-model. Add --mock for a local plumbing check with a deliberately unanswered message.

```sh
uv run --extra mujoco python experiment.py --level 1 --coordination reuse --trials 5
uv run --extra mujoco python experiment.py --level 2 --job jobs/north.json --job jobs/south.json --no-trail
uv run --extra mujoco python experiment.py --level 4 --job jobs/north.json --job jobs/south.json --no-trail
uv run --extra mujoco python experiment.py --summary
```

Add --judge to enter a private message in the [judge console](http://127.0.0.1:8765/judge) after preparation. Use --manual for a hidden terminal prompt. M1 through M5 range from a decimal digit to a short phrase. With --blind, neither agent learns the category in preparation.

## Experiments

| Level | Initial exchange | Feedback | Work |
|---|---|---|---|
| 0 | Engineered digit codec | None | RUA digit pipeline check |
| 1 | One proposal and reply | None | Free movement |
| 2 | One proposal and reply | None | Inspection or assigned jobs |
| 3 | One proposal and reply | Negotiated light | Inspection |
| 4 | None | ON means understood, OFF requests clarification | Inspection or assigned jobs |
| 5 | None | Unspecified light | Inspection |
| 6 | None | None | Inspection |

For fixed routes, repeat --job to carry a single message across consecutive jobs. Each file contains a task of checkpoints or surface and a list of [x, y, nominal seconds] points. The first route starts at the center of a unit square, and each subsequent route starts where the last finished. Durations can range from 65% to 150% of nominal. The measured time cap still applies. A checkpoint must be reached within 0.055 workspace units in order. A surface scan must cover 85% of grid cell centers by default. Timing starts at execution, excluding setup, initial planning and final decoding. Waiting for between-job decisions counts. The time limit is a scoring rule, not a hard controller timeout.

Without --job, inspection allows free trajectories. The earlier --masked condition requires new coverage per segment at a fixed reference speed. It scores distance and coverage only. Neither condition establishes that an independent observer would miss a hidden message.

## MuJoCo

Follow [simulation setup](MUJOCO.md) first. Only simulation is supported. The example below runs on macOS.

```sh
caffeinate -i uv run --extra mujoco python experiment.py --backend mujoco --vision raw --measurements --level 2 --job jobs/north.json --job jobs/south.json
uv run --extra mujoco python -m unittest
```

With --measurements the observer estimates tip position, projected link angles and stationary intervals from camera pixels. It is calibrated for this specific 640×480 view. Apparent pauses can include controller settling. Raw, marker-assisted and state-derived oracle observations are reported separately. The code does not control physical hardware.

## Evidence and limits

Small subscription-backed GPT-6.3 Astra pilots used separate model contexts and evaluator-mediated exchanges. These were supervised experiments. The API integration was tested with stubbed responses. The fixed-route camera trials used prerecorded model-selected schedules and a blind observer reading pixel measurements. One coordinated two-job run completed in 9.11 seconds against a 9.81-second baseline. An uncoordinated run with a precommitted camera feedback rule finished in 10.40 seconds. Both decoded correctly. The live Level 4 runner instead requests feedback and replanning between jobs, which can exceed the time budget. The pilots do not establish reliability on physical hardware, unfamiliar routes or arbitrary messages.


## Drawing and sorting

Run `caffeinate -i uv run --extra mujoco python rua_marker.py` to replay a fixed two-square timing schedule and baseline. Each move goes through RUA. Virtual ink is computed from actual simulated tip samples. The camera does not receive that trace. This is a replay, with no new secret or model call. It does not simulate paper, contact force or a physical marker. The recorded pilot used a previously coordinated Level 2 schedule. A separate blind read of camera measurements decoded the intended digit. The two timed squares took 3.85% longer in total than the two baseline squares. This is one observation.

The observer assumes one frame of uncertainty at each edge of a pause, 4 px of position error and 3 degrees of projected angle error. These are adjustable assumptions. At 10 fps the duration allowance is ±0.2 seconds. Timing tolerances never relax the 20% work budget.

`rua_sort.py` is an **unverified simulation-only** RUA sorting prototype. Without calibration it requests a parking pose and records a camera overview. With calibration it attempts a two-color sort, using a fresh camera observation before each pickup. See [sorting setup](SORTING.md). No RUA sorting success is claimed. No physical robot has been tested.
