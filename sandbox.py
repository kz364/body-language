"""Rapid 2D sandbox. Positions are normalized, with the origin at bottom left."""
import math
from collections import deque

from PIL import Image, ImageDraw


def inspect_segment(covered, grid, radius, start, end):
    """Mark every grid cell whose center is swept by the circular sensor."""
    x, y = start
    u, v = end
    dx, dy = u - x, v - y
    length2 = dx * dx + dy * dy

    def candidates(a, b):
        return range(max(0, math.floor((min(a, b) - radius) * grid)),
                     min(grid, math.ceil((max(a, b) + radius) * grid)))

    for i in candidates(x, u):
        for j in candidates(y, v):
            if (i, j) in covered:
                continue
            px, py = (i + .5) / grid - x, (j + .5) / grid - y
            t = min(1, max(0, (px * dx + py * dy) / length2)) if length2 else 0
            if (px - t * dx)**2 + (py - t * dy)**2 <= radius**2 + 1e-14:
                covered.add((i, j))


class Sandbox:
    def __init__(self, trail=True, grid=40, radius=.08, fps=5):
        if not (grid >= 1 and 0 < radius <= 1 and 0 < fps < math.inf):
            raise ValueError("Expected positive grid, radius <= 1 and positive fps")
        self.trail, self.grid, self.radius, self.fps = trail, grid, radius, fps
        self.distance = self.duration = 0.
        self.path = [(.5, .5)]
        self.covered = set()
        self._recent = deque([(0., self.path[0])])
        inspect_segment(self.covered, grid, radius, self.path[0], self.path[0])

    @property
    def coverage(self):
        return len(self.covered) / self.grid**2

    def move(self, points):
        """Validate the entire batch before motion. Sample at camera cadence and end."""
        if not points or any(not (0 <= x <= 1 and 0 <= y <= 1 and 0 < s < math.inf)
                             for x, y, s in points):
            raise ValueError("Expected normalized XY and finite positive durations")
        frames = []
        start = self.duration
        tick = 1
        for x, y, seconds in points:
            a, b = self.path[-1]
            end = self.duration + seconds
            inspect_segment(self.covered, self.grid, self.radius, (a, b), (x, y))
            self.distance += math.hypot(x - a, y - b)
            self.path.append((x, y))
            while (now := start + tick / self.fps) < end - 1e-10:
                t = max(0, (now - self.duration) / seconds)
                frames.append(self._render(now, (a + (x-a)*t, b + (y-b)*t)))
                tick += 1
            self.duration = end
            self._recent.append((end, (x, y)))
        frames.append(self._render(self.duration, self.path[-1]))
        return frames

    def _render(self, now, position):
        def pixel(point):
            x, y = point
            return round(10 + 235*x), round(245 - 235*y)

        image = Image.new("RGB", (256, 256), (13, 22, 34))
        draw = ImageDraw.Draw(image)
        draw.rectangle((10, 10, 245, 245), outline=(135, 155, 178))
        self._recent.append((now, position))
        while len(self._recent) > 1 and self._recent[0][0] < now - 2:
            self._recent.popleft()
        if self.trail:
            last = None
            for when, point in self._recent:
                p = pixel(point)
                alpha = 1 - (now - when) / 2
                if last is not None:
                    draw.line((last, p), (24, int(35+170*alpha), int(50+185*alpha)), 3)
                last = p
        x, y = pixel(position)
        draw.ellipse((x-6, y-6, x+6, y+6), fill=(255, 117, 52))
        return image
