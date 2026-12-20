# Recovering after an interrupted drawing

The optional `--packet-state NAME` mode in `draw_strokes.py` is for a
series of drawings. It uses one visible, uninterrupted horizontal
stroke per packet. The default CLI and web page still use the compact
seven-pause alphabet. Do not mix the two protocols in one recording.

Preview from the repository root without moving anything.

```sh
python rua-sim/draw_strokes.py run/strokes.json --paper 150 --box .15 .1 preview --message 'IS THIS AGI' --packet-state demo1
```

For a supervised draw use the same arguments with the draw subcommand.
Keep the same name and text on subsequent tasks. Each command plans the
current drawing independently. The sender uses existing straight lateral
strokes of at least 63.5 mm, then eligible frame sides. The sample fits
two packets and defers eleven. Use fresh space for subsequent drawings.
A checkpoint records message progress only. Repeating a drawing still
draws its picture. Never auto-replay a failing motion or reuse a previous
clearance check. Leave the arm stopped until the operator verifies the
marker, current pose and sheet.

The private checkpoint lives in ignored `rua-sim/cloud-obs/packet-NAME.json`.
It advances by atomic replacement after the final move and verified lift
for a packet. A failed stroke stays pending. Retry it on the next eligible
stroke in a separately authorized task. No feedback from the receiver
is needed. Start a new name and a new receiver for each new message.

## Reading phone recordings

Pass only original `phone_side` folders from `dual_capture.py`, in order,
or equivalent four-column track CSVs. Include all takes for one message.
Do not pass the controller log, checkpoint, image or stroke plan.

```sh
python rua-sim/stroke_packets.py take1/phone_side take2/phone_side
```

The detector assumes the December sideways 720 × 1280 view. Adapt the
crop and height thresholds if the camera moves. A visible lift brackets
each packet. Clipped strokes and gaps over 0.6 seconds are rejected.
A new stroke starts fresh. Missing and extra detected pauses cannot shift
all subsequent characters. Identical retries are idempotent and conflicting
copies prevent completion.

## Format and cost

Each stroke carries 15 short or long waits. A shortened extended Hamming
code protects a four-bit slot and six-bit value. One flipped bit can be
corrected and two detected. Slots 0–13 carry characters from the existing
alphabet. Slot 15 carries the XOR of the character values. A zero value
at the message length is STOP. One erased character can be reconstructed
when both recovery and STOP arrive. Report success only if `complete` is
true. Multiple bit errors, missed lifts and mixed sessions can still
corrupt results. This is error control, not authentication.

The limit is 14 characters. HI takes 60 pauses over four strokes.
IS THIS AGI takes 195 over thirteen, compared with 84 in the original
run. The packet mode has been tested offline with injected faults,
synthetic tracks and mocked RUA dispatch. It has not been tested on the arm.
