"""Exercise the real RUA Python job wrapper with a fake native transport."""

import unittest
from importlib.util import find_spec
from unittest.mock import AsyncMock, Mock

from live_timing import Beat, TimingFilter, compose


class Composition(unittest.TestCase):
    def test_private_rhythm(self):
        alice = Mock()
        alice.ask.return_value = {"beats": [[0.25, 0.5]]}
        self.assertEqual(
            compose(alice, max_hold=1, fps=10, secret="private"), (Beat(0.25, 0.5),)
        )
        compose(alice, max_hold=1, fps=10, light="OFF")
        self.assertNotIn("private", alice.ask.call_args.args[0])
        for hold in (0, -1, True, 1.1, float("nan")):
            alice.ask.return_value = {"beats": [[0.25, hold]]}
            with self.assertRaises(ValueError):
                compose(alice, max_hold=1, fps=10, secret="private")


@unittest.skipUnless(find_spec("hebbian_rua"), "requires RUA extra")
class Stream(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from hebbian_rua.client.rua_client import InteractiveJob, LivePose

        self.native = AsyncMock()
        self.job = InteractiveJob(None, "offline", self.native)
        self.target = LivePose(position=[0.15, 0.0, 0.15])
        self.filter = TimingFilter(
            [Beat(0.15, 0.5)], max_hold=0.5, freshness=0.2, clock=lambda: self.now
        )

    async def send(self, t, rev=1, target=None, eligible=True, moving=True):
        self.now = t
        return await self.filter.update(
            self.job,
            target or self.target,
            revision=rev,
            observed_at=t,
            moving=moving,
            allow_hold=eligible,
        )

    async def test_confirmed_hold_and_no_replay(self):
        async def brake():
            self.now += 0.1

        self.native.hold.side_effect = brake
        self.assertTrue(await self.send(0))
        self.assertTrue(await self.send(0.1))
        self.assertFalse(await self.send(0.2))
        self.assertFalse(await self.send(0.75))
        self.native.hold.assert_awaited_once()
        self.assertEqual(self.native.update.await_count, 2)
        self.assertTrue(await self.send(0.81))
        self.assertFalse(self.filter.remaining)
        self.native.update.assert_awaited_with(self.target.model_dump(mode="json"))

    async def test_correction_preempts_hold(self):
        for t in (0, 0.1, 0.2):
            await self.send(t)
        corrected = self.target.model_copy(update={"position": [0.14, 0.0, 0.15]})
        self.assertTrue(await self.send(0.25, 2, corrected))
        self.native.update.assert_awaited_with(corrected.model_dump(mode="json"))
        with self.assertRaises(ValueError):
            await self.send(0.3, 1)
        self.assertEqual(self.native.update.await_count, 3)

    async def test_gaps_and_variable_actions(self):
        await self.send(0)
        await self.send(0.1)
        await self.send(2)
        await self.send(2.1, moving=False)
        await self.send(2.2, eligible=False)
        await self.send(3, 2)
        self.native.hold.assert_not_awaited()
        self.assertFalse(await self.send(3.1, 2))

    async def test_stale_and_failure(self):
        self.now = 1
        with self.assertRaises(ValueError):
            await self.filter.update(self.job, self.target, revision=0, observed_at=0)
        self.native.update.assert_not_awaited()
        await self.send(1)
        await self.send(1.1)
        self.native.hold.side_effect = RuntimeError("hold unconfirmed")
        with self.assertRaises(RuntimeError):
            await self.send(1.2)
        with self.assertRaises(RuntimeError):
            await self.send(1.3)
        self.assertEqual(self.native.update.await_count, 2)
