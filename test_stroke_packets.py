"""No hardware. Exercise packet framing with measured and generated pause durations."""
import itertools
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).parent
with patch.object(sys, "path", [str(ROOT / "rua-sim"), *sys.path]):
    import stroke_packets as sp
    from phone_frame_replay import trains


def flip(word, *positions):
    return "".join(("L" if c == "S" else "S") if i in positions else c
                   for i,c in enumerate(word))


def camera(word):
    """A single visible stroke between lifts at 10 fps with 8 pixels per move."""
    samples = [(780, 410)] * 4 + [(780, 380)] * 6
    x = 780
    for c in word + "S":
        samples.extend([(x-4, 380), (x-8, 380)])
        x -= 8
        samples.extend([(x, 380)] * (9 if c == "S" else 18))
    samples.extend([(x, 410)] * 4)
    return np.array([(i/10, x, z, 10) for i,(x,z) in enumerate(samples)])


class Packets(unittest.TestCase):
    def test_every_single_bit_and_double_error(self):
        for word in sp.packets("IS THIS AGI"):
            for i in range(sp.WIDTH):
                self.assertEqual(sp.decode(flip(word, i)), sp.decode(word))
            for i,j in itertools.combinations(range(sp.WIDTH), 2):
                self.assertIsNone(sp.decode(flip(word, i, j)))

    def test_loss_and_retry(self):
        text = "IS THIS AGI"
        words = sp.packets(text)
        for missing in range(len(text)):
            receiver = sp.Receiver()
            for i,word in enumerate(words):
                if i == missing:
                    receiver.feed(word[:7])
                    receiver.feed(word + "L")
                    continue
                receiver.feed(word)
                receiver.feed(word)
            result = receiver.read()
            self.assertTrue(result["complete"])
            self.assertEqual(result["text"], text)
            self.assertEqual(result["recovered"], missing)

    def test_interrupted_and_conflicting(self):
        data = sp.packets("AB5")
        receiver = sp.Receiver()
        receiver.feed(data[0][:8] + "?" + data[0][9:])
        receiver.feed(data[1][1:])
        receiver.feed(data[2])
        receiver.feed(data[3])
        self.assertFalse(receiver.read()["complete"])
        receiver.feed(data[4])
        self.assertEqual(receiver.read()["text"], "??5")
        self.assertFalse(receiver.read()["complete"])
        receiver.feed(data[0])
        self.assertTrue(receiver.read()["complete"])
        receiver.feed(sp.packets("Z")[0])
        self.assertFalse(receiver.read()["complete"])

    def test_visual_boundaries(self):
        words = sp.packets("HI")
        receiver = sp.Receiver()
        for i,word in enumerate(words):
            samples = camera(word)
            if i == 0:
                # A recording gap through the stroke, with a complete retry later absent.
                samples = np.delete(samples, np.arange(65, 85), axis=0)
            for train in trains(samples, require_lifts=True):
                receiver.feed("".join(e[3] for e in train))
        self.assertTrue(receiver.read()["complete"])
        self.assertEqual(receiver.read()["text"], "HI")
        self.assertEqual(receiver.read()["recovered"], 0)
        self.assertFalse(list(trains(camera(words[1])[10:], require_lifts=True)))

    def test_recorded_error_pattern(self):
        timing = json.loads((ROOT/"run/logo/timing.json").read_text())
        changes = [i for i,(p,c) in enumerate(zip(timing["phone"], timing["controller"]))
                   if p[3] != c[3]]
        self.assertEqual(changes, [10])
        # Fault injection only. Original recording used the legacy alphabet.
        receiver = sp.Receiver()
        for i,word in enumerate(sp.packets("IS THIS AGI")):
            receiver.feed(flip(word, *changes) if i == 0 else word)
        self.assertEqual(receiver.read()["corrected"], 1)
        self.assertTrue(receiver.read()["complete"])

    def test_checkpoint_and_limits(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"tx.json"
            a = sp.Transmission(p, "Hi")
            a.save(0)
            a.save(1)
            self.assertEqual(sp.Transmission(p, "HI").sent, 1)
            with self.assertRaises(ValueError):
                sp.Transmission(p, "HO")
            with self.assertRaises(ValueError):
                a.save(3)
        for bad in ("", "?", "A"*15):
            with self.assertRaises(ValueError):
                sp.packets(bad)
        self.assertIsNone(sp.carrier([(225, 30), (225, -30)]))
        self.assertIsNone(sp.carrier([(225, 32), (226, -32)]))
        self.assertEqual(len(sp.carrier([(225, 32), (225, -32)])), 17)
