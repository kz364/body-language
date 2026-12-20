# Photo to caricature, drawn by the arm

`caricature_flow.py` runs the whole thing:

1. **Photo.** A frame from a RUA camera (`--camera front`), or `--photo FILE`.
2. **Two things at once**, in two threads:
   - **Cloud:** the OpenAI image API (`gpt-image-1` by default, `--model` to change) redraws the photo as
     a line caricature; `vectorize.py` traces it into pen strokes.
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

Drop a photo on the page (or paste one, or take one with the webcam) and press Run. It runs
`caricature_flow.py` on this machine and shows the progress and the pictures as they appear. "Dry run"
is on by default. A real run needs the box confirming the arm is clear, and then draws without pausing
to check the touch heights. "Stop the arm" ends the run and sends `rua stop`. The page is served to this
computer only.

## Long strokes

The prompt asks for few, long, flowing lines, and `vectorize.py` joins lines that meet end to end,
carrying the pen on through crossings (straightest continuation first, turns up to 70 degrees). Lines
shorter than 6 mm are dropped, so dots and tiny details (pupils, freckles) are lost.

## Status

- Tested: the web page up to the OpenAI call, tracing a line drawing into strokes, the fixed frame, the layout fit, and the dry run with
  `--image` (no cloud call).
- Not yet run: the OpenAI call (no key on the machine it was written on) and a full run on the arm.
  The marks, ticks and draw steps it calls are the ones used for the earlier Lincoln drawing, but the
  frame-style marks and the `--paper` fit have not been drawn on paper yet.
- The photo of the person is sent to OpenAI.
