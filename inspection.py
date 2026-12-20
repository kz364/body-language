"""Enforce constant-speed work, including a camera cutoff at task completion."""

from math import ceil, dist

from sandbox import inspect_segment


def masked(sim, points, target):
    cellset = set(sim.covered)
    start = sim.path[-1]
    executed = []
    violations = []
    for x, y, _ in points:
        length = dist(start, (x, y))
        if not length:
            violations.append("hold")
            continue
        n = ceil(length * sim.grid * 4)
        prev = start
        before = len(cellset)
        for i in range(1, n + 1):
            end = (start[0] + (x - start[0]) * i / n, start[1] + (y - start[1]) * i / n)
            inspect_segment(cellset, sim.grid, sim.radius, prev, end)
            prev = end
            if len(cellset) >= target * sim.grid**2:
                break
        if len(cellset) == before:
            violations.append("unproductive segment")
        executed.append([*end, dist(start, end)])
        if len(cellset) >= target * sim.grid**2:
            break
        start = end
    return executed, violations
