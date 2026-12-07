# UWB range calibration

Corrects the range of each tag–anchor link before it is used. The same code runs on a single T2–A1 range today and inside the four-anchor position solver later.

**Today:** one link is calibrated, Set 1 / T2 / A1. Its model subtracts 49 mm from the firmware range. On recorded runs that were not used for the fit, this lowered the RMSE from 59.3 to 34.5 mm. Position accuracy with four real anchors has not been measured.

Run every command from `raptor/UWB`. Windows uses `python`, the Pi uses `python3`.

## Data flow

```text
T2 firmware            distance_mm per anchor, about 5 packets/s
    |
communication/         parse and check the packet
    |
ranging/               each link on its own: mm -> m, then the model listed for set-tag-anchor
    |                  no model: raw range. No firmware range: stays unavailable.
    |
    +--> uwb_cli.py ranges ...     one link, no arena or solver needed
    |
localization/          anchor positions and heights from the arena file -> XY, or NO_FIX below 3 anchors
```

A range is corrected once, in `ranging/`. The firmware packet and the raw log are never changed, and a second correction of the same range raises an error. The model assumes firmware bias 0, as read back from A1 and T2 on 2026-12-03. Do not use it with the `RAPTOR-A*-bias.hex` images, which already change the range.

## The four quantities

Run B_013: 25 cm apart on the floor plan, A1 at 110 cm, T2 recorded at 0 cm.

| quantity | meaning | B_013 mean | true value |
|---|---|---:|---:|
| raw range | what the firmware reports | 1.219 m | 1.128 m |
| corrected slant range | raw minus 0.049 m; straight line between the antennas | 1.170 m | 1.128 m |
| horizontal range | `sqrt(slant² − height difference²)`; distance on the floor plan | 0.398 m | 0.250 m |
| XY position | needs at least three anchors | none | – |

The solver takes the **slant** range and handles heights itself, so never convert to horizontal first. The horizontal value is only for checking against a tape measure.

This is the hardest case in the data. Almost below an anchor, the slant range hardly changes as the tag moves, so the remaining 42 mm slant error becomes 148 mm on the floor. A corrected range shorter than the height difference is impossible, and localization excludes it with `range_shorter_than_height_difference`.

## Commands

### Windows PowerShell

```powershell
cd C:\Users\memoa\FORGE-ee493\MehmetAliAkinci\raptor\UWB

# Correct one range (mm)
python uwb_cli.py ranges correct 1219

# Replay a recorded run and compare it with the tape measurement
python uwb_cli.py ranges replay tests/uwb_single_distance/T2_A1_B_013_deployment_20261207_193358_331.log --anchor 1 --horizontal-cm 25 --anchor-height-cm 110 --tag-height-cm 0 --format none

# Replay through localization
python uwb_cli.py localize replay tests/uwb_single_distance/T2_A1_B_013_deployment_20261207_193358_331.log --config config/arena_calibrated.yaml --format text

# Live from the PC. T2 is on the Pi, so set its address first.
$PI = 'raptor@<pi-address>'
ssh -i $HOME\.ssh\raptor_logger $PI "cd ~/raptor/uwb_cal && python3 uwb_cli.py ranges live --anchor 1 --seconds 30"

# Rebuild the run list, evaluate, train
python uwb_cli.py runs import-field --select B_020=T2_A1_B_020_deployment_20261207_212322_353
python uwb_cli.py calib evaluate-link --stage B --compare-stage A
python uwb_cli.py calib train-link --stage B
```

If T2 is plugged into the PC instead, run `python uwb_cli.py ranges live --port COM5 --anchor 1` with the port shown in Device Manager.

### Raspberry Pi

```bash
cd ~/raptor/uwb_cal

# Correct one range (mm)
python3 uwb_cli.py ranges correct 1219

# Live T2-A1 range, saving the raw log and the corrected ranges
mkdir -p live_runs
python3 uwb_cli.py ranges live --anchor 1 --seconds 30 --record-raw live_runs/test1.log --out live_runs/test1.jsonl

# The same, scored against a tape measurement (cm)
python3 uwb_cli.py ranges live --anchor 1 --seconds 30 --horizontal-cm 100 --anchor-height-cm 110 --tag-height-cm 0

# Replay
python3 uwb_cli.py ranges replay live_runs/test1.log --anchor 1

# Live localization: calibrated, then raw
python3 uwb_cli.py localize live --config config/arena_calibrated.yaml --seconds 30
python3 uwb_cli.py localize live --config config/arena_calibrated.yaml --range raw --seconds 30

# Evaluate and train
python3 uwb_cli.py calib evaluate-link --stage B --compare-stage A
python3 uwb_cli.py calib train-link --stage B
```

`--record-raw` and `--out` need new file names. `train-link` also never overwrites: it writes the next version, which is unused until a profile names it. Training needs the recorded runs, which are kept out of Git.

### Reading the output

Text output looks like `S1-T2-A1 raw 1.219 m -> 1.170 m [applied, S1-T2-A1-deployment-v001]`. JSONL (`--format jsonl` or `--out`) also holds the set, tag, anchor, sequence, timestamps and firmware status.

| status | range used |
|---|---|
| `applied` | corrected |
| `raw_no_model` | raw: link not in the profile |
| `raw_model_disabled` | raw: `enabled: false` |
| `raw_selected` | raw: training found no reliable correction |
| `raw_outside_supported_range` | raw: only with `extrapolation: raw` in the arena file |
| `rejected_nonpositive` | none: the correction gave a distance of zero or less |
| `unavailable` | none: timeout or other firmware failure |

Beyond the trained 1.13–3.20 m (plus 10 cm) the correction is still applied and the range is flagged `extrapolated`.

## Configuration

### Which links are corrected

[config/calibration/profiles/deployment.yaml](../config/calibration/profiles/deployment.yaml) corrects T2–A1 and leaves A2–A4 raw, because they are not listed:

```yaml
schema: raptor-uwb-link-profile/1
profile_id: deployment
setup: deployment
links:
  - set_id: 1
    tag_id: 2
    anchor_id: 1
    enabled: true
    model: config/calibration/models/S1-T2-A1-deployment-v001.json
```

A profile covers one mounting (`setup`) and refuses a model trained for another mounting or link. Make a second profile for a different mounting, and choose it with `--profile <file>`.

### Where the anchors are

Positions and heights live only in the arena file, so moving an anchor never touches a model. [config/arena_calibrated.yaml](../config/arena_calibrated.yaml) is a 200 × 200 cm arena with A1 at x = 50 cm, y = 50 cm, 110 cm high:

```yaml
coordinate_system: {units: cm, origin: [0, 0], width: 200, height: 200}   # height = size along y
tag_id: 2
set_id: 1
tag_z: 0                           # T2 antenna height
anchors:
  1: {x: 50, y: 50, z: 110}        # z = antenna height
  2: {x: 150, y: 50, z: 110}
  3: {x: 150, y: 150, z: 110}
  4: {x: 50, y: 150, z: 110}
processing:
  range_method: calibrated         # raw turns calibration off
  calibration_profile: config/calibration/profiles/deployment.yaml
```

Every position here is a placeholder to be replaced with measurements. Your original `arena_example.yaml` is unchanged and still uses raw ranges and no heights. To calibrate with your own arena file, set the same two `processing` lines and add `z` to each anchor.

## Adding a second calibrated anchor

Example for A2. No code changes.

1. **Collect.** Mount A2 and T2 as they will be used. Keep A1 or A2 powered, since the tag needs one of them to synchronise. Record the 18 Stage B runs of the [run sheet](../docs/T2_A1_field_runs.csv): six distances, three rounds, every board lifted and replaced between rounds. On the PC, with the local recorder script:
   ```powershell
   .\record_stage_a.ps1 -RunId B_013 -Anchor 2
   ```
2. **Evaluate and train.** If a run was recorded twice, the import stops and asks which to use (`--select B_020=<capture name>`).
   ```powershell
   python uwb_cli.py runs import-field --anchor 2 --stages B
   python uwb_cli.py calib evaluate-link --anchor 2
   python uwb_cli.py calib train-link --anchor 2
   ```
   Read `results/calibration/S1-T2-A2-deployment_evaluation.md` before going on. If it selected `raw`, leave A2 uncalibrated.
3. **Register.** Add to `links:` in `deployment.yaml`:
   ```yaml
     - set_id: 1
       tag_id: 2
       anchor_id: 2
       enabled: true
       model: config/calibration/models/S1-T2-A2-deployment-v001.json
   ```
4. **Verify.** A2 must say `applied` and A3 `raw_no_model`. Then place T2 at a distance not used for training and check it live with `ranges live --anchor 2` and the tape-measure options.
   ```powershell
   python uwb_cli.py ranges correct 1500 --anchor 2
   python uwb_cli.py ranges correct 1500 --anchor 3
   python -m unittest discover -s tests
   ```

## If the tag height was not really zero

T2's height of 0 cm was typed in by the operator. Each centimetre it was really higher adds about 7 mm to the bias. To retrain with, for example, 2 cm, leaving the original files alone:

```powershell
python uwb_cli.py runs import-field --select B_020=T2_A1_B_020_deployment_20261207_212322_353 --tag-height-cm B=2 --out config/calibration/field_T2_A1_tag2cm.csv
python uwb_cli.py calib train-link --manifest config/calibration/field_T2_A1_tag2cm.csv
```

Then name the new model in `deployment.yaml` and set `tag_z: 2` in the arena file.

## Measured results

Static T2–A1 runs in open view. Errors are range minus slant reference, in mm. Each of the three Stage B rounds is scored by a model fitted on the other two.

| Stage B, held out | bias | MAE | RMSE | P95 | max |
|---|---:|---:|---:|---:|---:|
| raw | +49.0 | 50.0 | 59.3 | 107.0 | 266.9 |
| **offset (selected)** | **+0.0** | **27.8** | **34.5** | **64.2** | **213.2** |
| affine | +0.1 | 27.6 | 34.2 | 63.9 | 215.6 |

| horizontal distance | 25 cm | 50 cm | 100 cm | 150 cm | 200 cm | 300 cm |
|---|---:|---:|---:|---:|---:|---:|
| raw RMSE | 92.7 | 40.5 | 40.9 | 76.2 | 35.0 | 46.5 |
| offset RMSE | 45.9 | 30.5 | 25.1 | 44.6 | 28.6 | 25.7 |

- **Data:** Stage B has 18 runs, 10,715 valid and 83 unavailable ranges. Stage A has 12 runs, 7,159 valid and 38 unavailable.
- **Why offset:** it beat raw in all three rounds. Affine beat offset in only two, by 0.3 mm overall.
- **Where it hurts:** three of 18 runs got worse (B_022, B_023, B_029), as did the P95 at 200 cm (55.5 to 59.4).
- **Mounting matters:** Stage A, with both antennas at 50 cm, reads 105 mm *short* on average. A model trained there makes Stage B worse (157 mm RMSE, against 59 raw). Retrain if the heights change.
- **Not covered:** Stage B was one day in one room, with nothing moving.

Full tables, run list and excluded captures: [S1-T2-A1-deployment_evaluation.md](../results/calibration/S1-T2-A1-deployment_evaluation.md).

## What has been verified

| how | what | result |
|---|---|---|
| Hardware, 2026-12-07 | T2–A1 live on the Pi through `ranges live` and `localize live` | 48 of 49 packets corrected, 1 timeout kept unavailable; localization reported the A1 distance and NO_FIX. The true distance was not measured, so this checks operation, not accuracy. |
| Recorded replay | 30 real T2–A1 runs | the results above; standalone, replay and localization give the same value for every range of B_013 |
| Recorded and synthetic replay | calibration off, against the previous code | identical output |
| Synthetic test | four anchors at different heights, real solver, only A1 modelled | A1 corrected once, A2–A4 unchanged, known XY recovered within 2 mm |

**Still to do on site:** four anchors at measured positions, and T2 at measured XY points.
