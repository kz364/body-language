"""Photo of a person -> caricature drawn by the arm.

  1. Take a photo (a RUA camera, or --photo FILE).
  2. At the same time, in two threads:
       a. cloud: the OpenAI image API turns the photo into a line caricature, which is traced into pen strokes;
       b. arm:   solid frame ticks use the measured 20 degree profile.
     The marks frame a fixed 2:3 portrait box, so the arm can mark it before the picture exists.
  3. Draw the caricature inside the frame.

  python caricature_flow.py --paper 150                     # sheet's near edge 150 mm from the base
  python caricature_flow.py --paper 150 --photo face.jpg    # use an existing photo
  python caricature_flow.py --paper 150 --dry-run           # photo + caricature + layout picture; the arm does not move
  python caricature_flow.py --paper 150 --image drawing.png # skip the cloud: trace an existing line drawing

Needs OPENAI_API_KEY (environment or a .env file here or in the repo root), numpy, Pillow, openai, and what
draw_strokes.py needs: a connected, enabled arm holding the calibrated marker, and a wrist camera.
The photo is sent to OpenAI. Results go to cloud-obs/flow_<time>/ (git-ignored).
"""
import argparse, base64, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image
import vectorize

HERE = Path(__file__).parent
R = os.environ.get("RUA_CLI", str(Path.home() / "rua/target/debug/rua"))
ARM = os.environ.get("RUA_ARM", "host3-robot2-arm1")
BOX = (0.15, 0.10)                 # the picture box at file scale, metres: 2:3 portrait, same shape as the image
SIZE = "1024x1536"
PROMPT = ("Redraw the person in this photo as a very simple, friendly cartoon caricature, in the style of a quick "
          "one-minute doodle with a thin black marker. Show only the head, neck and the top of the collar, centred, "
          "with plenty of white space; no hands, no arms, no props. Thin black lines of even thickness on a pure "
          "white background. Make it as simple as it can be while still looking like the person: about 8 to 12 long, "
          "smooth, rounded, flowing strokes in total: big simple shapes (a rounded "
          "head, big round ears, one simple open curve for the nose, one curved line for the smile, two small dots "
          "for the eyes, each eyebrow one thin single curve) and loose, open outlines that do not quite close. Hair and beard "
          "are a few large soft scallops, never many small bumps. Every line is a gentle curve: NO sharp corners, no "
          "angular or pointed shapes, no zigzags, no jagged or wiggly edges; round off every corner, and where two "
          "lines would meet at a point leave a small gap instead. Keep only what makes the person recognisable and "
          "exaggerate it a little. Nothing is drawn thick or bold and nothing is filled in: no thick eyebrows, no "
          "filled circles, no blobs; the only dots are the two tiny eyes. No wrinkles, no small details, no shading, "
          "no hatching, no grey, no colour, no text, no border, no background objects.")
LINES_PROMPT = ("This is a line caricature. Convert it into pen strokes for a pen plotter. Return ONLY JSON: "
                '{"strokes": [[[x, y], ...], ...]} with x from 0 (left) to 1000 (right) and y from 0 (top) to 1500 (bottom), '
                "matching the image. Follow the drawn lines closely. Use as few strokes as you can, at most %d: join lines "
                "that meet into one long continuous stroke and leave out tiny details. Each stroke is a polyline with a "
                "point every 15 to 30 units (closer on tight curves). Keep every stroke a smooth curve: where the drawing turns "
                "sharply, either round the turn off or end the stroke there and start a new one. Keep the face recognisable. "
                "Trace each drawn line ONCE, along its centre: never go round the outline of a thick line, and never draw "
                "a small circle or scribble to fill something in. A dot (an eye) is one stroke of two points 10 units apart. "
                "No commentary.")

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
g = ap.add_mutually_exclusive_group(required=True)
g.add_argument("--paper", type=float, metavar="NEAR_X", help="near edge of the A4 sheet, mm from the base; the picture is fitted to the sheet and the reach")
g.add_argument("--area", type=float, nargs=2, metavar=("X0", "X1"), help="x range of the picture on paper, mm")
ap.add_argument("--camera", default="front", help="RUA camera that photographs the person (see `rua camera list`)")
ap.add_argument("--photo", help="use this photo instead of taking one")
ap.add_argument("--rotate-photo", type=int, default=0, choices=(0, 90, 180, 270), help="turn the photo anticlockwise before sending it")
ap.add_argument("--image", help="skip the cloud: trace this line drawing instead")
ap.add_argument("--model", default=os.environ.get("CARICATURE_IMAGE_MODEL", "gpt-image-2"), help="OpenAI image model")
ap.add_argument("--style", default="", help="extra instructions added to the caricature prompt")
ap.add_argument("--lines", choices=("openai", "trace"), default="openai",
                help="who turns the caricature into pen strokes: an OpenAI model, or local tracing (also the fallback)")
ap.add_argument("--lines-model", default=os.environ.get("CARICATURE_LINES_MODEL", "gpt-6.3-astra"))
ap.add_argument("--max-strokes", type=int, default=20, help="fewer strokes draw faster and cleaner")
ap.add_argument("--profile", choices=("portrait20", "upright"), default="portrait20")
ap.add_argument("--cal", nargs="+", help="X,Y,Ztouch for each mark: skip measuring and use these touch heights")
ap.add_argument("--guess", nargs="+", help="X,Y,Z rough touch heights to start the fading marks from (passed to draw_strokes.py)")
ap.add_argument("--no-ticks", action="store_true", help="do not redraw the marks solid")
ap.add_argument("--press", type=float, help="how far below first touch to draw, mm")
ap.add_argument("--min-z", type=float, help="lowest height the pen may be sent to (passed to draw_strokes.py)")
ap.add_argument("--message", help="hide this text in the timing of the pen strokes (letters, digits, spaces; see timing_code.py)")
ap.add_argument("--hands-clear", action="store_true", help="you have checked the cameras and nobody is near the arm: do not ask")
ap.add_argument("--yes", action="store_true", help="accept the measured touch heights without asking")
ap.add_argument("--dry-run", action="store_true", help="make the caricature and the layout picture; the arm does not move")
a = ap.parse_args()
import timing_code
a.message = timing_code.message_or_default(a.message)
if a.profile == "portrait20":
    import portrait_calibration as pc
    if a.cal or a.guess or a.press not in (None, 0) or (a.min_z is not None and not a.min_z <= 73.3):
        ap.error("first-touch options require --profile upright")
    pc.load(ARM)
elif a.press is None:
    a.press = 0.8

try:
    from dotenv import load_dotenv
    for env in (HERE / ".env", HERE.parent / ".env"): load_dotenv(env)
except ImportError:
    pass
if not a.image and not os.environ.get("OPENAI_API_KEY"):
    sys.exit("No OpenAI key: set OPENAI_API_KEY, or put OPENAI_API_KEY=... in a .env file next to this script. Nothing was done.")
if a.message:
    import timing_code
    try: timing_code.symbols(a.message)
    except ValueError as e: sys.exit(f"hidden message: {e}. Nothing was done.")
OUT = HERE / "cloud-obs" / time.strftime("flow_%Y%m%d_%H%M%S"); OUT.mkdir(parents=True, exist_ok=True)
T0 = time.time(); LOCK = threading.Lock()
def say(who, msg):
    with LOCK: print(f"[{time.time() - T0:6.1f}s] {who:5s} {msg}", flush=True)

layout = (["--paper", str(a.paper)] if a.paper is not None else ["--area", *map(str, a.area)]) + ["--box", str(BOX[0]), str(BOX[1])]
layout += ["--profile", a.profile]
if a.min_z is not None: layout += ["--min-z", str(a.min_z)]
def draw_strokes(strokes_file, who, *mode):
    """Run draw_strokes.py, echo what it prints, return the lines."""
    p = subprocess.Popen([sys.executable, str(HERE / "draw_strokes.py"), str(strokes_file), *layout, *mode],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines = []
    for ln in p.stdout:
        lines.append(ln.rstrip()); say(who, ln.rstrip())
    if p.wait() != 0: raise RuntimeError(f"draw_strokes.py {mode[0]} failed: {lines[-1] if lines else 'no output'}")
    return lines

# ---- 1. photo
def take_photo():
    if a.photo: im = Image.open(a.photo)
    else:
        d = OUT / "camera"
        r = subprocess.run([R, "observation", "--camera", a.camera, "--output", str(d)], capture_output=True, text=True)
        if r.returncode != 0 or not (d / "000.jpg").exists(): sys.exit(f"no photo from camera {a.camera!r}: {(r.stdout + r.stderr)[-200:]}")
        im = Image.open(d / "000.jpg")
    im = im.convert("RGB")
    if a.rotate_photo: im = im.rotate(a.rotate_photo, expand=True)
    im.thumbnail((1536, 1536)); im.save(OUT / "photo.jpg", quality=92)
    return OUT / "photo.jpg"

def dot(st, small=0.005, dash=0.0019):
    """A tiny blob (under about 4 mm across when drawn) becomes a single short touch of the pen: the arm cannot
    draw small circles or fill things in."""
    xs, ys = [p[0] for p in st], [p[1] for p in st]
    if max(xs) - min(xs) > small or max(ys) - min(ys) > small: return st
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    return [[cx, cy - dash / 2], [cx, cy + dash / 2]]

def smooth(st, rounds=2):
    """Round off the corners of a stroke (Chaikin corner cutting); the ends stay where they are."""
    for _ in range(rounds):
        if len(st) < 3: break
        out = [st[0]]
        for p, q in zip(st, st[1:]):
            out += [[0.75 * p[0] + 0.25 * q[0], 0.75 * p[1] + 0.25 * q[1]], [0.25 * p[0] + 0.75 * q[0], 0.25 * p[1] + 0.75 * q[1]]]
        st = out + [st[-1]]
    return [[round(x, 5), round(y, 5)] for x, y in st]

def used(what, model, res):
    """Print the tokens a call used, so its cost can be worked out from the price list."""
    u = getattr(res, "usage", None)
    if u is None: return
    get = lambda k: getattr(u, k, None)
    say("cloud", f"usage, {what} ({model}): {get('input_tokens')} tokens in, {get('output_tokens')} tokens out, {get('total_tokens')} total")

def lines_from_openai(im):
    """Ask an OpenAI model for the pen strokes of the caricature. Returns strokes in file coordinates (metres)."""
    import io, math
    from openai import OpenAI
    buf = io.BytesIO(); im.convert("RGB").resize((1000, 1500)).save(buf, "PNG")
    say("cloud", f"asking {a.lines_model} for at most {a.max_strokes} pen strokes")
    res = OpenAI(timeout=400).responses.create(model=a.lines_model, input=[{"role": "user", "content": [
        {"type": "input_text", "text": LINES_PROMPT % a.max_strokes},
        {"type": "input_image", "image_url": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()}]}])
    used("lines", a.lines_model, res)
    raw = json.loads(re.search(r"\{.*\}", res.output_text, re.S).group(0))["strokes"]
    strokes = []
    for st in raw:
        pts = [(min(1000.0, max(0.0, float(x))), min(1500.0, max(0.0, float(y)))) for x, y in st]
        if len(pts) >= 2: strokes.append([[round((1500 - y) / 1500 * BOX[0], 5), round((500 - x) / 1000 * BOX[1], 5)] for x, y in pts])
    length = lambda st: sum(math.dist(p, q) for p, q in zip(st, st[1:]))
    strokes = [st for st in strokes if length(st) >= 0.0005]         # keep dots (the eyes); only empty strokes go
    if not strokes: raise ValueError("no usable strokes in the answer")
    if len(strokes) > a.max_strokes:                                # keep the longest, in the order given
        keep = set(sorted(range(len(strokes)), key=lambda i: -length(strokes[i]))[:a.max_strokes])
        strokes = [st for i, st in enumerate(strokes) if i in keep]
    return strokes

# ---- 2a. cloud: photo -> line caricature -> strokes
def generate(photo):
    if a.image: src = Path(a.image); say("cloud", f"tracing {src} (no cloud call)")
    else:
        from openai import OpenAI
        say("cloud", f"asking {a.model} for a caricature")
        with open(photo, "rb") as f:
            res = OpenAI(timeout=300).images.edit(model=a.model, image=f, prompt=(PROMPT + " " + a.style).strip(), size=SIZE)
        src = OUT / "caricature.png"; src.write_bytes(base64.b64decode(res.data[0].b64_json))
        say("cloud", f"caricature saved: {src}"); used("image", a.model, res)
    im = Image.open(src)
    if abs(im.width / im.height - BOX[1] / BOX[0]) > 0.02:          # any other shape: centre it on a 2:3 white page
        h = max(im.height, round(im.width * BOX[0] / BOX[1])); w = round(h * BOX[1] / BOX[0])
        page = Image.new("RGB", (w, h), "white"); page.paste(im.convert("RGB"), ((w - im.width) // 2, (h - im.height) // 2)); im = page
    strokes = None
    if a.lines == "openai" and os.environ.get("OPENAI_API_KEY"):
        try: strokes = lines_from_openai(im)
        except Exception as e: say("cloud", f"OpenAI lines failed ({str(e)[:120]}): tracing locally instead")
    if strokes is None: strokes, _ = vectorize.vectorize(im, BOX[0], max_strokes=a.max_strokes)
    strokes = [smooth(dot(st)) for st in strokes]                        # the servos handle rounded turns far better than corners
    out = OUT / "caricature.json"; out.write_text(json.dumps(strokes))
    vectorize.preview(strokes, BOX, OUT / "strokes.png")
    say("cloud", f"{len(strokes)} strokes ready: {out} (picture of them: {OUT / 'strokes.png'})")
    return out

# ---- 2b. arm: find the paper height on the frame
MARK = re.compile(r"^(\S+)\s+at \((-?\d+),(-?\d+)\): from [\d.]+ to [\d.]+, ink [\d.]+ mm -> touch at about ([\d.]+)\s*(.*)$")
def calibrate():
    frame = OUT / "frame.json"; frame.write_text(json.dumps([[[0, 0], [BOX[0], 0]]]))   # placeholder: only the box matters
    if a.profile == "portrait20":
        say("arm", "using measured portrait20 writing heights with no extra pressure")
        if not a.no_ticks: draw_strokes(frame, "arm", "ticks")
        return []
    if a.cal: cal = list(a.cal); say("arm", "using the touch heights given with --cal")
    else:
        found, redo, shift = {}, None, 0.0
        for attempt in range(3):
            lines = draw_strokes(frame, "arm", "marks", *(["--guess", *a.guess] if a.guess else []),
                                 *(["--only", *redo, "--shift", str(shift)] if redo else []))
            for m in filter(None, map(MARK.match, lines)): found[m[1]] = (m[2], m[3], float(m[4]), m[5])
            redo = [n for n, v in found.items() if v[3].startswith("NO INK")]
            if not redo: break
            shift -= 1.6; say("arm", f"no ink at {redo}: trying those {-shift:.1f} mm lower")
        if redo: raise RuntimeError(f"still no ink at {redo}. Check the marker and the paper, then give --cal by hand")
        for n, v in found.items():
            if v[3]: raise RuntimeError(f"uncertain upright mark {n}: {v[3]}")
        cal = [f"{x},{y},{z}" for x, y, z, _ in found.values()]
        say("arm", f"touch heights: {' '.join(cal)}")
        say("arm", f"CHECK the photos: {HERE / 'cloud-obs' / 'draw_frame' / 'marks.jpg'} (ink starts where the pen met the paper)")
    if not a.no_ticks: draw_strokes(frame, "arm", "ticks", "--cal", *cal, "--press", "0.5")
    return cal

def arm_ready():
    r = subprocess.run([R, "state"], capture_output=True, text=True)
    mode = re.search(r'"mode":"([a-z_]+)"', r.stdout)
    return mode.group(1) if mode else "unreachable"

# ---- run
photo = take_photo(); say("photo", f"saved: {photo}")
if a.dry_run:
    with ThreadPoolExecutor(2) as ex:
        fg = ex.submit(generate, photo)
        frame = OUT / "frame.json"; frame.write_text(json.dumps([[[0, 0], [BOX[0], 0]]]))
        fc = ex.submit(draw_strokes, frame, "arm", "preview")
        strokes, _ = fg.result(), fc.result()
    draw_strokes(strokes, "draw", "preview", *(["--message", a.message] if a.message else []))
    say("done", "dry run: nothing moved"); sys.exit(0)

mode = arm_ready()
if mode != "holding": sys.exit(f"the arm is {mode}, not holding: run `rua connect` and `rua enable {ARM}` first")
if not a.hands_clear and input("Look at the cameras. Is everyone clear of the arm, marker in the gripper, fresh paper down? Type yes: ").strip().lower() != "yes":
    sys.exit("stopped: nothing moved")
with ThreadPoolExecutor(2) as ex:                                   # the two halves of step 2 run together
    fg, fc = ex.submit(generate, photo), ex.submit(calibrate)
    errors = []
    for name, f in (("calibration", fc), ("caricature", fg)):
        try: f.result()
        except Exception as e: errors.append(f"{name}: {e}")
if errors: sys.exit("stopped before drawing. " + "; ".join(errors))
strokes, cal = fg.result(), fc.result()
if a.profile == "portrait20" and not a.yes and sys.stdin.isatty():
    if input("Check the sheet for skips or snags. Type yes to draw: ").strip().lower() != "yes":
        sys.exit("stopped before drawing")
elif not a.cal and not a.yes and sys.stdin.isatty():
    typed = input("Touch heights look right in marks.jpg? Enter to draw, or type corrected X,Y,Z values, or no to stop: ").strip()
    if typed.lower() == "no": sys.exit(f"stopped. To draw later: python draw_strokes.py {strokes} {' '.join(layout)} draw --cal {' '.join(cal)}")
    if typed: cal = typed.split()
say("draw", "starting the picture")
options = ["--cal", *cal, "--press", str(a.press)] if cal else []
draw_strokes(strokes, "draw", "draw", *options, "--message", a.message)
say("done", f"everything is in {OUT}")
