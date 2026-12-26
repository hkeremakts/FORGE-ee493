# RAPTOR baseline Webots simulation

This folder holds the earlier RAPTOR Webots baseline, copied from the owner's local
project. It contains:

- a 10 × 10 m ENU arena with a 32 ms timestep,
- four UWB anchors (A1–A4) at a height of 2.0 m,
- five waypoint markers, a green safe zone and three obstacles,
- the blue differential-drive RAPTOR robot,
- the red moving TARGET,
- a privileged evaluator that synthesizes UWB ranges.

This folder is a self-contained Webots project root. It needs no network downloads,
meshes or textures, because every model is a native node or the local PROTO.

Status: imported without behaviour changes (record `maa-20261226-webots-baseline-import`).
No new features. The later tasks in [WEBOTS_TASK.md](WEBOTS_TASK.md) (CAD vehicle,
fusion adapter, control panel) are **not** implemented.

## Contents

| Path | Purpose |
|---|---|
| `worlds/raptor_arena.wbt` | Arena, anchors, waypoints, obstacles, RAPTOR, TARGET and the EVALUATOR supervisor |
| `protos/RaptorRobot.proto` | Two driven wheels with encoders, two passive caster spheres, accelerometer, gyro, 320×240 camera and a UWB receiver (channel 7) |
| `controllers/raptor_controller/` | Operational controller. Uses known-start wheel odometry with gyro yaw and follows the configured waypoints. UWB packets are received and logged but **not fused**. TARGET loops a fixed square. |
| `controllers/evaluator/` | Supervisor. Synthesizes UWB ranges from true pose (`uwb.py`), detects collisions, writes the ground-truth log and summary, then quits after `duration_s` |
| `uwb.py` | UWB range model: noise, bias, failed anchors, dropout, packet loss, latency and timed faults. Packets contain ranges only. |
| `configs/simulation.json` | Seed, timestep, duration, wheel geometry, anchor and waypoint coordinates, UWB noise and fault settings, motion gains |
| `scripts/run_sim.py` | Cross-platform launcher (port of `run_sim.sh`) |
| `scripts/test_all.py` | Unit tests, nominal and repeat runs, obstacle and wall collision runs, then validation (port of `test_all.sh`) |
| `scripts/validate_runs.py` | Checks the real run logs against the baseline acceptance criteria |
| `scripts/monitor.py` | Prints the latest operational telemetry record |
| `scripts/build_initial.py` | Optional generator. Rewrites the world and PROTO from `configs/simulation.json` |
| `tests/test_uwb.py` | Unit tests for the UWB model |
| `ros2_ws/src/raptor_bridge/bridge.py` | Optional ROS 2 sensor bridge, enabled with `RAPTOR_ROS=1`. Not validated here. |
| `reference/validation_baseline.json` | Original validation result from the source project |

## Requirements

- Webots **R2025a**. The world header is `R2025a`; other versions may convert the file.
- Python 3.8 or newer, 64-bit, on the PATH. The controllers use only the standard library.
- Webots starts Python controllers with its configured Python command: `python3` on
  Linux and `python` on Windows. You can change it in *Tools → Preferences → General →
  Python command*. You do not need to install `pip` packages. The optional ROS bridge
  needs ROS 2 (`rclpy`).

## Run (Windows, PowerShell)

```powershell
cd FORGE-ee493\MehmetAliAkinci\Simulation
# Option A, GUI: open the world in Webots and press Run.
& "C:\Program Files\Webots\msys64\mingw64\bin\webots.exe" worlds\raptor_arena.wbt
# Option B, batch run like the original launcher (fast mode, quits after 90 simulated seconds):
python scripts\run_sim.py
# Full regression (unit tests, 4 Webots runs, validation):
python scripts\test_all.py
# Latest telemetry:
python scripts\monitor.py logs\latest\raptor.jsonl
```

If Webots is installed somewhere else, set `$env:WEBOTS_HOME = "D:\Webots"` before you run
the scripts.

## Run (Linux)

```bash
cd FORGE-ee493/MehmetAliAkinci/Simulation
webots worlds/raptor_arena.wbt        # GUI, press Run
python3 scripts/run_sim.py            # batch, fast mode
python3 scripts/test_all.py           # full regression
xvfb-run -a python3 scripts/test_all.py --no-rendering   # headless machine
python3 scripts/monitor.py logs/latest/raptor.jsonl
```

To find Webots, the launcher tries these in order:

1. `WEBOTS_HOME`
2. `webots` on the PATH
3. the standard install locations (`/usr/local/webots`, `/snap/bin`, `C:\Program Files\Webots`).

Extra arguments are passed through to Webots, for example `--minimize` or `--no-rendering`.

## Outputs and settings

- Each run writes to `RAPTOR_LOG_DIR` (default `logs/latest/`):
  - `raptor.jsonl` and `target.jsonl`: operational telemetry
  - `evaluation.jsonl`: ground truth, for evaluation only
  - `summary.json`
  - `arena.jpg`: a screenshot taken at 2 s, only when rendering is enabled
- `test_all.py` writes to a new `logs/tests-XXXXXXXX/` folder and never overwrites earlier
  results. `logs/` is not tracked in Git.
- Environment overrides read by the controllers:
  - `RAPTOR_DURATION`: simulated seconds
  - `RAPTOR_COLLISION=1` or `RAPTOR_COLLISION=wall`: collision test start poses
  - `RAPTOR_ROS=1`: optional bridge
  - `RAPTOR_WEBOTS_PORT`: Webots port
- Runtime UWB and motion parameters are read from `configs/simulation.json` at every
  start. Anchor coordinates must match the world. The evaluator asserts this and asks
  you to regenerate the world. After you change anchors, waypoints, timestep, seed,
  wheel geometry, chassis mass or camera, run `python scripts/build_initial.py`, which
  rewrites the world and PROTO.

## What changed relative to the source project

The source is `~/RAPTOR` on the owner's Ubuntu PC, git commit `e3b3c16`. Files were
copied from the working tree. The original is untouched.

The baseline files lived under the source's `simulation/` folder, with
`configs/simulation.json` one level above it. Here this folder is the Webots project
root. The only code edits are path fixes:

- In both controllers, the project root changes from `Path(__file__).parents[3]` to
  `parents[2]`. The evaluator imports `uwb.py` from the project root.
- In `tests/test_uwb.py`, the import path is the project root.
- In `scripts/build_initial.py`:
  - it writes to `worlds/` and `protos/`;
  - it writes with LF line endings on every OS;
  - it no longer creates the source's legacy `worlds/` entry point or the controller
    symlinks, which also do not work on Windows.
- `run_sim.sh` and `test_all.sh` were replaced by `run_sim.py` and `test_all.py`, with
  the same Webots flags, run set, timeouts and error scan. The fixed `/usr/bin/python3`
  and `/usr/local/webots` paths were removed.

These files are byte-identical to the source:

- the world, the PROTO, `configs/simulation.json`, `uwb.py` and `bridge.py`;
- `validate_runs.py` and `monitor.py`;
- the controller algorithms.

The source's later modular platform (differential, skid and Ackermann worlds, platform
supervisor, fault injection, ROS 2 workspace, GUI) was deliberately **not** imported.
The empty Webots scaffold under the source's `RaptorEX/Sim` (only `deneme.wbt`) was not
imported either.

## Verification (2026-12-26, Ubuntu 24.04, Webots R2025a, Python 3.12.3)

- Source baseline, run in a scratch copy: `validate_runs.py` gave PASS, identical to
  `reference/validation_baseline.json`.
- This folder: `xvfb-run -a python3 scripts/test_all.py --no-rendering` passed.
  - The 10 UWB unit tests passed.
  - The nominal, repeat, collision and wall runs passed.
  - Validation: 5/5 waypoints; arrival errors 0.118–0.121 m; UWB RMSE 0.01975 m over
    3600 ranges; repeat delta 0.0 m; obstacle and wall collisions detected.
- The nominal and repeat `raptor.jsonl`, the nominal `evaluation.jsonl` and both
  collision summaries are **byte-identical** to the source run.
- `build_initial.py` regenerates a world and PROTO byte-identical to the committed ones.
- A rendered 5 s run under Xvfb produced `arena.jpg` with no controller errors.

**Not verified:** Windows execution. The Windows paths and commands follow the standard
Webots install layout but were not run on a Windows PC. The ROS 2 bridge was not run.

## Known limitations (inherited, unchanged)

- Navigation uses ideal-sensor wheel odometry with gyro yaw from a known start. UWB is
  logged but not fused, so this baseline does not show localization accuracy.
- TARGET is a second RaptorRobot that follows a fixed square route.
- The anchor geometry is the 9.4 × 9.4 m baseline layout, not the surveyed room
  geometry in `fusion/` or `raptor/UWB`.
