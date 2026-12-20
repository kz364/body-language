"""Six interlocking strokes from the logo trial, without its ruled frame."""
import cmath
import math


def strokes():
    def line(a, b, n):
        return [a + (b - a) * i / n for i in range(n)]

    a, b, c = complex(0, -3.78), complex(6.54, 0), complex(6.54, 5.94)
    petal = line(a, b, 10) + line(b, c, 8)
    petal += [complex(1.26, 5.94) + 5.28 * cmath.exp(1j * math.radians(t))
              for t in range(0, 141, 7)]
    paths = []
    for i in range(6):
        scale = 0.00267 * 1.045 * cmath.exp(1j * math.pi * i / 3)
        paths.append([(-(p * scale).imag, -(p * scale).real) for p in petal])
    return paths


def dense_slots(paths):
    """Prefer laterally visible holds, two samples clear of ends, corners and neighbors."""
    options = []
    for j, (points, corners) in enumerate(paths):
        for i in range(2, len(points)-2):
            if any(abs(k-i) < 2 for k in corners):
                continue
            before, mid, after = points[i-2], points[i], points[i+2]
            if min(math.dist(before, mid), math.dist(mid, after)) < 3:
                continue
            options.append((abs(after[1]-before[1]), j, i))
    slots = [set() for _ in paths]
    for _, j, i in sorted(options, reverse=True):
        if not slots[j].intersection((i-1, i+1)):
            slots[j].add(i)
    return slots
