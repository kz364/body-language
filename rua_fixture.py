"""Launch the upstream SO-101 plant with a fixed side camera."""

import struct
import sys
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


def measured_plant(model, data, arms, socket_directory, *, after_step):
    # Private evaluator telemetry, never passed to a camera observer.
    tip = data.site("arm_gripper_frame")
    with (socket_directory / "tip.bin").open("wb", buffering=0) as log:

        def sample():
            log.write(struct.pack("<dddd", data.time, *tip.xpos))
            after_step()

        serve(model, data, arms, socket_directory, after_step=sample)


if __name__ == "__main__":
    fixture.serve_plants = measured_plant
    fixture.overview_camera = side_camera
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
