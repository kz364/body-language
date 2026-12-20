# OpenAI logo with a ruled frame

The physical SO-101 drew the logo on the fresh sheet. Transmission of
`IS THIS AGI` stopped before the frame was complete. The phone did not
receive STOP. This is a partial result from the seven-pause protocol.

[30-second edit](30s.mp4) · [3×](3x.mp4) · [recorded speed](real-time.mp4) · [wrist view](wrist-logo.jpg)

The left view is the phone and the right view is the wrist. The public edit
crops out the sides of the workspace. Gaps between recordings are cut and
marked. The short edit holds the logo and final readout. Pause seconds are
at capture speed. The controller row is a separate diagnostic.

## What happened

- The first small attempt lost the wrist stream, then a short waypoint
  needed a stop. On the fresh sheet the sender precompiled 103 RUA jobs
  and previewed 492 poses. It put 14 pauses on each straight line, away
  from the tight logo curves. The layout was 88 × 63.6 mm.
- The first three lines carried 42 pauses. At symbol 11 the phone saw
  1.897 seconds of stillness. The client waited 0.302 seconds after the job
  settled. The controller and camera measure different intervals. With a
  1.45 second cutoff this changed a short to a long and broke parity.
  The camera-only result was `I? THI`. Thresholds were tuned on this take.
- The arm settled short of several pen lifts. Tool errors at steps 53, 55
  and 56 were 10.91, 10.55 and 10.11 mm. Step 56 had a separate lift
  correction. The arm stopped again after the next correction reached
  84.73 mm. The last part of the logo is visible in the wrist still.
- At nominal tip X 306 mm on the far frame, step 63 ended 9.10 mm
  from target, including 7.73 mm lower tool Z. Motion stopped before the
  scheduled wait. There were 47 completed waits of 84. The last five were
  short of another camera codeword. A separate vertical lift completed
  and the arm was left holding. No force data was measured.

## Reproduce the review

Run `python rua-sim/phone_frame_replay.py` from the repository root.
The four phone tracks contain seconds, lateral pixels, projected height
pixels and dark pixel count. Each recording starts its own clock. The
phone reader sees only those tracks. It discards runs with fewer than
seven candidates. Its thresholds depend on this camera placement.

[Measurements](measurements.csv) pair reconstructed command targets with
measured RUA tool coordinates. Take IDs refer to consecutive recordings
on one sheet. Lift rows are starting checks. The CSV excludes separate
recovery lifts. Blank observed waits have no following dispatch in that
recording. [Timing](timing.json) uses concatenated video seconds.
Do not provide either file, the video with overlays or this log to Bob.

Keep the near edge fixed when enlarging. Test greater X first with fresh
horizontal and inward checks and a verified lift. The far-side error
rules out treating the full nominal envelope as equally reliable.
