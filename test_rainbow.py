import unittest
from planned_holds import batches
from rainbow import plan
from shared_demo import read_text


class Rainbow(unittest.TestCase):
    def test_hello(self):
        args = (187, 0, [38, 33, 28, 23, 18], 82, 69.6)
        commands = plan(*args, "hello")
        self.assertEqual([c["move"] for c in commands], [c["move"] for c in plan(*args)])
        jobs = batches(commands, start_mm=[165, 0, 82], max_hold=1.2)
        self.assertEqual(len(jobs), 36)
        self.assertEqual(read_text("".join({.3:"S", 1.2:"L"}[h] for _, h in jobs if h)), "HELLO")
        for i in range(5):
            self.assertEqual(sum(c["hold_after"] > 0 for c in commands[i*11:i*11+11]), 7)


class Replay(unittest.TestCase):
    def test_outlier_requires_review_even_with_valid_parity(self):
        from phone_replay import report
        normal = [.9] * 5 + [1.8, 1.8]
        self.assertEqual(report(normal)["text"], "A")
        normal[-1] = 2.7
        self.assertEqual(report(normal)["review_symbols"], [7])
        self.assertIsNone(report(normal)["text"])
        self.assertIsNone(report(normal[:-1])["text"])
