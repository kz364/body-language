"""The hidden-message timing code, and a live decoder that reads it back from the arm's motion.

The code is the one in shared_demo.py at the repo root (keep the two in step): each character is seven
pauses in the pen's motion, short (0.3 s) or long (1.2 s). The first six are the character's number in
binary, short = 0 and long = 1 (A-Z are 1-26, space 27, digits 28-37); the seventh makes the number of
long pauses even. Drawing messages end with the reserved code 40 (LSLSSSS).

Decoder reads the pauses back from the arm's measured tool position (polled with `rua state`). It is not
told the message. This is not the phone-video receiver in shared_demo.py: that one sees only the camera.
"""
import json, math, os, subprocess, time
from pathlib import Path
from string import ascii_uppercase, digits

SHORT, LONG, WIDTH = 0.3, 1.2, 7
ALPHABET = ascii_uppercase + " " + digits
def pattern(index):
    return (f"{index:06b}" + str(index.bit_count() % 2)).translate(str.maketrans("01", "SL"))
CODEBOOK = {c: pattern(i) for i, c in enumerate(ALPHABET, 1)}
BY_PATTERN = {w: c for c, w in CODEBOOK.items()}

STOP = pattern(40)  # reserved even-parity code outside the alphabet
DEFAULT_MESSAGE = "HI"


def message_or_default(message):
    return message if message and message.strip() else DEFAULT_MESSAGE


def symbols(message):
    """The message as a string of S and L."""
    bad = [c for c in message.upper() if c not in CODEBOOK]
    if not message or bad: raise ValueError(f"only letters, digits and spaces can be sent (not {bad[:3]})")
    return "".join(CODEBOOK[c] for c in message.upper()) + STOP

class Decoder:
    """Feed it (time, x, y, z) samples in mm; it finds the pauses and turns them into letters.

    A pause counts when the pen is down and it was moving in roughly the same direction before and after.
    `settling` is the extra stillness every pause gets from the robot (the time to stop, and to start the
    next job); it is subtracted before a pause is called short or long. Left as None it is worked out from
    the shortest pause seen, which is a short one: every character contains at least one.
    """
    def __init__(self, settling=None, still_mm_s=2.5, pen_band_mm=6.0, min_gap=0.2, min_pause=0.55):
        self.settling, self.still, self.band, self.min_gap, self.min_pause = settling, still_mm_s, pen_band_mm, min_gap, min_pause
        self.finished = None
        self.s, self.pauses, self.z_low, self.start = [], [], None, None
    def feed(self, t, x, y, z):
        if self.s and t - self.s[-1][0] < self.min_gap: return           # closer samples only add jitter
        self.s.append((t, x, y, z))
        if len(self.s) < 2: return
        (t0, x0, y0, z0), i = self.s[-2], len(self.s) - 1
        moving = math.dist((x0, y0, z0), (x, y, z)) / (t - t0) > self.still
        if moving and abs(z - z0) < 0.5 * math.hypot(x - x0, y - y0):       # paper height = lowest level it travels along
            self.z_low = min(z, z0) if self.z_low is None else min(self.z_low, z, z0)
        if not moving and self.start is None: self.start = i - 1          # stillness began at the previous sample
        elif moving and self.start is not None:
            self.pauses.append({"i": self.start, "j": i - 1, "seconds": self.s[i - 1][0] - self.s[self.start][0] + (t - t0) / 2}); self.start = None
    def _interior(self, p):
        """Pen down, and travelling the same way for about 0.6 s on both sides of the pause."""
        s, i, j = self.s, p["i"], p["j"]
        if self.z_low is None or s[i][3] > self.z_low + self.band: return False
        def reach(k, sign):
            m = k
            while 0 <= m + sign < len(s) and abs(s[m][0] - s[k][0]) < 0.45: m += sign
            return m
        a, d = reach(i, -1), reach(j, 1)
        if abs(s[d][0] - s[j][0]) < 0.3: return None                    # not enough after it yet
        if abs(s[a][0] - s[i][0]) < 0.3: return False
        u, v = (s[i][1] - s[a][1], s[i][2] - s[a][2]), (s[d][1] - s[j][1], s[d][2] - s[j][2])
        nu, nv = math.hypot(*u), math.hypot(*v)
        flat = abs(s[i][3] - s[a][3]) < 1.5 and abs(s[d][3] - s[j][3]) < 1.5
        return flat and min(nu, nv) > 2.0 and u[0] * v[0] + u[1] * v[1] >= 0.9 * nu * nv
    def read(self):
        """{'pattern': 'SSL..', 'text': letters so far ('?' = a group that is not a character), 'partial': pauses of the next letter}"""
        if self.finished is not None: return self.finished.copy()
        good = []
        for p in self.pauses:
            ok = self._interior(p)
            if ok is None: break
            if ok and p["seconds"] >= self.min_pause: good.append(p["seconds"])      # briefer stops are the arm's own
        settling = self.settling if self.settling is not None else (min(good) - SHORT if good else 0.0)
        word = ""
        for sec in good:
            d = sec - settling
            if d < SHORT - 0.35: continue                                      # too brief to be a symbol
            word += "S" if d < (SHORT + LONG) / 2 else "L" if d < LONG + 1.5 else "?"
        for k in range(0, len(word), WIDTH):
            if word[k:k + WIDTH] == STOP:
                self.finished = {"pattern": word[:k + WIDTH], "text": "".join(
                    BY_PATTERN.get(word[j:j + WIDTH], "?") for j in range(0, k, WIDTH)),
                    "partial": "", "ended": True}
                return self.finished.copy()
        full = len(word) // WIDTH * WIDTH
        text = "".join(BY_PATTERN.get(word[k:k + WIDTH], "?") for k in range(0, full, WIDTH))
        return {"pattern": word, "text": text, "partial": word[full:], "ended": False}

def watch(decoder, stop, every=0.05):
    """Poll the arm's tool position into the decoder until stop() is true."""
    R = os.environ.get("RUA_CLI", str(Path.home() / "rua/target/debug/rua"))
    while not stop():
        t0 = time.monotonic()
        try:
            arm = json.loads(subprocess.run([R, "state", "--raw"], capture_output=True, text=True, timeout=5).stdout)["arms"][0]
            x, y, z = (v * 1000 for v in arm["tool"]["position"])
            decoder.feed((t0 + time.monotonic()) / 2, x, y, z)
        except Exception: pass
        time.sleep(every)
