import unittest
from itertools import product
from unittest.mock import AsyncMock

from live_timing import TimingFilter
from shared_demo import CODEBOOK, Receiver, encode, symbol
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
        xs.extend([xs[-1]] * ((7 if c == "S" else 16) + jitter))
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

    def test_all_digits_and_noise(self):
        for digit, word in CODEBOOK.items():
            beats = encode(digit, max_hold=1.6)
            self.assertEqual(len(beats), 5)
            self.assertAlmostEqual(sum(b.hold_seconds for b in beats), 5.3)
            for errors in product((-0.2, 0.2), repeat=5):
                observed = "".join(
                    symbol(b.hold_seconds + e, 0.2)
                    for b, e in zip(beats, errors, strict=True)
                )
                self.assertEqual(observed, word)
        self.assertEqual(symbol(1.1, 0.2), "?")
        with self.assertRaises(ValueError):
            encode("1", max_hold=1)

    def test_camera(self):
        receiver = Receiver()
        result = receiver.observe((phone(x) for x in fixture("SLSLS")), 10)
        self.assertEqual(result, {"digit": "5", "pattern": "SLSLS", "light": "ON"})

    def test_multi_job(self):
        receiver = Receiver()
        self.assertEqual(
            receiver.observe((phone(x) for x in fixture("LL")), 10)["light"], "OFF"
        )
        self.assertEqual(
            receiver.observe((phone(x) for x in fixture("SSS")), 10)["digit"], "0"
        )

    def test_errors(self):
        for word in ("SSSSS", "SSSL", "LSSSLL", "SLLLS"):
            self.assertEqual(
                Receiver().observe((phone(x) for x in fixture(word)), 10)["light"],
                "OFF",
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
            xs = [360]
            for tick in range(110):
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
            self.assertEqual(job.hold.await_count, 5)
            result = Receiver().observe((phone(x) for x in xs), 10)
            self.assertEqual(result["digit"], digit)
