# Level 4 communication and drawing handoff

For today’s [shared-code demo](DEMO.md), use the streaming filter below with
`shared_demo.encode` and the phone_side-only `Receiver`. The zero-shot prompts
and model-based composition in this document are reserved for future work.
The demo is one-way. Skip all light, feedback and retry logic below.

The [implementation branch](https://github.com/kz364/body-language/tree/codex/level4-timing)
contains the experimental modules and tests referenced here. Work from that
branch to try them. Reading this guide on main does not mean the filter is installed.

## Choose the interface that matches the drawing controller

| What drawing already provides | Entry point | What communication may change |
| --- | --- | --- |
| A fresh RUA `LivePose` stream with measured progress | [TimingFilter](https://github.com/kz364/body-language/blob/codex/level4-timing/live_timing.py) | Approved holds during motion, including a single long stroke |
| One planned action at a time, with course corrections | [RollingSession](https://github.com/kz364/body-language/blob/codex/level4-timing/level4.py) | Segment durations and approved interior pauses |
| Several complete jobs for an offline experiment | `level4.run` | Same segment rules, with per-job and total elapsed time |

The drawing team owns geometry, IK, motion checks, camera capture, arrival
checks and the RUA job. Communication consumes drawing instructions. It never
acquires a competing job, changes targets or invents intermediate points.
Use one timing interface for a given movement.

## Streaming a stroke through RUA

```text
drawing controller → fresh pose + progress + permission → timing filter → existing RUA job
                                                              ↑
                                         Alice's private timing choices
side-camera frames → Bob → ON/OFF between jobs → Alice
```

The [RUA control model](https://github.com/Hebbian-Robotics/rua/blob/main/docs/control-model.md)
distinguishes planned batch jobs from interactive jobs. The latter follow
the latest tool pose. `await job.update(pose)` confirms admission. Drawing must
check actual progress and arrival. `await job.hold()` brakes while retaining
the job. A fresh target is required to move again. `arm.stop()` ends motion.
There is no automatic continuation of a suspended batch path. Interactive
retargeting may change the physical trace even if every pose is unchanged.

Alice composes a list of movement and hold durations before the job. The filter makes
no model calls and never sleeps. It waits for RUA command acknowledgments. The
drawing controller keeps sampling while held. Use the existing RUA connection
and the same interactive job for the whole stroke. The following is integration
pseudocode. The drawing team supplies the controller-specific variables.

```python
from live_timing import TimingFilter, compose
from level4 import receive
from pencil_camera import pencil_packet

beats = compose(alice, secret=secret, fps=fps, max_hold=approved_hold_seconds)
gate = TimingFilter(beats, max_hold=approved_hold_seconds, freshness=freshness_seconds)

# Inside the drawing controller's existing async interactive job
async for sample in drawing_samples:
    admitted = await gate.update(
        job, sample.pose, revision=sample.plan_revision,
        observed_at=sample.monotonic_time,
        moving=sample.measured_moving,
        allow_hold=sample.interior_hold_allowed,
    )
    if not admitted:
        continue  # freeze path progression and collect another fresh sample
    # Drawing checks actual progress before advancing to another point.

# Outside the control loop, after collecting a full job
decision = receive(bob, frames, fps, final=is_last_job, observe=pencil_packet)
```

- Send serial updates. Use a local monotonic clock for both sample time and
  filter time. Increment the drawing revision for each new action or course
  correction. This is separate from the SDK's arm revision. A newer revision
  supersedes an active hold. Older revisions and stale samples are rejected.
- Set `moving` from measured progress. Set `allow_hold` only in an approved
  interior region. Both default to false. Motion time accrues between consecutive
  eligible samples of the same revision. A partly completed interval carries
  across actions. Natural pauses, corrections and long sample gaps add no time.
- On False, keep the path cursor fixed. Do not discard a required point or
  advance a time-indexed trajectory in the background. The hold timer begins
  after RUA confirms braking. No old pose is replayed. The next eligible
  update comes from drawing. A correction may shorten the requested hold.
- Choose freshness below the deployed controller's input deadline and verify
  the actual update cadence. RUA can hold on input silence. The filter does
  not send keepalives or detect a lost stream on its own. Propagate errors
  out of the job context and recheck state before starting another job.
- `max_hold` limits the requested dwell per beat. Actual stillness may last
  longer if the next sample is late. Keep the drawing controller's independent
  contact and timeout checks. Leave holds disabled when a stop could mark the
  paper. There is no overall overhead cutoff in this experiment.
- A single blocking batch call provides no live samples. Use segment timing
  for that case. Do not run an interactive job alongside the batch. Interactive
  updates accept poses, with no per-update duration argument.
- On a later job reuse the same agent histories. Either pass `gate.remaining`
  to a new filter or replace it with `compose(alice, light=decision,
  remaining=len(gate.remaining), fps=fps, max_hold=approved_hold_seconds)`.
  A partial interval restarts in a new filter. A consumed beat records a
  confirmed brake, even if a correction cut its dwell short.

## Receiver and validation

Bob knows only the channel and public task context. Give him continuous
side-camera measurements, including ordinary gaps. Keep the secret, target
stream, hold timestamps, telemetry and sender policy private. Positions and
angles serve only to estimate timing. Level 4 has no agreed codebook. ON means
understood and OFF requests clarification. The last job returns an answer.

The wrist view showed a red pencil between the jaws. The side view showed
a near-vertical shaft. One real still confirmed localization in the sideways
720×1280 phone feed. The tracker measures projected shaft position. Motion
along the viewing axis may look stationary. Treat missing detections as unknown
and keep the recording cadence intact. Do not fill gaps with the last pose. Recheck framing if the phone moves.

Run `uv run --extra mujoco python -m unittest test_live_timing test_rolling test_level4 test_communication test_observer test_rua`.
Streaming tests use RUA's Python wrapper with a fake native transport. No
real commands are issued. The pilot below tested the earlier grouped interface.
Live hold latency, drawing accuracy, and camera decoding remain unverified.
For an operator-supervised comparison, record the same approved stroke with
and without timing changes. Compare ink continuity, endpoint error, unintended
dots, visible pauses, corrections and elapsed time before enabling contact holds.

## Grouped jobs and offline replay

Run `uv run --extra mujoco python -m unittest test_level4 -v` for offline tests.
They use synthetic 640×480 camera frames with jitter, variable action gaps,
and recorded model decisions. They need NumPy and Pillow. No API requests,
drawing code, simulator launch or physical motion occur in these tests.

### Integration

Use a fresh pair of independent agents per message. Each implements
`ask(prompt, budget, fields=...)` with its own history. The optional
`model_pair()` adapter uses the existing paid API client when run.

```python
from level4 import run

report = run(alice, bob, jobs, secret, execute, fps=10, baselines=baseline_seconds)
```

- Each job contains actions. Each action contains existing ordered `Segment`
  objects from the planner. Approve a pause on segment i only when the pose
  at the end of segment i−1 can be held. A single-segment action can convey
  speed changes only. The first segment of every action always blocks pauses.
- Alice sees only timing constraints, action sizes, the secret and subsequent
  lights. Bob gets camera-derived measurements and the channel description.
  Neither receives a codebook. Only ON or OFF passes back between jobs.
- Supply an executor that completes one job through RUA and returns chronological
  frames at the stated cadence. It receives grouped `TimedMove` values.
  It must enforce physical constraints, including safe hold durations, and
  raise if the task fails. This grouped runner leaves execution to the caller.
- Provide one measured baseline in seconds per job, including ordinary gaps.
  Timing starts after initial planning and ends before final decoding.
  Feedback and replanning count toward the next job. Overhead is a fraction.
  The default is uncapped. Set `max_overhead=0.20` to restore the planning
  and scoring threshold. The older `experiment.py` runner is separate.

## Offline pilot

Two isolated agents exchanged one digit across two synthetic jobs. Only
camera-derived pause intervals and positions were relayed to the receiver.
It sent OFF and then answered 5 correctly. The sender added 60 and 25 seconds
of holds to two 8-second jobs. Natural gaps added 3.7 and 4.5 seconds.
The replay test uses scripted answers and a test clock. It checks the handoff
and camera processing, not fresh model accuracy. This trial cannot establish
whether interior pauses outperform boundary pauses on an SO-101.

## Drawing with course corrections

Use `RollingSession` when only the current action is known. The drawing
controller calls `next_action` after each correction and executes only the
returned moves. Keep recording continuously across corrections. Call
`finish_job` once per completed task, keeping the session for later tasks.

```python
from level4 import RollingSession
from pencil_camera import pencil_packet

session = RollingSession(alice, bob, secret, fps=measured_fps, observe=pencil_packet)
moves = session.next_action(current_segments)
# Execute through the drawing team's RUA controller. Repeat after corrections.
decision = session.finish_job(job_frames, final=is_last_job)
```

A single segment permits speed modulation only. Mark interior pauses allowed
only where the controller permits a hold. A model call per action can introduce
gaps. Keep calls outside the real-time servo loop. The caller measures elapsed
time in this mode.

The optional phone tracker expects the sideways 720×1280 phone_side feed
and the near-vertical red pencil in the observed workspace. It estimates the
shaft center. Contact pressure and depth are unknown. Recheck the crop and color if
the phone moves. A still frame validated localization only. Run
`python -m unittest test_rolling` for synthetic tests.
