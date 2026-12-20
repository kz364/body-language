# Robot notes: RUA Cloud SO-101 (host3-robot18) and the local simulator

Everything learned about this specific arm and setup. Hardware facts here were
measured on 2026-12-20. Re-check them after anything about the setup changes: the
arm, the gripper, the pen grip, the paper or the phone position.

## Rules for agents (read first)

1. **Always look at fresh camera frames before acting or claiming anything about the scene.**
   Capture the wrist camera *and* the side (phone) camera with `rua observation` and look at them
   before every motion, and before saying where the pen is, whether it is held, touching the paper,
   or what was drawn. Never answer from an older image or from what the last command was
   supposed to do. Check the camera's angle first: phone photos arrive rotated, and the wrist
   camera is tilted forward, so it can't show height or whether the tip touches.
2. **Check for hands and people near the arm in the newest frame before every move.**
3. **Re-measure the pen-down height whenever the position, paper or grip changes.** It differs by
   several mm across the page.
4. **After a controller dropout or fault, assume the arm has fallen and the pen has moved.** Look at
   the cameras before anything else.
5. **Scripts that move the arm must take explicit coordinates.** No hidden default positions.

## Identity and access

| | |
| --- | --- |
| Robot (RUA Cloud) | `host3-robot18` (get its robot ID from `rua arms robots`) |
| Arm name in commands | `host3-robot2-arm1` (the listing calls it `host3-robot18-arm1`; commands use `host3-robot2-arm1`) |
| Cameras | `host3_arm18_wrist` (built in); `phone_side` (phone added by invite, optional) |
| API | `https://api.hebbianrobotics.com` |

- Sign in once with `rua auth login`. `rua select ROBOT_ID` saves the robot for later commands.
- The CLI is built from source: `~/rua/target/debug/rua`. No `rua` is installed on PATH.
- The Python SDK **does not** read `rua select`. It talks to the local simulator
  unless `RUA_API_URL` is set, so simulation scripts can't move the real arm by accident.
- Sessions are recorded. `rua connect` before moving; at the end `rua disable host3-robot2-arm1`
  (returns home, then motors off) and `rua disconnect`.

## Hardware

- SO-101, 5 joints (`shoulder_pan, shoulder_lift, elbow_flex, wrist_flex, wrist_roll`), max 143 deg/s.
- Gripper: soft TPU fin-ray fingers. One finger is fixed (left in the wrist image), the other swings toward it.
  `gripper_opening` 0 = closed, 1 = open; 0.6 is plenty to insert a pen.
  Closing on a pen/marker stops around 0.02–0.03 and the server reports "holding an object".
- Wrist camera sits above the gripper looking along the fingers, but **tilted forward**: with
  approach down, image up ≈ world +X (away from robot), image right ≈ world −Y. Roughly 4.5 px/mm on
  the table at tool z ≈ 76 mm. It cannot judge height; use a side camera for that.
- The base sits on a raised black stand. The server's surface guard keeps the tool point
  (between the fingertips) ≥ 10 mm above its z = 0.

## Measured accuracy (much worse than simulation)

- Settles **3–9 mm below** the commanded height and 2–5 mm short in x. The error depends on pose.
- Gear slack: a 1 mm command can produce 0–1.3 mm of real movement, sometimes in the wrong
  direction just after a reversal. Read the **measured** position (`rua state`) after each step.
- Straight-down approach reaches only about x ≤ 280 mm at z 60 and z ≤ ~95 mm at x 240.

## Picking things up

- **A pencil lying flat can't be picked up from above**: the surface guard keeps the fingertips too high, and the
  moving jaw pushes the pencil sideways. Hand objects to the gripper instead (open → human places → close).
- A pencil held **across** the fingers can't be turned to point down near the paper with this 5-joint
  wrist (best is about 25–35° above the paper, and the fingers hit first). Hold pens **along** the fingers,
  tip down, about 30–40 mm sticking out below the fingertips.
- The soft fingers alone let a pen slide up under writing pressure. **Tie or tape it** (string works).

## Drawing with a marker

- Pose: `{"approach": "down", "jaw_yaw_degrees": 90}`.
- **Pen-down height must be re-found whenever the pen is re-gripped.** The method that works: the user
  watches and I lower 1 mm per message until they say "touching". Automatic contact detection
  failed: the pen slides and the fingers flex instead of the arm stopping.
- Last calibration (marker tied in, 2026-12-20): touch at **commanded z 74.3 mm** (measured ~71.0–71.5)
  at x 222. Writing uses **73.6** (0.7 mm lower) so stroke starts aren't faint. Pen-up 80.
- Lessons in `write_real.py`:
  - `--direct`: each straight segment is one smooth move (less wobble than a point every 3 mm);
    curves use a point every 6 mm.
  - Pen-down and pen-up go **straight down and up** through 4 points, otherwise the lift drags a tail.
  - Stroke starts are where ink goes missing. The O starts at the bottom (nearest the robot) and
    runs 40° past its start so it closes.
  - Far side of letters (larger x) contacts more weakly than the near side.

```sh
cd ~/rua
uv run --locked python ~/rua-sim/write_real.py HELLO --down 73.6 --up 80 --height 20 --center 200 -10 --direct --dry-run
uv run --locked python ~/rua-sim/write_real.py HELLO --down 73.6 --up 80 --height 20 --center 200 -10 --direct
# redo only some strokes:  --only 4 5 8
```

## Phone as a side camera

`rua camera invite phone_side --raw` returns a private link and QR code that expire after 1 hour. Keep them
out of shared logs and chats, and never commit them (`cloud-obs/` is git-ignored). Open the link on
the phone and tap **Start streaming**; check with `rua camera list`. Phone photos arrive rotated: rotate
90° to make the table horizontal. Place it low, side-on to the pen tip, and steady. The stream drops if the
phone locks.

## Safety

- People reach in during runs. Check a fresh camera frame for hands before every motion; the
  user has the final say ("hands clear").
- Use slow joint speeds (5–10 deg/s) near the paper. `rua stop host3-robot2-arm1` halts and holds.

## Local simulator (no hardware)

The repo's `examples/mujoco_sim/server.json` is out of date: the server rejects it. A working
config is in `server.json` and `configuration/controllers/main.json` here.

```sh
cd ~/rua
target/debug/hebbian-rua-server serve --local-only-no-remote-cameras --profile-directory robots \
  --config ~/rua-sim/server.json --configuration-directory ~/rua-sim/configuration \
  --work-directory /tmp/hebbian-server --simulator-connect-seconds 120
uv run --locked python examples/mujoco_sim/run.py --socket-directory /tmp/hebbian-server
uv run --locked python ~/rua-sim/draw.py --text HELLO --height-mm 30   # simulated writing + plot
```

Simulation reported ~1 mm tracking error, which hides everything listed under "Measured accuracy" above.
