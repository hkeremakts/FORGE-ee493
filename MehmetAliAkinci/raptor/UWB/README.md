# RAPTOR UWB research workspace

**Current status:** The T2–A1 range is calibrated for the deployment mounting; see [range calibration](ranging/README.md) for commands, results and how to add anchors. A Raspberry Pi live smoke capture contains 100 packets and 100 no-fix records with the single-anchor setup. Four-anchor position accuracy has been evaluated on synthetic data and awaits a physical reference-position test.

The earlier [SESSION_REPORT.md](SESSION_REPORT.md) records the historical blocked state and read-only flash inspection; it is not the current software status. [hardware/closeout_audit.json](hardware/closeout_audit.json) contains hashes, captured FICR values and 32 verified package image configurations.

## Live map

**New here? Start with the [live map guide](livemap/README.md):** setup, a demo without hardware, and how it works.

To watch the tag on a map in the browser, edit `config/arena_live.yaml` and run `.\live_map.ps1`. See [livemap/README.md](livemap/README.md).

## Localization and calibration

Run the following from this directory with Python 3.9 or later. Use `python3` on Linux/Pi. Install dependencies with `python -m pip install -r requirements.txt` (PyYAML for the example config; pyserial for live acquisition and mocked serial tests).

```text
python uwb_cli.py localize replay tests/uwb_live_smoke/T2_live_20261203_raw_serial.log --range raw --solver nls --format text
python uwb_cli.py localize live --port /dev/ttyACM0 --config config/arena_example.yaml --range raw --solver nls --seconds 20
python uwb_cli.py simulate solvers
python -m unittest discover -s tests
```

Physical captures are datasets and are intentionally excluded from Git, including raw logs, packet-bearing JSON reports, and per-packet fix JSONL files. Restore them locally at the paths in `config/calibration/runs.csv` before replay, calibration fitting, or reproducing the stored range evaluation. No verified team Google Drive link is available yet. Physical capture-dependent tests explicitly skip if their required files are absent; the full suite contains 119 tests. Synthetic tests generate temporary inputs and require no physical captures. The published smoke summary is a stderr transcript with a startup line followed by JSON, despite its `.json` suffix.

Edit `config/arena_example.yaml` to set the arena dimensions and A1–A4 coordinates. The example uses centimetres and assumes equal antenna heights. Choose `linear`, `nls` or `robust` with `--solver`. Three usable anchors yield a degraded fix when geometry permits. A single usable anchor yields no position fix.

```text
python uwb_cli.py runs add -h
python uwb_cli.py calib evaluate
python uwb_cli.py calib fit
python uwb_cli.py calib compare -h
python uwb_cli.py ranges evaluate -h
```

Add new capture metadata to `config/calibration/runs.csv` and document how the reference was measured. Calibration profiles are versioned by tag–anchor pair. Use `--profile` to select a candidate explicitly. The arena example defaults to raw ranges and NLS. The [held-out evaluation](results/calibration/range_evaluation.md) found no tested correction that passed both held-out schemes. That evaluation used the 3 December captures; its profile needs `--profile config/calibration/profiles/profile_v001.json`, because the active profile is now the [T2–A1 link calibration](ranging/README.md) selected with `--range calibrated`. Use `--range median`, `offset`, `affine`, `offset+median` or `affine+median` for comparisons. Static smoothing results do not measure motion delay.

The [synthetic benchmark](results/localization/solver_comparison_synthetic.txt) compares the three solvers on identical inputs. Robust processing reduced median error under the tested single-anchor corruption, with a higher 95th-percentile error than NLS in that scenario.

## Static distance sweep

For stage A on Windows, run `.\record_stage_a.ps1 -RunId A_001` here and enter measured dimensions in centimetres. Repeat with A_002 through A_012 in sheet order. Use `-Setup Floor` for a separately labelled floor comparison. The script records 120 s on the Pi and stores the raw log, report and setup metadata together under tests/uwb_single_distance.

Use the [two-device field protocol](docs/T2_A1_field_plan.md) and its [run sheet](docs/T2_A1_field_runs.csv) for elevated-anchor and low-tag measurements. Record the measured slant separation as the reference.

Keep A1 and T2 stationary, at the same height and in line of sight. Use nominal points of 1 m, 2 m, 3 m and onward as space permits. Measure the actual antenna separation at each point and use that value as the reference. On the Pi, run the following from `~/raptor/uwb` after setting up the 1 m point. The recorder requires pyserial.

```bash
python3 run_ranging.py --port /dev/ttyACM0 --seconds 60 --reference 1.000 --name T2_A1_01m
```

Wait for capture to finish before moving either board. Update both the reference and the run name at each point. Use the run folder printed by the recorder to locate `raw_serial.log`. Copy it to [tests/uwb_single_distance](tests/uwb_single_distance) with the distance and a unique run timestamp in the filename. Save the JSON report alongside it. From this directory, run the following with the measured reference.

```text
python range_report.py tests/uwb_single_distance/T2_A1_02m_YYYYMMDD_HHMMSS.log tests/uwb_single_distance/T2_A1_02m_YYYYMMDD_HHMMSS.json --reference-m 2.000
```

The JSON contains the parsed serial packets, the reference, sample counts and error statistics in millimetres. Signed error is measured minus reference. Positive bias means the tag reports a longer distance. Output files must have unique names. A report without valid samples has null metrics and exits with code 2.

Raw logs and flash/FICR dumps are preserved locally under ignored `logs/`, with Pi originals retained and a separate closeout copy. Installers under `.local/` are ignored; the untracked `JLink_Windows_V998_x86_64.exe` is not ignored and must remain unstaged. Summary evidence is tracked under `hardware/`. No verified Drive artifact link is available. The pre-existing vendor package remains unmodified and untracked.
