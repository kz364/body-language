# Single-camera sorting rehearsal

The first target is one upright red block and one upright green block of known dimensions at unknown, separated tabletop positions. Use a fixed oblique side camera that sees the table and both destination zones. A strictly horizontal view makes depth hard to estimate. This prototype cannot pick arbitrary shapes, stacked items or items hidden behind the arm.

## Simulation only

Use the [RUA simulator setup](MUJOCO.md). The experimental fixture adds two free objects to the official environment. The application uses RUA preview and move jobs for poses and RUA gripper jobs for open and close. The observer reads JPEG frames from the official fixture. No hardware endpoint, custom servo commands or direct physics actuator loop is supported.

```sh
caffeinate -i uv run --extra mujoco python rua_sort.py
uv run --extra mujoco python sort_camera.py runs/sort-rua/overview.png --overlay runs/sort-rua/check.png
```

For the simulator, calibrate using measured reference centers at the same block height with a fixed camera. The input JSON to --calibration has these fields.

- size gives image width and height in pixels.
- fit contains four or more non-collinear [pixel_x, pixel_y, robot_x_mm, robot_y_mm] reference pairs covering the work area.
- check contains at least two separate held-out pairs. max_error_mm sets the maximum allowable calibration residual.
- workspace_mm is an ordered convex polygon of table coordinates. min_separation_mm sets object clearance.
- goals_mm maps red and green to separate [x_mm,y_mm] destinations. goal_radius_mm sets the allowed placement error.
- min_rise_px and lateral_px describe the minimum visible rise and allowed lateral drift at pickup and delivery.

Keep local calibration in runs/. Verify measured errors against actual gripping clearance. With a validated calibration use `caffeinate -i uv run --extra mujoco python rua_sort.py --calibration runs/sort-rua/calibration.json`. The geometry and jaw settings are experimental. A completed motion command does not prove a grasp. The scorer looks for visible lift, transfer and stable placement. Occlusion can cause refusal. This flow has only offline checks so far.

## Event hardware checklist

Confirm the arm variant, matching calibration and camera with the equipment provider. Use [Hebbian hardware guidance](https://github.com/Hebbian-Robotics/rua/blob/main/docs/hardware.md) and [SO-101 calibration](https://github.com/Hebbian-Robotics/rua/blob/main/docs/so101-calibration.md). Support the arm with torque off during setup and keep the physical power cutoff accessible. Recheck geometry, calibration and jaw clearances for that particular station. This repository is simulation-only. Never point these simulated targets at hardware.

Before adding the message, verify ordinary pickup, lift, release, and retreat with the actual objects and a supervised hardware controller. Then compare identical work with and without communication. Keep gripping, descent, lift and placement under the task controller. Allow timing variation only on validated clear travel or stationary intervals. Count misses, dropped objects and time overruns as failures.
