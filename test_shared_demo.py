import unittest
from itertools import product
from unittest.mock import AsyncMock

from live_timing import TimingFilter
from shared_demo import CODEBOOK, Receiver, encode, read_text, symbol
from test_rolling import phone


def fixture(word, jitter=0):
    # Two moves in opposite directions separated by a natural 1.6 s gap.
    xs = [460]

    def travel(dx):
        for _ in range(6):
            xs.append(xs[-1] + dx)

    travel(6)
    for i, c in enumerate(word):
        if i == 2:
            xs.extend([xs[-1]] * 16)
            travel(-6)
        xs.extend([xs[-1]] * ((3 if c == "S" else 12) + jitter))
        travel(6 if i < 2 else -6)
    return xs


class Shared(unittest.TestCase):
    def test_phone_side_only(self):
        receiver = Receiver()
        with self.assertRaises(ValueError):
            receiver.observe([phone()], 10, source="wrist")
        with self.assertRaises(ValueError):
            receiver.observe([], 10, source="phone_side")
        self.assertEqual(receiver.motions, [])

    def test_all_characters_and_noise(self):
        for digit, word in CODEBOOK.items():
            beats = encode(digit, max_hold=1.2)
            self.assertEqual(len(beats), 7)
            for i in range(7):
                flipped = word[:i] + ("L" if word[i] == "S" else "S") + word[i + 1 :]
                self.assertIsNone(read_text(flipped))
            for errors in product((-0.2, 0.2), repeat=7):
                observed = "".join(
                    symbol(b.hold_seconds + e, 0.2)
                    for b, e in zip(beats, errors, strict=True)
                )
                self.assertEqual(observed, word)
        self.assertEqual(symbol(0.75, 0.2), "?")
        with self.assertRaises(ValueError):
            encode("1", max_hold=1)

    def test_conservative_hi(self):
        beats = encode("HI", max_hold=1.2)
        self.assertEqual([b.hold_seconds for b in beats].count(0.3), 10)
        self.assertEqual([b.hold_seconds for b in beats].count(1.2), 4)
        self.assertAlmostEqual(sum(b.hold_seconds for b in beats), 7.8)
        for extra_frames in (3, 4):
            receiver = Receiver(settling=0.35)
            for char in "HI":
                frames = (phone(x) for x in fixture(CODEBOOK[char], extra_frames))
                result = receiver.observe(frames, 10)
            self.assertEqual(result["text"], "HI")

    def test_camera(self):
        receiver = Receiver()
        result = receiver.observe((phone(x) for x in fixture("SSSSSLL")), 10)
        self.assertEqual(result, {"text": "A", "pattern": "SSSSSLL"})

    def test_multi_job(self):
        receiver = Receiver()
        self.assertEqual(
            receiver.observe((phone(x) for x in fixture("SSS")), 10)["text"], None
        )
        self.assertEqual(
            receiver.observe((phone(x) for x in fixture("SSLL")), 10)["text"], "A"
        )

    def test_sentence(self):
        beats = encode("Hi 5", max_hold=2)
        code = "".join("L" if b.hold_seconds == 1.2 else "S" for b in beats)
        self.assertEqual(read_text(code), "HI 5")
        receiver = Receiver()
        for i in range(0, len(code), 7):
            result = receiver.observe((phone(x) for x in fixture(code[i : i + 7])), 10)
        self.assertEqual(result["text"], "HI 5")
        for word in ("", "HI!", "ß"):
            with self.assertRaises(ValueError):
                encode(word, max_hold=2)

    def test_errors(self):
        for word in ("SSSSS", "SSSL", "LSSSLL", "SLLLS"):
            self.assertEqual(
                Receiver().observe((phone(x) for x in fixture(word)), 10)["text"],
                None,
            )


class Loop(unittest.IsolatedAsyncioTestCase):
    async def test_filter_to_receiver(self):
        for digit in CODEBOOK:
            job = AsyncMock()
            gate = TimingFilter(
                encode(digit, max_hold=2),
                max_hold=2,
                freshness=0.15,
                clock=lambda: self.now,
            )
            xs = [330]
            for tick in range(126):
                self.now = t = tick / 10
                sent = await gate.update(
                    job,
                    object(),
                    revision=0,
                    observed_at=t,
                    moving=True,
                    allow_hold=True,
                )
                xs.append(xs[-1] + (5 if sent else 0))
            self.assertEqual(job.hold.await_count, 7)
            result = Receiver().observe((phone(x) for x in xs), 10)
            self.assertEqual(result["text"], digit)
