# Photo to caricature, drawn by the arm

`caricature_flow.py` runs the whole thing:

1. **Photo.** A frame from a RUA camera (`--camera front`), or `--photo FILE`.
2. **Two things at once**, in two threads:
   - **Cloud:** the OpenAI image API (`gpt-image-2` by default, `--model` to change) redraws the photo as
     a minimalist line caricature; a second OpenAI model (`gpt-6.3-astra`, `--lines-model`) turns it into at
     most 20 pen strokes (`--max-strokes`). `--lines trace` uses local tracing (`vectorize.py`) instead, and
     tracing is the fallback if the call fails.
   - **Arm:** `draw_strokes.py` measures the paper height with fading registration marks around the
     picture's frame, then redraws them solid.
3. **Draw.** `draw_strokes.py` draws the strokes inside the frame.

The frame is a fixed 2:3 portrait box (`--box` in `draw_strokes.py`), which is what lets the arm mark
it before the picture exists.

```sh
export OPENAI_API_KEY=...            # or put it in .env (git-ignored)
python caricature_flow.py --paper 150 --dry-run    # photo, caricature and layout picture; arm does not move
python caricature_flow.py --paper 150              # the real run
```

`--paper NEAR_X` is the distance from the base to the near edge of an A4 sheet lying long side across.
The picture is fitted inside a 10 mm margin and the arm's reach. Set `RUA_CLI` and `RUA_ARM` for your setup.

Before the arm moves the script asks you to confirm that everyone is clear (`--hands-clear` skips the
question; only use it after looking at fresh camera frames). After the marks it shows the measured touch
heights and waits for Enter; look at `marks.jpg` first, because the automatic ink reading is rough.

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

`--message TEXT` (or the "Hidden message" box on the page) hides text in the timing of the pen: seven
pauses per character, short (0.3 s) or long (1.2 s), the code in `shared_demo.py` at the repo root
(`timing_code.py` mirrors it). `draw_strokes.py draw --message` cuts each stroke into separate jobs at the
pause points and waits between them. Pauses go only where the pen runs straight on for 9 mm each side,
after at least half a second of drawing.

During a real run the page shows the letters as they are read back. That decoder (`timing_code.Decoder`)
reads the arm's measured tool position, polled with `rua state`; it is not told the message. It is not the
phone-video receiver in `shared_demo.py`.

Limits, as measured so far:
- A 20-stroke caricature at 120 x 80 mm has about 21 usable pause points (3 characters). The drawing step
  makes sure the whole message fits without touching the caricature: pauses that do not fit in the picture
  go on the sides of the frame, which are then drawn as part of the picture, and if that is still not
  enough the pen is slowed so pauses sit closer together. "ID0325" (42 pauses, the default on the page) and "EAST 9PM" (56) fit this way; `preview
  --message` shows where every pause goes (red dots) and nothing is drawn if a message cannot fit.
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
