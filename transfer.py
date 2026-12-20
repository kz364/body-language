"""Replay previously collected Astra movements through a fresh simulation, no API."""

import sys
from types import SimpleNamespace

from experiment import Path, json, save, simulate, time, work_baseline


def replay(source, folder, vision, baseline=None):
    r = json.loads(source.read_text())
    r.update(backend="mujoco", vision=vision, mode="replay", coordination="reuse")
    for key in ["answer", "success", "exact", "task_complete", "character_accuracy"]:
        r.pop(key, None)
    a = SimpleNamespace(**r)
    t = time.monotonic()
    sim = simulate(a)
    try:
        frames = sim.move(r["actions"][0])
        r["violations"] = getattr(sim, "violations", [])
        r["execution_seconds"] = time.monotonic() - t
        save(folder, r, sim, frames, a.fps)
        for i, f in enumerate(frames):
            f.save(folder / f"frame-{i:04}.png")
        print(folder, len(frames), sim.distance, sim.duration, sim.coverage, flush=True)
    finally:
        sim.close()
    if a.level == 2:
        r["baseline"] = baseline or work_baseline(a)
        r["overhead"] = r["distance"] / r["baseline"]["distance"]
        save(folder, r)
        print(r["baseline"], r["overhead"])


if __name__ == "__main__":
    replay(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
