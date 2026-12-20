import unittest
from unittest.mock import AsyncMock, patch

from planned_holds import play


def point(x):
    return {"position_mm": [x, 0, 70]}


def stroke():
    return [
        {"phase": phase, "move": {"goal": point(i)}, "hold_after": hold,
         "allow_hold": i == 1}
        for i, (phase, hold) in enumerate([("ink", .3), ("ink", 0), ("lift", 0)], 1)
    ]


OPTIONS = dict(start_mm=[0, 0, 70], max_hold=1.2)


class PlannedHolds(unittest.IsolatedAsyncioTestCase):
    async def test_geometry_and_order(self):
        cmds = stroke()
        events = []
        async def checked(moves):
            events.extend(moves)
            return True
        with patch("planned_holds.asyncio.sleep", new=AsyncMock(side_effect=events.append)):
            await play(cmds, checked, **OPTIONS)
        first, second, lift = [c["move"] for c in cmds]
        self.assertEqual(events, [first, .3, second, lift])

    async def test_preflight_before_any_dispatch(self):
        for change in (
            lambda c: c[0].update(allow_hold=False),
            lambda c: c[0].update(hold_after=1.3),
            lambda c: c[0].update(phase="travel"),
            lambda c: c[1].update(phase="lift"),
            lambda c: c[2].update(hold_after=.3, allow_hold=True),
            lambda c: c[1]["move"].update(goal=point(1), at_seconds=.3),
            lambda c: c[0]["move"].update(goal=point(0)),
            lambda c: c[1]["move"].update(waypoints=[{"at": point(1.5)}], at_seconds=1),
        ):
            cmds = stroke()
            change(cmds)
            checked = AsyncMock()
            with self.assertRaises(ValueError):
                await play(cmds, checked, **OPTIONS)
            checked.assert_not_called()

    async def test_no_retry_or_hold_after_failure(self):
        for checked in (AsyncMock(return_value=False), AsyncMock(side_effect=RuntimeError)):
            with patch("planned_holds.asyncio.sleep") as sleep:
                with self.assertRaises(RuntimeError):
                    await play(stroke(), checked, **OPTIONS)
                checked.assert_awaited_once()
                sleep.assert_not_called()
