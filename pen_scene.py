"""Render two synchronized views from recorded RUA joints. Lengths in metres."""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import mujoco as mj
import numpy as np
from PIL import Image

FPS = 10
REACH = .0685
PAPER = 0.
INK = (.22, .4, .72)
IVORY = (.93, .91, .82)
DARK = (.045, .04, .09)
G = mj.mjtGeom


def pen_pose(frame, reach=REACH):
    """A rigid marker aligned with the approach axis and a compressible end."""
    origin = frame.xpos.copy()
    axis = frame.xmat.reshape(3, 3)[:, 2]
    tip = origin + reach * axis
    gap = tip[2] - PAPER
    if gap < 0:
        tip -= axis * (gap / axis[2])
    return origin, axis, tip, gap


def add(scene, kind, pos, size, color, end=None):
    geom = scene.geoms[scene.ngeom]
    scene.ngeom += 1
    mj.mjv_initGeom(geom, kind, np.broadcast_to(size, 3).copy().astype(float),
                    np.array(pos, float), np.eye(3).ravel(), np.array([*color, 1], np.float32))
    if end is not None:
        mj.mjv_connector(geom, kind, size, np.asarray(pos, float), np.asarray(end, float))


def decorate(scene, frame, lines):
    scene.flags[mj.mjtRndFlag.mjRND_SHADOW] = 0
    scene.flags[mj.mjtRndFlag.mjRND_REFLECTION] = 0
    add(scene, G.mjGEOM_BOX, [.22, 0, -.012], [.55, .75, .011], (.6, .56, .51))
    add(scene, G.mjGEOM_BOX, [.25, 0, -.0011], [.13, .15, .001], IVORY)
    add(scene, G.mjGEOM_BOX, [.137, 0, .067], [.001, .136, .068], (.97, .71, .035))
    origin, axis, tip, _ = pen_pose(frame)

    def barrel(a, b, r, color):
        add(scene, G.mjGEOM_CYLINDER, origin + a*axis, r, color, origin + b*axis)

    barrel(-.040, .052, .0051, IVORY)
    barrel(-.044, -.04, .0052, (.34, .48, .72))
    for offset in (-.005, -.002, .001):
        barrel(offset, offset + .002, .006, (.04, .47, .24))
    barrel(.052, .060, .0042, IVORY)
    barrel(.060, .064, .0029, IVORY)
    add(scene, G.mjGEOM_CYLINDER, origin + .064*axis, .00165, DARK, tip)
    for a, b in lines:
        add(scene, G.mjGEOM_CAPSULE, a, .00065, INK, b)


def phone_camera():
    cam = mj.MjvCamera()
    cam.lookat[:] = [.218, .014, .0]
    cam.azimuth, cam.elevation, cam.distance = 180, -7, .49
    return cam


def load(folder):
    model = mj.MjModel.from_binary_path(str(folder / "scene.mjb"))
    model.vis.quality.offsamples = 2
    model.vis.quality.shadowsize = 512
    model.vis.global_.fovy = 28
    model.vis.headlight.ambient[:] = .32
    model.site("arm_gripper_frame").rgba[3] = 0
    model.geom("floor").group = 5
    for i in range(model.ngeom):
        if model.geom(i).bodyid[0] in (6, 8):
            model.geom(i).rgba[:3] = IVORY
    poses = np.fromfile(folder / "poses.bin", dtype="<f8").reshape(-1, model.nq + 1)
    run = json.loads((folder / "run.json").read_text())
    stamps = np.arange(int(run["duration"] * FPS) + 1) / FPS
    indices = np.searchsorted(poses[:, 0], run["start"] + stamps - 1e-7)
    if np.max(abs(poses[indices, 0] - run["start"] - stamps)) > .021:
        raise ValueError("Missing pose")
    return model, poses[indices, 1:], stamps


def render(args):
    folder, begin, end = args
    model, poses, _ = load(folder)
    data = mj.MjData(model)
    frame = data.site("arm_gripper_frame")
    camera = phone_camera()
    options = mj.MjvOption()
    options.geomgroup[5] = 0
    lines, contacts, last = [], [], None
    with mj.Renderer(model, height=360, width=640) as renderer:
        for i, pose in enumerate(poses[:end]):
            data.qpos[:] = pose
            mj.mj_forward(model, data)
            _, axis, tip, gap = pen_pose(frame)
            if gap < -.005 or axis[2] > -.95:
                raise ValueError(f"Invalid marker pose at {i}: {gap}, {axis}")
            if gap <= 0:
                if last is None:
                    last = tip
                elif np.linalg.norm(tip-last) >= .0002:
                    lines.append((last, tip))
                    last = tip
            else:
                last = None
            if i < begin:
                continue
            contacts.append([*tip, gap])
            for view, cam in (("phone_side", camera), ("wrist", "arm_wrist")):
                renderer.update_scene(data, camera=cam, scene_option=options)
                decorate(renderer.scene, frame, lines)
                im = Image.fromarray(renderer.render())
                if view == "phone_side":
                    im = im.resize((1280, 720), Image.Resampling.BICUBIC).transpose(Image.Transpose.ROTATE_270)
                else:
                    im = im.transpose(Image.Transpose.ROTATE_180)
                im.save(folder / view / f"{i:05d}.jpg", quality=95)
    print("Rendered", begin, end, flush=True)
    return contacts


def capture(folder, workers):
    _, _, stamps = load(folder)
    for view in ("phone_side", "wrist"):
        path = folder / view
        path.mkdir()
        np.savetxt(path / "timestamps", np.c_[np.arange(len(stamps)), stamps, stamps],
                   fmt=["%d", "%.4f", "%.4f"])
    cuts = np.linspace(0, len(stamps), workers + 1, dtype=int)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        chunks = list(pool.map(render, [(folder, a, b) for a, b in zip(cuts, cuts[1:])]))
    np.savetxt(folder / "nib.csv", np.c_[stamps, np.vstack(chunks)], delimiter=",",
               header="seconds,x_m,y_m,z_m,free_gap_m")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    capture(args.folder, args.workers)
