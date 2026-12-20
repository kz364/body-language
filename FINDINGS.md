# BODY LANGUAGE hardware findings

## What the team is testing

Alice draws a picture while sending text through pauses inside strokes.
Bob gets the shared alphabet, timing convention and a fixed phone view.
A successful demonstration needs both a recognizable drawing and an
independent camera-only readout. Never give Bob this log, a target message,
the stroke plan, wrist video, controller timing or joint data.

Use [DEMO.md](DEMO.md) for the current one-way protocol. The earlier
feedback and zero-shot experiments in [LEVEL4.md](LEVEL4.md) are separate.
There is no overhead cap in the current experiment. Report elapsed time
and compare with an identical untimed drawing before claiming overhead.

## Logo run and interruption recovery

[Fresh-sheet attempt, anonymized telemetry and overlay videos](run/logo/README.md).
The logo was drawn. The phone saw 42 candidates and read `I? THI`.
The controller completed 47 of 84 waits before the far-side stop.
Neither got through STOP. Keep sender timing separate from the phone
readout. Use [packet mode](rua-sim/PACKETS.md) for the next supervised
multi-drawing test after validating reach. The new code has offline tests only.

## Portrait contact update

Read the [20° calibration and direction limits](rua-sim/CALIBRATION.md)
before drawing. Near the arm, use local writing heights around 73.3–73.6
mm for a short check. Favor inward travel. Outward snagging was reported
on the previous sheet, and fresh outward probes produced only dots.
The RUA drawing CLI and web flow now default to the bounded portrait20
profile. The integrated workflow has only been tested offline. Check
horizontal and inward strokes on the current sheet before a full drawing.

## Integration

- Drawing owns geometry, stroke order, motion limits and correction.
  RUA solves IK. Check poses, then check actual job completion. Successful
  previews did not guarantee that the trajectory would run.
- For planned drawings use [planned_holds.py](planned_holds.py). Supply
  direct ink moves. At an approved interior point, finish the job, check
  settling, then wait on the sender before submitting the next job.
  RUA rejected a positive duration at an unchanged target. A timed curve
  also failed during preparation. Short direct moves worked around both.
- For live corrections use [live_timing.py](live_timing.py). Keep sampling
  and let a new drawing revision override a hold. Avoid blocking the stream.
- Use seven symbols per character, including parity. Short and long waits
  request 0.3 and 1.2 seconds. Visible dwell also includes braking, state
  checks and dispatch. Measure it for each setup. Avoid pauses near lifts,
  reversals or motion along the camera axis. Carry unused symbols across
  ordinary tasks. An unplanned stop invalidates the attempt.
- Read [calibration measurements](rua-sim/CALIBRATION.md) before hardware
  use. Recheck the actual grip, paper, workspace and both cameras. After a
  controller restart the tool settled about 12 mm lower. Joint effort is
  available but has no verified contact threshold. Confirm ink visually.

## Trial log · 20 December 2026

### Smiley

[smiley.py](smiley.py) plans HI across the outline and mouth. The SO-101
drew two eyes, a smile and an outline with a small gap. The rejections
above split the recording. The drawing was recognizable. HI was not
verified from a continuous take. Do not splice those clips to score it.

### Rainbow

The supervised SO-101 completed five nested arcs in blue over the existing
smiley, then lifted. The wrist view showed the five bands overlapping the
old drawing. RUA completed 36 batches without a rejected move. The phone
recording lasted 91.32 s including setup and final hover. No plain baseline
was recorded for this trial.

[The planner](rainbow.py) used `plan(187, 0, [38, 33, 28, 23, 18], 82, 69.6, "HELLO")`.
These are historical measurements in mm. Recalibrate before another run.
Eight direct chords per band leave seven interior holds. Direction alternates
between bands. The five characters requested 21.3 s of holds in total.

**Replay candidate HELLO. Conservative readout unclear.** A first pass
missed slow travel near an arc end and shifted the symbol groups.
[phone_replay.py](phone_replay.py) also checks motion across two frame
intervals. It found 35 pauses from 847 phone frames. Measured short pauses
were 0.789–1.190 s and typical long pauses were 1.705–1.920 s. Symbol 34
lasted 2.701 s. The experimental 1.45 s split gave five valid parity groups,
but the outlier triggered review. Thresholds were adjusted on this take
with the expected text known. This was not a blind validation.

The side phone was named `front` in RUA. Verify the physical view before
mapping it to the phone-only channel. This diagnostic uses the dark tip
against a yellow background. The older red-shaft tracker expects a different
marker. The crop, lift cutoff and timing thresholds depend on this camera
position. Run `python phone_replay.py FOLDER` with only sequential sideways
720×1280 JPEGs named `00000.jpg` onward and a `timestamps` file containing
frame number, request start and request end in seconds. The diagnostic
uses each request midpoint. Keep private recordings outside Git.

### Girl caricature with ID0325

Generated caricature, 20 strokes split into 33, portrait20, 84 x 56 mm.
Planned ID0325 plus STOP as 49 pauses at 7 mm/s. Three attempts stopped
with the pen down when the server rejected timed moves
(`ErrorSynchronizationCalculation`). The fourth, with untimed pen moves
(`DRAW_UNTIMED=1`), finished the picture and sent all 49 pauses on the four
frame sides. Attempt 1 had already sent 8 pauses. No camera-only readout
yet. Files and logs are in [run](run/README.md).

## Next validation

Freeze the receiver before recording a new, undisclosed five-letter word.
Use blank paper, keep the phone fixed, and save an uninterrupted take.
Compare the camera-only result with the sender after decoding. Report
ambiguous symbols and any drift. Use the same plain plan to measure overhead.

## Video workflow

1. Identify both feeds from fresh frames. Start [record_views](dual_capture.py)
   with the existing RUA client, a new private folder, two fresh asyncio
   events (stop, ready) and the verified phone and wrist names. Monitor the
   recorder task for failure or timeout while waiting for ready. Check both
   frame sequences and cadence before motion. Keep recording through the
   final lift. Set stop and await the recorder in cleanup.
2. Give Bob only the phone_side folder. Decode at original speed. In the
   edit, align both views using the midpoint of each request interval on
   the shared monotonic clock. Inspect a common lift for camera lag. Keep
   gaps visible and avoid pairing unrelated takes.
3. Place the decoded phone video on the left and the wrist feed on the
   right. Retain both aspect ratios. Speed up the finished composite for
   short submissions, preserving the measured seconds in the overlay.
   Check the beginning, middle and end before delivery.
4. Requiring both cameras for RUA motion does not save both feeds locally.
   The rainbow run saved only two local wrist stills. RUA Cloud provides
   session downloads only after the shared session ends. Never disconnect
   a teammate to get footage. Label any interim stills explicitly.

### Blossom preparation

[blossom.py](blossom.py) is an offline single-marker approximation of the
[OpenAI Blossom](https://openai.com/brand/). Six strokes carry 77 holds,
including two encoded spaces. The 50 mm plan requests 51.9 seconds of
holds. The robot was occupied during planning. No physical result or
camera decode has been established. The smallest eligible projected
movement is only about 2 mm in the lateral axis. Check the new framing
and tracking noise before relying on this density.

For the next supervised attempt, use [record_attempt](dual_capture.py)
around the drawing callback. It waits for five local frames in each
folder before invoking the callback. Call the supplied capture check
before every batch in addition to motion and operator checks. Verify
the current starting pose and recalibrate if the grip or sheet changed.
Do not reuse a previous session's starting coordinates.

### Portrait baseline and pause selection

A read-only 119.8 s recording captured the ongoing Lincoln drawing at
about 9.5 phone and 9.7 wrist frames/s. Treat it as an unencoded sample.
Only the phone entered the pause analysis. The wrist view was for context.
Nine near-paper intervals spanned just 1–14.5 horizontal pixels each.
Some of the motion is nearly invisible from the side. Apparent stillness
alone cannot identify a symbol.

For this framing the phone tracker used the dark tip in the sideways
crop (330, 380, 444, 732), rejecting stray ink pixels outside 12 px
laterally and 13 px vertically from the medians. The table varies only
the minimum same-direction horizontal travel on each side of a pause,
measured over 0.85 s. Counts are candidates before duration review.

| Minimum travel per side | Portrait candidates | Rainbow candidates |
| --- | ---: | ---: |
| 2 px | 2 | 38 |
| 3 px | 1 | 35 |
| 3.5 px | 0 | 35 |
| 4 px | 0 | 35 |
| 5 px | 0 | 34 |
| 6 px | 0 | 32 |

The 3 px rule found a 0.432 s stop near 82.4 s and flagged it for review.
No complete character decoded. At 4 px the rainbow still yielded the
HELLO candidate with symbol 34 under review. Try 4 px at this scale on
a new blind recording. The shipped diagnostic still uses 3 px. Keep
the 0.3/1.2 s sender waits for the comparison and skip poorly projected
segments. Carry beats across tasks as needed. A change of phone angle,
scale or cadence warrants another baseline. These two recordings do
not establish an optimal duration or a general false positive rate.

## Unframed OpenAI logo, 20 December

The dense compact plan encoded IS THIS AGI and STOP in 84 waits on 12
inward strokes. The first three recordings covered ten strokes.
Controller timestamps recovered IS THIS AG and four more symbols (74 waits).
The phone detected 42 candidate pauses and recovered no reliable letters.
Neither channel received STOP. Both camera views were captured. The overlay
cuts gaps between recordings and labels the two readouts separately.

The first release shifted about 4.05 mm. Keeping commanded XY and angle
fixed during release reduced the next two observed shifts to 2.24 and
2.33 mm. The two later lift stops measured Z 81.03 and 81.60 mm against
90.72 mm commanded. RUA briefly reported a fault after the second one.
A subsequent supervised clearance-only move reached 84.79 mm with about
4 mm lateral shift. The clearance check failed before stroke 11.

### Completion after supervised checks

A fresh vertical check reached 86.25 mm. Stroke 11 completed the text.
The following lift reached 81.76 mm and failed the independent 9 mm XYZ
tracking check. The operator confirmed clearance again. A separate lift
reached 85.11 mm before stroke 12 sent the remaining STOP symbols.
The final release reached 84.94 mm and passed the revised logo checks.
All 12 strokes completed with no framing lines. The wrist view shows small
gaps and uneven joins. Clean stroke endings remain unverified.

Across the five drawing recordings the controller logged 84 waits matching
IS THIS AGI plus STOP exactly. The independent phone tracker detected 51
candidate pauses and decoded no valid letters or STOP. The recordings
omit downtime between segments and a separate clearance-only check.
[Timing data](run/logo/unframed-timing.json) contains controller and phone
events as start, end, duration (seconds on the joined timeline) and symbol.
Keep it out of receiver inputs. The 75 mm logo floor does not override
tracking or sideways drift checks. Investigate pose-dependent sag and tool
orientation before retrying. Tool Z is not measured tip clearance.

### Offline replay with a job clock

Run `python rua-sim/assisted_replay.py` from the repository root.
The unframed recording decoded as IS THIS AGI plus STOP (84/84) when
given phone optical motion and the times RUA jobs started. This is a
separate experiment from the phone-only attempt above. The clock tells
the receiver when to sample and carries timing information itself.
The receiver does not use planned waits, job end times, text, stroke
geometry or the wrist feed. Controller waits are added for display after
classification. The thresholds were tuned on this recording. Test on
new footage before claiming generalization.

The replay fixture has one entry per recording with launch times and
phone samples (seconds, tip height in pixels, optical motion in pixels).
When the pen is down, movement in the 0.8 to 0.1 seconds before a launch
suggests a short wait. A still window suggests a long one. Missing samples
can produce an erasure. Decode before trimming idle footage or changing speed.
