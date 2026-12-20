# Run · girl caricature with ID0325 · 20 December 2026

First full drawing of a generated caricature on the physical SO-101 with the
`portrait20` calibration and a hidden message in the pen's pauses.

| File | What it is |
| --- | --- |
| `caricature.png` | The caricature OpenAI made from the photo (`gpt-image-2`) |
| `strokes.json` | The 20 pen strokes for it (`gpt-6.3-astra`), file scale in metres |
| `strokes.png` | Picture of those strokes, numbered |
| `plan_layout.png` | Where the picture, frame and message pauses (red) go on the sheet |
| `ink_check_ticks.jpg` | Wrist photos of the eight frame ticks drawn first |
| `final_wrist_views.jpg`, `final_wrist_frame.jpg` | Wrist photos of the finished drawing |
| `wrist_camera.mp4` | Wrist camera for the whole session, real speed, about 4 frames a second |
| `logs/` | Output of the dry run that made the caricature and of each drawing attempt |

The original photo and the phone side-view video are not in this folder:
the photo is of a child and the side view shows bystanders, and this
repository is public.

## What happened

1. Dry run from the web page: caricature and strokes in 52 s. Layout 84 x 56 mm
   picture in a 92 x 64 mm frame. ID0325 needs 49 pauses including STOP.
2. Ink check: `draw_strokes.py ... ticks` drew all eight frame ticks with ink.
3. Attempt 1 (`draw --message ID0325`): strokes 1 to 9 drawn, 8 pauses sent,
   then stroke 10 failed with the pen down.
4. Attempt 2 (`--range 10 33`): stroke 10 failed again at once. Stroke 10 then
   drew cleanly alone with `--no-message` (pen speed 14 mm/s instead of 7).
5. Attempt 3 (`--range 11 33 --message ID0325`): strokes 11 to 13 drawn, stroke
   14 failed. No pauses were sent in this attempt.
6. Attempt 4 (`--range 14 33 --message ID0325` with `DRAW_UNTIMED=1`): strokes
   14 to 33 and four frame sides drawn. All 49 pauses sent, all on the frame
   sides (10, 15, 10 and 14).

## The failure

The server's planner rejected timed pen moves: `Calculator error ... between
waypoints, result ErrorSynchronizationCalculation`. It happened only at the
slow message pace (7 mm/s), part-way through a stroke, and left the pen on
the paper. `draw_strokes.py` now prints the server's reason, and
`DRAW_UNTIMED=1` sends pen moves without `at_seconds` so the arm runs at its
capped joint speed. Pauses are waits between jobs, so they do not need timed
moves. `lift_pen.py` lifts the leaned pen straight up after a stop.

## What is and is not verified

- Drawn on paper: frame, hair, face outline, collar. The face details are
  crowded at this size and there is an ink blot on the left of the face where
  the pen rested during the failures.
- The message was sent in full in attempt 4 according to the sender. Nobody
  has decoded it from the video yet.
- A decoder reading from the start of the session sees 8 stray pauses from
  attempt 1 before the clean message, which begins with attempt 4.
- Strokes 10 and 14 were partly drawn twice.
