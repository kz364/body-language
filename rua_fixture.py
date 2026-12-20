"""Launch the upstream SO-101 plant with a fixed side camera."""

import struct
import sys
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parent / "vendor/rua/examples/mujoco_sim")
)
import run as fixture


def side_camera(configs):
    camera = fixture.mujoco.MjvCamera()
    camera.lookat[:] = [0.20, 0.0, 0.16]
    camera.distance = 0.50
    camera.azimuth = 90
    camera.elevation = 0
    return camera


serve = fixture.serve_plants
record_motion = False


def measured_plant(model, data, arms, socket_directory, *, after_step):
    # Private evaluator telemetry, never passed to a camera observer.
    tip = data.site("arm_gripper_frame")
    with ExitStack() as files:
        log = files.enter_context((socket_directory / "tip.bin").open("wb", buffering=0))
        if record_motion:
            fixture.mujoco.mj_saveModel(model, str(socket_directory / "scene.mjb"), None)
            poses = files.enter_context((socket_directory / "poses.bin").open("wb", buffering=0))
            row = struct.Struct(f"<{model.nq + 1}d")

        def sample():
            log.write(struct.pack("<dddd", data.time, *tip.xpos))
            if record_motion:
                poses.write(row.pack(data.time, *data.qpos))
            after_step()

        serve(model, data, arms, socket_directory, after_step=sample)


if __name__ == "__main__":
    if "--record-motion" in sys.argv:
        sys.argv.remove("--record-motion")
        record_motion = True
    fixture.serve_plants = measured_plant
    fixture.overview_camera = side_camera
    if "--sorting" in sys.argv:
        sys.argv.remove("--sorting")
        import random
        import tempfile
        import xml.etree.ElementTree as ET

        def sorting_camera(configs):
            camera = side_camera(configs)
            camera.lookat[:] = [0.16, 0, 0.092]
            camera.distance = 0.55
            camera.azimuth = 40
            camera.elevation = -25
            return camera

        fixture.overview_camera = sorting_camera
        build = fixture.build_scene

        def sorting_scene(configs, settings):
            # The fixture owns the hidden object locations. The client gets camera pixels.
            xml = ET.parse(settings.environment)
            world = xml.getroot().find("worldbody")
            rng = random.SystemRandom()
            ys = [rng.uniform(-0.06, -0.035), rng.uniform(0.035, 0.06)]
            rng.shuffle(ys)
            for y, (name, color) in zip(
                ys, [("red", "1 .04 .04 1"), ("green", ".04 1 .05 1")]
            ):
                body = ET.SubElement(
                    world, "body", name=name, pos=f"{rng.uniform(0.19, 0.23)} {y} .019"
                )
                ET.SubElement(body, "freejoint")
                ET.SubElement(
                    body,
                    "geom",
                    type="box",
                    size=".012 .012 .019",
                    mass=".012",
                    rgba=color,
                    friction="1.2 .005 .0001",
                )
            with tempfile.TemporaryDirectory() as tmp:
                file = Path(tmp) / "sort.xml"
                xml.write(file)
                return build(configs, settings.model_copy(update={"environment": file}))

        fixture.build_scene = sorting_scene
    if "--marker" in sys.argv:
        sys.argv.remove("--marker")
        original = fixture.build_scene

        def marked_scene(configs, settings):
            model, data = original(configs, settings)
            # A physical coloured patch on the rigid gripper, no state overlay.
            marker = model.site("arm_gripper_frame")
            marker.size[:] = 0.009
            marker.rgba[:] = [1.0, 0.0, 1.0, 1.0]
            return model, data

        fixture.build_scene = marked_scene
    fixture.command_line()
