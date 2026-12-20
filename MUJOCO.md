# SO-101 simulation

The [RUA simulation quickstart](https://github.com/Hebbian-Robotics/rua/blob/23c71da5e946dfe5b6e7db82c2907993cdd2837d/docs/simulation.md) at commit `23c71da5` is the reference for the local server, media process, and MuJoCo fixture. Setup uses Xcode command line tools, uv, rustup and Apple clang on Apple Silicon. The script installs a local protoc wheel if protoc is absent. Allow several minutes, network access and several GB for the first build. Run from the project root in a macOS login session with graphics access.

```sh
caffeinate -i sh setup_rua.sh
uv run --extra mujoco python -m unittest test_rua
caffeinate -i uv run --extra mujoco python rua_backend.py
```

This checkout's server rejects its bundled `examples/mujoco_sim/server.json` because controller provisioning moved to a separate store. The launcher checks the supplied simulator-only configuration and generates the equivalent temporary records following upstream [fixture_server.py](https://github.com/Hebbian-Robotics/rua/blob/23c71da5e946dfe5b6e7db82c2907993cdd2837d/tests/fixture_server.py). It runs the official MuJoCo fixture with a fixed side view, optional marker and private evaluator telemetry. Experiments use the released 0.3.0 SDK on Python 3.14 matching the fixture's dependency pin.

The last command runs upstream `examples/python/hello_robot.py --no-record` and tests the four corners in a separate simulation. It saves a side-camera snapshot as `rua-side.jpg`. Each experiment owns a new server with a temporary workspace and an ephemeral loopback API port. Only the official single-arm simulation config is accepted. The local media companion uses its default port 8781. The adapter reads original JPEG snapshots directly from the fixture’s private camera socket, so it can also run while the media companion builds. Run one simulation at a time.

```sh
caffeinate -i uv run --extra mujoco python experiment.py --backend mujoco --level 1 --vision raw
```

The normalized square maps to an XZ plane 120 mm on a side centered at (240, 0, 160) mm. The inspection sensor projects onto that plane. The camera faces +Y. Each requested duration is a minimum reference time for one RUA pose move, subject to controller limits and settling. Each pose is previewed before execution. Coverage, distance and simulated time come from actual gripper site positions and the MuJoCo clock at plant updates. Initialization and model deliberation are excluded.

* **Raw** uses JPEG snapshots of the side camera.
* **Augmented** gives the gripper tip a magenta marker. The overlay follows its centroid using image pixels only. An occluded marker may be missed.
* **Oracle** plots measured XZ positions using the sandbox renderer. Use only for diagnostics.

The side camera shows the arm, with the working square around x=297–436, y=170–310 in a 640×480 frame. The arm's joint-space interpolation can curve between waypoints. During the four-corner test, endpoint error reached about 0.035 workspace units along Z. Evaluate measured coverage on every run.

This fixture has no hardware mode. The plane, effort limits and marker tracking have no real-arm validation.
