"""Run the stock examples/mujoco_sim fixture with the paper scene.

Differences from the stock fixture, all applied here without editing the repo:
- environment: ./environment_paper.xml
- integrator: discrete (MuJoCo refuses flex shell elasticity under implicitfast)
- near corner of the sheet taped: vertices within 12 mm of it are welded to the world
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path.home() / "rua/examples/mujoco_sim"))

import mujoco  # noqa: E402
import numpy as np  # noqa: E402
import scene  # noqa: E402
import settings  # noqa: E402

settings.MujocoSettings.model_fields["environment"].default = HERE / "environment_paper.xml"
settings.MujocoSettings.model_rebuild(force=True)

_compile = scene.compile_scene


def compile_with_paper(configs, s):
    s = s.model_copy(update={"environment": HERE / "environment_paper.xml"})
    model = _compile_taped(configs, s, [])
    # Tape: rebuild with world connects on the far row of the sheet.
    spec = mujoco.MjSpec.from_file(str(s.environment))
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    xs = data.xpos[model.flex_vertbodyid][:, 0]
    far = [int(b) for b in model.flex_vertbodyid if data.xpos[int(b)][0] < xs.min() + 0.012]
    names = [mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, b) for b in far]
    print(f"paper: {model.nflexvert} vertices, taping {len(names)} near-corner vertices", flush=True)
    return _compile_taped(configs, s, names)


def _compile_taped(configs, s, names):
    orig_from_file = mujoco.MjSpec.from_file

    def from_file(path, *a, **k):
        spec = orig_from_file(path, *a, **k)
        spec.option.integrator = mujoco.mjtIntegrator.mjINT_DISCRETE
        if Path(path) == s.environment and names:
            for n in names:
                spec.add_equality(type=mujoco.mjtEq.mjEQ_CONNECT, name1=n, objtype=mujoco.mjtObj.mjOBJ_BODY)
        return spec

    mujoco.MjSpec.from_file = from_file
    try:
        model = _compile(configs, s)
    finally:
        mujoco.MjSpec.from_file = orig_from_file
    model.opt.integrator = mujoco.mjtIntegrator.mjINT_DISCRETE
    return model


scene.compile_scene = compile_with_paper

import run  # noqa: E402

if __name__ == "__main__":
    run.command_line()
