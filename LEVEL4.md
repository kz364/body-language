# Level 4 timing experiment

Run `uv run --extra mujoco python -m unittest test_level4 -v` for offline tests.
They use synthetic 640×480 camera frames with jitter, variable action gaps,
and recorded model decisions. They need NumPy and Pillow. No API requests,
drawing code, simulator launch or physical motion occur in these tests.

## Integration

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
  raise if the task fails. No hardware adapter is included here.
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
