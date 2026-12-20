# Photo to caricature, drawn by the arm

`caricature_flow.py` runs the whole thing:

1. **Photo.** A frame from a RUA camera (`--camera front`), or `--photo FILE`.
2. **Two things at once**, in two threads:
   - **Cloud:** the OpenAI image API (`gpt-image-2` by default, `--model` to change) redraws the photo as
     a minimalist line caricature; a second OpenAI model (`gpt-6.3-astra`, `--lines-model`) turns it into at
     most 20 pen strokes (`--max-strokes`). `--lines trace` uses local tracing (`vectorize.py`) instead, and
     tracing is the fallback if the call fails.
   - **Arm:** `draw_strokes.py` uses the [20° calibration](CALIBRATION.md) for solid frame ticks
     and the picture. Check the grip and sheet before starting.
3. **Draw.** `draw_strokes.py` draws the strokes inside the frame.

The frame is a fixed 2:3 portrait box (`--box` in `draw_strokes.py`), which is what lets the arm mark
it before the picture exists.

**Getting a small drawing?** At `--paper 150` the default profile fits an 84 × 56 mm
picture. See [the large Lincoln layout](CALIBRATION.md#large-lincoln-layout)
for the 240 mm trial, the stroke transform and the measurements needed to expand coverage.

```sh
export OPENAI_API_KEY=...            # or put it in .env (git-ignored)
python caricature_flow.py --paper 150 --dry-run    # photo, caricature and layout picture; arm does not move
python caricature_flow.py --paper 150              # the real run
```

`--paper NEAR_X` is the distance from the base to the near edge of an A4 sheet lying long side across.
The picture is fitted inside a 10 mm margin and the arm's reach. Set `RUA_CLI` and `RUA_ARM` for your setup.

Before the arm moves the script asks you to confirm that everyone is clear (`--hands-clear` skips the
question; only use it after looking at fresh camera frames). Inspect the frame ticks for skips and snags. The interactive
CLI waits for confirmation. The web run proceeds automatically after the initial clearance check.

## Web page

```sh
python flow_server.py        # then open http://127.0.0.1:8765
```

The page (`flow_page.html`, styled after the Petit Trianon: sage and cream panelling with soft gilt frames) shows four panels: the photo, the caricature, the
pen strokes and a live robot camera. Drop a photo on it (or paste one, or take one with the webcam) and press Run. It runs
`caricature_flow.py` on this machine and shows the progress and the pictures as they appear. "Dry run"
is on by default. A real run needs the box confirming the arm is clear, and then draws without pausing
to check the touch heights. "Stop the arm" ends the run and sends `rua stop`. The page is served to this
computer only.

## Hidden message

For the longer, interruption-tolerant drawing CLI protocol, see
[PACKETS.md](PACKETS.md). The web page uses the compact protocol.
The portrait CLI now precomputes pen jobs, previews intermediate poses
and sends untimed ink moves. The pace option controls spacing on this
profile. Scheduled pauses happen between successful jobs. The planner
first prefers lateral motion, then warns if the requested text needs
less visible holds.

Blank or omitted text sends **HI**. Every drawing message ends with a
seven-pause STOP (reserved index 40, `LSLSSSS`). HI takes 21 pauses
including STOP, or 11.7 seconds of programmed waits plus controller delays.
Both receivers recognize STOP on character boundaries and ignore later
pauses. A missing or misread pause can still break alignment. Use
`draw_strokes.py ... draw --no-message` only for an explicit untimed control.
Calibration ticks carry no message.

`--message TEXT` (or the "Hidden message" box on the page) hides text in the timing of the pen: seven
pauses per character, short (0.3 s) or long (1.2 s), the code in `shared_demo.py` at the repo root
(`timing_code.py` mirrors it). `draw_strokes.py draw --message` cuts each stroke into separate jobs at the
pause points and waits between them. Pauses go only where the pen runs straight on for 9 mm each side,
with spacing based on half a second at the reference pace.

During a real run the page shows the letters as they are read back. That decoder (`timing_code.Decoder`)
reads the arm's measured tool position, polled with `rua state`; it is not told the message. It is not the
phone-video receiver in `shared_demo.py`.

Limits, as measured so far:
- The planner tries the picture first, then frame sides and slower speeds.
  Preview shows the planned pauses in red. Insufficient capacity blocks the
  picture before dispatch. Frame ticks may already have been drawn.
- The marker rests on the paper during each pause, so expect a dot at every pause.
- Tested only on the local simulator and on synthetic motion. The drawing side sent every pause; the decoder
  read synthetic motion correctly but on the simulator caught 11 of 14 pauses, because short pauses there
  are barely longer than the arm's own brief stops. It has not been tried on the real arm; each run saves
  the motion it saw to `cloud-obs/decoder_samples.json` so the thresholds can be set from real data.

## Smooth, simple caricatures

The arm's servos handle long gentle curves far better than corners, so the caricature is asked for as a
quick thin-marker doodle: 8 to 12 long rounded strokes, big simple shapes, open outlines, dots for eyes,
no sharp corners, nothing thick or filled. After the strokes come back, every stroke has its corners
rounded off (`smooth`), and any tiny blob under about 4 mm becomes a single short touch of the pen (`dot`),
because the arm cannot draw small circles or fill shapes in.

## Long strokes

The prompt asks for few, long, flowing lines, and `vectorize.py` joins lines that meet end to end,
carrying the pen on through crossings (straightest continuation first, turns up to 70 degrees). Lines
shorter than 6 mm are dropped, so dots and tiny details (pupils, freckles) are lost.

## Status

- Tested: the web page up to the OpenAI call, tracing a line drawing into strokes, the fixed frame, the layout fit, and the dry run with
  `--image` (no cloud call).
- Tested with real OpenAI calls as a dry run (public-domain Lincoln portrait): about 13 s for the image and
  85 s for the strokes; 20 strokes, 1.2 m of line.
- Not yet run: a full run on the arm.
  The marks, ticks and draw steps it calls are the ones used for the earlier Lincoln drawing, but the
  frame-style marks and the `--paper` fit have not been drawn on paper yet.
- The photo of the person is sent to OpenAI.

### Unframed logo

From rua-sim, preview without moving the arm with
`python draw_strokes.py openai-logo --paper 150 preview --dense-logo --message "IS THIS AGI"`.
The 150 mm paper origin is specific to the trial. Verify placement on a new setup.
The six curves split into twelve inward strokes. No border, registration marks
or extra lines carry overflow. Check `logo-plan.json` for zero missing symbols.
Dense mode is opt-in. It fits 84 pauses including STOP but short movements
can disappear in the side view. Keep camera results separate from sender logs.

End each portrait stroke before lifting. The lift keeps commanded XY and
orientation fixed and rises at 4 degrees/s through steps of at most 3 mm.
Check actual clearance and lateral displacement before the next travel.
If a check fails, inspect the tool, grip, paper and current pose before
planning any recovery. Do not replay a completed stroke.
