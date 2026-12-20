# BODY LANGUAGE • Shared timing demo

Alice and Bob share a language before drawing begins. The receiver gets **only
the phone_side video** and its cadence. The message is in how the pencil moves.
Zero-shot communication is future work.

Use the [communication branch](https://github.com/kz364/body-language/tree/codex/level4-timing)
for [shared_demo.py](https://github.com/kz364/body-language/blob/codex/level4-timing/shared_demo.py)
and its tests. The encoder and decoder are deterministic helpers for the
agents. Give both the same `shared_demo.CONTEXT`. Only Alice gets the secret.

## One decimal digit per attempt

Each digit has five holds. S requests 0.7 seconds and L requests 1.6 seconds.
Exactly two holds are long. Every digit adds 5.3 seconds of requested dwell.
Actual overhead also includes braking, updates and corrections.

| Digit | Pattern | Digit | Pattern |
| --- | --- | --- | --- |
| 0 | LLSSS | 5 | SLSLS |
| 1 | LSLSS | 6 | SLSSL |
| 2 | LSSLS | 7 | SSLLS |
| 3 | LSSSL | 8 | SSLSL |
| 4 | SLLSS | 9 | SSSLL |

## Sender

Use the [streaming handoff](LEVEL4.md#streaming-a-stroke-through-rua).
Replace only the model composition step with the following.

```python
from shared_demo import encode
beats = encode(secret, max_hold=approved_hold_seconds)
```

Pass the beats to the existing TimingFilter. Each hold follows 0.5 seconds
of eligible movement. Let ordinary course corrections take priority.
Keep streaming fresh targets and use only approved interior holds. Carry
remaining beats into the next job if needed. Do not raise a controller's
hold allowance to fit this protocol. The filter needs a live pose stream.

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

Use the actual frame rate. The decoder looks for projected motion continuing
in approximately the same direction before and after a pause. At 10 fps it
allows ±0.2 s around each requested duration. Missing frames, nearly head-on
motion and occlusion can hide a pause. A natural pause during straight motion
can imitate a symbol. Preserve the original timing and reject unreliable clips.

ON means exactly one valid five-symbol word was detected. OFF means incomplete
or ambiguous. Keep the same receiver for a continuation. For a full retry,
start a new receiver. A single missing or extra symbol or a single duration
swap invalidates the word. Compensating errors can still produce a wrong digit.

All ten digits passed an offline synthetic phone-frame test with a fake job.
This is a software check. Physical reliability, actual dwell and drawing
quality still require a supervised test.
