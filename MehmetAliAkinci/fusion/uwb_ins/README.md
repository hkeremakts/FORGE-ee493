# UWB + IMU error-state fusion (`fusion/uwb_ins`, 0.1.0, 2026-12-14)

One error-state Kalman filter for the RAPTOR robot. It uses the IMU-stage ESKF (default: S3 NHC + ZUPT + ZARU through the S6
interface) for propagation, and UWB enters as measurement updates of that same 15-state error covariance. UWB-only,
IMU-only and fused operation run from the same input events. Evidence status: **offline only.** The software is
verified on synthetic inputs and replayed local recordings. The December 15 Demo1 logs include valid UWB ranges.
There is no surveyed continuous trajectory.

Evaluation: [results/table.md](results/table.md) (synthetic), [results/real_replay.md](results/real_replay.md)
(recordings). The browser runtime uses `gui_core.py` with `ekf.engine=uwb_ins`.

## Experimental adaptive profiles: Adaptive Board / Adaptive Robot (2026-12-15)

`S3_adaptive_board` and `S3_adaptive_robot` (GUI: **IMU > S3 > Adaptive Board (deneysel)** /
**Adaptive Robot (deneysel)**) are `AdaptiveNavigator` (`raptor/IMU/algorithms/hybrid_ins/adaptive.py`), a subclass
of the S3 navigator with the same inputs and outputs. They add an adaptive lateral NHC, a rest-anchored free
strapdown that decides ZUPT guard releases and cruise holds, and the Erken ZUPT heuristics as fallback. Both work in
every mode (IMU-only, fused). They are **not** the default; the default and every existing option are unchanged
(replay of 5 recordings x 3 modes with the default configuration is identical to the previous code).
Evidence: offline replay and synthetic simulation only; no hardware run with these profiles yet. Report:
[../imu_research/OVERNIGHT_IMU_RESEARCH.md](../imu_research/OVERNIGHT_IMU_RESEARCH.md); morning protocol:
[../SABAH_IMU_TEST_REHBERI.md](../SABAH_IMU_TEST_REHBERI.md).

```powershell
python -m fusion.uwb_ins replay $session --mode imu_only --set inertial.algorithm=S3_adaptive_board --set health.reorder_hold_s=0.011 --set uwb.latency_s=0
python -m fusion.uwb_ins replay $session --mode imu_only --set inertial.algorithm=S3_adaptive_board --set "inertial.adaptive=lateral_mode=fixed;iss_release=false"
python -m fusion.imu_research compare <session folder name>    # S3 / Erken ZUPT / Adaptive Board / Adaptive Robot at each rest
```

`inertial.adaptive` takes `key=value;...` overrides of `AdaptiveConfig` and is rejected for other algorithms.
Diagnostics (`motion.adaptive` in outputs.jsonl and the IMU tab): motion state, stationary confidence, lateral NHC
state, ZUPT/ZARU active, speed, free-strapdown speed, recovery state.

## Experimental acceleration bias step limit (2026-12-15)

From MehmetAliAkinci run the following, then repeat without --limit-accel-bias.
For 001718 use --yaw-deg 0. The -90 degree heading for 002825 is inferred.

```powershell
$session = 'fusion/data/sessions/Demo1_r1_20261215_002825'
python -m fusion.uwb_ins.demo1_motion $session --yaw-deg -90 --limit-nhc-xy --limit-stop-xy --protect-nhc-tilt --limit-accel-bias
```

The replay setting `--set inertial.limit_accel_bias=true` requires IMU-only S3_stop_recovery.
It is off by default. The ESKF already estimates the residual body-frame accelerometer bias.
After gating and other gain limits, this option scales only the three accelerometer bias
gain rows when the proposed increment exceeds 0.01 m/s² in Euclidean norm. It applies
to NHC, ZUPT, ZARU and stop gravity. Multiple updates may occur per sample. The same
modified gain enters the Joseph covariance update, which is approximate under this
residual-dependent rule. The threshold was evaluated on the two Demo1 recordings.
The replay prints final bias and per-observation limit counts for the last segment.

## Experimental NHC tilt protection (2026-12-15)

Run from MehmetAliAkinci. Repeat with 002825 and --yaw-deg -90 (inferred).

```powershell
$session = 'fusion/data/sessions/Demo1_r1_20261215_001718'
python -m fusion.uwb_ins.demo1_motion $session --yaw-deg 0 --limit-nhc-xy --protect-nhc-tilt
python -m fusion.uwb_ins.demo1_tilt $session --yaw-deg 0 --protect-nhc-tilt
```

Remove --protect-nhc-tilt for the comparison. The tilt audit always uses the NHC XY limit.
The replay option `--set inertial.protect_nhc_tilt=true` is off by default and restricted
to IMU-only S3_stop_recovery. It zeroes the two horizontal attitude gain rows for NHC
before the Joseph update. Gyro propagation, bias coupling and gravity updates remain active.
The audit estimates an equivalent angle from residual force at rest. Bias and real motion
can produce the same signal. Its linear tilt ramp is a sensitivity check with no feedback.
It uses no UWB fixes. Incomplete segments are excluded from the audit.

## Experimental stop correction limit (2026-12-15)

For IMU-only S3 stop recovery, compare these commands from MehmetAliAkinci.
Repeat with 002825 and --yaw-deg -90 (an inferred initial heading).

```powershell
$session = 'fusion/data/sessions/Demo1_r1_20261215_001718'
python -m fusion.uwb_ins.demo1_motion $session --yaw-deg 0 --limit-nhc-xy
python -m fusion.uwb_ins.demo1_motion $session --yaw-deg 0 --limit-nhc-xy --limit-stop-xy
```

The equivalent replay option is `--set inertial.limit_stop_xy=true`. It is disabled by default
and independent of the NHC flag. After the innovation gate, each gravity and zero-velocity
observation can directly correct horizontal position by up to 0.30 m. Both can run in one
sample. This scales the full gain in both state and Joseph updates, so the covariance is
approximate and velocity convergence can slow down. ZARU and external fixes are unchanged.

This spreads the correction over time. Whole-run one-second peak displacement barely
changed even though 100 ms peaks fell. These distances include actual movement.
Speed delay starts at gravity acceptance and ends on the first estimate below 0.04 m/s.
It does not measure physical stopping time. Keep this option experimental.

## Optional NHC correction limit (2026-12-15)

For IMU-only S3 stop recovery, add `--set inertial.limit_nhc_xy=true` to the replay CLI.
The default is off. This option is separate from the GUI estimator choice.
To compare the same initial heading with the Demo1 diagnostic, run both commands from MehmetAliAkinci.

```powershell
$session = 'fusion/data/sessions/Demo1_r1_20261215_002825'
python -m fusion.uwb_ins.demo1_motion $session --yaw-deg -90
python -m fusion.uwb_ins.demo1_motion $session --yaw-deg -90 --limit-nhc-xy
```

Use 0 degrees for 001718. The -90 degree hypothesis for 002825 was chosen on this recording.
After innovation gating, if an NHC correction would move XY by more than 0.20 m,
scale the entire Kalman gain by 0.20 divided by the proposed XY distance in metres.
The Joseph update uses that same gain. Residual-dependent scaling makes covariance approximate.
This experimental value limits only a single NHC correction. Other updates can still produce
large jumps. Validate on new runs with measured initial headings before considering deployment.

## Experimental S3 stop recovery (2026-12-15)

Select **IMU > S3 > Erken ZUPT (deneysel)** before starting a new experiment on a matching
station and backend. The selection applies to both engines. The existing default remains
`S3_nhc_zupt_zaru`. Select it again for a baseline run. No new hardware deployment has been made.

From MehmetAliAkinci, compare the two IMU-only runs with the same raw session. The CLI prints a
summary. Add `--out` with a different JSONL path per run to inspect motion counters.

```powershell
$session = 'fusion/data/sessions/Demo1_r1_20261215_001718'
python -m fusion.uwb_ins replay $session --mode imu_only --set inertial.algorithm=S3_nhc_zupt_zaru --set health.reorder_hold_s=0.011 --set uwb.latency_s=0
python -m fusion.uwb_ins replay $session --mode imu_only --set inertial.algorithm=S3_stop_recovery --set health.reorder_hold_s=0.011 --set uwb.latency_s=0
```

There are two early release heuristics for planar stop-and-go tests.

After a settled stop, integrate bias-corrected body Z angular rate during movement.
Require at least 45 degrees of net rotation within a 12 s leg and a rate of at least
5 degrees/s within 4 s before detector rest. If estimated horizontal speed grows
by at least 0.02 m/s during the first uninterrupted quiet second, allow a normal
ZUPT attempt above the speed guard. This path does not trigger a gravity update.
Motion resumption, missing samples or an accepted external correction discard the
turn evidence. Check `motion.counts.turn_stop_released` for this specific release.
These thresholds were chosen on cp_r1_20261215_031033. Cruise with residual
acceleration can still pass this heuristic. Test on independent data.

The separate disturbance path requires two moving samples within 100 ms that
must each deviate from the startup force norm by at least 1 m/s^2. Within 3 s of the pair, require
another 0.30 s of uninterrupted detector rest and either mean horizontal acceleration magnitude
(norm of the vector mean) >= 0.03 m/s^2 or absolute vertical speed > 0.10 m/s.
The early path bypasses only the 0.20 m/s speed veto. It retains the innovation gate, covariance
recovery and normal update period. A detector exit, invalid sample or gap clears the active release.
Without evidence, the original 10 s fallback remains. `motion.counts.zupt_guard_released` counts
early releases per interval. Check `zupt_accepted` separately for actual updates.

In this experimental mode only, both ZUPT and ZARU treat navigation-frame vertical rotation
as a Schmidt consider state. The update zeros that gain row before applying the correction and
computing the Joseph covariance. The same rule applies to a retried ZUPT. Tilt and gyro bias
updates remain enabled. On a tilted platform an Euler yaw change can still accompany a tilt
correction. Gyro propagation, NHC and UWB retain their heading behavior. There is no rounding
to the test grid or use of a heading reference in the filter. See maa-2026-12-15-stationary-yaw
for the two-session comparison.

The same experimental mode uses a one-time horizontal gravity constraint on entering
stop recovery. The previous rest requires more than 0.5 s of detected stillness and speed
below 0.04 m/s. An accepted external correction clears this reference. A new stable rest
is required before processing another free segment after an external correction.
For a segment of duration T (capped at 10 s), the filter adds covariance for a linearly
growing tilt error and an independent velocity error. The assumed scales are 1 degree,
1 m/s horizontal and 0.3 m/s vertical. These are trial parameters from Demo1.
The horizontal force residual uses the stationary detector's window mean and the estimated
accelerometer bias. It is gated at NIS 13.82 with 0.02 m/s^2 per-axis uncertainty. A rejected
update restores the prior covariance. The gain excludes direct vertical rotation.
The sensor window overlaps propagation data, so covariance calibration is unverified.
Check motion counts `stop_gravity_accepted` and `stop_gravity_rejected`. Large discrete
position corrections are possible. The replay results in maa-2026-12-15-stop-gravity
describe stops only. Do not infer trajectory accuracy from them.

The thresholds are experimental. Constant velocity can look stationary, particularly after
a bump. Validate against straight cruising, turns and marked stops on new data before changing
the default. See LOG.md record maa-2026-12-15-s3-early-stop for replay results and heading tradeoffs.

## Architecture

```
events (fusion inputs.jsonl envelope, any arrival order)
  -> ReorderBuffer (fusion/reorder.py, hold health.reorder_hold_s; UWB receive time minus uwb.latency_s first)
  -> IMU  : ImuTimeGrid (Pi read time -> S0 sample grid) -> RawImuSample -> IMU stage pipeline (S0 calibration,
            S1 startup at rest, propagation, the stage's own ZUPT/ZARU/NHC)          [inertial.py, filter.py]
  -> UWB  : LocalizationEngine (raptor/UWB: protocol, range pipeline incl. calibration profile, anchor survey,
            solver)  -> UWB-only fix
                     -> fused: the SAME packet's accepted ranges -> range updates (default)
                                                   or its fix -> one 2-D position update (uwb.update=position)
  -> estimate records every health.output_period_s with status VALID / DEGRADED / INVALID and the reasons
```

- `config.py` holds all parameters, with units and the source of each default; `--set section.name=value`.
- `inertial.py` selects the IMU stage. ESKF family (updates possible): `S1_strapdown`, `S2_zupt_zaru`, `S3_nhc`,
  `S3_nhc_zupt_zaru` (default), `S6_deterministic`, all as one `HybridNavigationPipeline` re-moded. IMU-only (no
  error-state interface; refused for `mode=fused`): `S4_heuristic`, `S4_learned`, `S5_fixed`, `S5_learned` (need
  torch and local weights; not in the Pi bundle).
- `filter.py` (`UwbInsFilter`) holds the arena frame, start pose, UWB/floor/external updates, outlier logic, anchor
  health, re-initialisation and the consistency monitor.
- `engine.py` (`UwbInsEngine`) handles event order, time, the UWB front end, status and records. Live, simulated
  live, replay and evaluation all use it.
- `scenarios.py` / `evaluate.py` build the synthetic scenarios and the comparison. `__main__.py` is the command line.

### Measurement models (all through `HybridNavigator.apply_measurement`: chi-square gate, Joseph update, injection)

- **Range** (default), per anchor: `r = |p_tag(t) - a|`, with `p_tag = p + C l_tag + v dt`. Here `dt` is the measurement
  time minus the state time (|dt| <= `uwb.max_time_offset_s`). The Jacobian rows are `H_p = u^T`, `H_v = u^T dt` and
  `H_th = -u^T [C l_tag x]`, so heading becomes observable through the lever arm and through motion. Sigma is
  `uwb.range_sigma_m`. Anchor XYZ, tag height and units come from the arena file. The ranges are those that the
  existing pipeline accepted (status OK, plausible, calibrated if `processing.range_method` says so).
- **Position** (`uwb.update=position`, the existing position-level style): the solver's tag fix (x, y), with sigma
  `max(range_sigma * HDOP, position_sigma_min_m)`, multiplied by `degraded_factor` for a DEGRADED fix.
- **Floor**: the IMU height is held at its start height (planar arena), with sigma `geometry.floor_sigma_m`. It is
  applied with each UWB update.
- **External** (camera / VIO later): `UwbInsFilter.external(t_ns, Measurement)` uses any
  `algorithms.zupt_zaru_ins.eskf.Measurement` over the 15 error states, with the same time rule. No VIO is implemented.

### Robustness

- **Outliers / NLOS**: (1) per-range NIS gate on the prior (`gate_nis_range`, 3 sigma). (2) A joint chi-square test
  (p = 0.999) of the remaining ranges. While it fails, the range with the largest standardised innovation (w-test)
  is removed. (3) If an anchor is rejected in `exclude_after` of its last 2 x `exclude_after` tests, it is excluded,
  but only if the solver residuals of the same packet, standardised with the solver geometry, also blame it (and the
  blame is identifiable, correlation <= 0.9) and 3 anchors stay in use. An excluded anchor is still tested and is
  readmitted after `readmit_after` consistent probes. If it stays excluded beyond `suspect_after_s`, it is reported
  as `suspect_position_or_nlos`.
- **Inconsistent state / anchor mismatch**: if two or more anchors are inconsistent, or the blame points at another
  anchor, for `reset_after` packets while the solver has a FIX, the filter re-initialises the horizontal position.
  Position sigma becomes `reset_sigma_m` and velocity sigma 1 m/s, their correlations are cut, anchor health
  restarts, and the packet's fix is applied. The same happens after `reset_after` packets in a row with every
  measurement rejected.
- **Anchor relocation**: a control event `uwb_ins_arena` (a new survey) replaces the UWB engine and the anchor
  health. The filter state is kept.
- **Dropouts**: the filter coasts on the IMU and reports `uwb_outage`. Status becomes INVALID when the position sigma
  exceeds `health.max_position_sigma_m`.
- **Time**: one Pi monotonic clock for both sensors (existing readers). UWB latency is compensated before ordering.
  Packets later than the reorder hold are dropped and counted (`late_input` event); they are never applied out of
  order. Jittered Pi IMU read times are mapped to the S0 whole-period grid (`ImuTimeGrid`: error < 0.75 period;
  duplicate reads dropped, gaps kept).
- **Covariance**: `uwb.bias_floor_m` keeps the horizontal position sigma at or above the assumed constant per-anchor
  range bias. Without it, repeated white-noise updates at rest made the filter overconfident (synthetic static
  NEES/2 4.25, now 1.30). A sliding window of range NIS is reported as consistent / optimistic / pessimistic;
  optimistic degrades the status.
- **Initial pose**: `--start manual` uses a measured TAG position (sigma `init.position_sigma_m`). `--start uwb` uses
  the mean of `init.uwb_min_fixes` FIX records at rest (spread check). `--start unknown` uses the arena centre
  (sigma 3 m) and needs UWB. The heading is always given, with `--yaw-sigma` up to `init.max_yaw_sigma_deg` = 45 deg.
  Larger values are refused: a linearised ESKF cannot represent them.
- **No double counting**: the IMU enters only through propagation and the stage's own pseudo-measurements. A packet
  is used once, as ranges OR as a fix, never both. The UWB-only fix is never fed back. IMU-only never sees UWB.

## Status

| status | meaning |
|---|---|
| VALID | fused, recent UWB update, position sigma <= 0.25 m, heading sigma <= 10 deg, innovations consistent, all anchors ok |
| DEGRADED | usable with care; the reasons say why (IMU-only dead reckoning, UWB outage, heading not yet observed, anchor excluded / suspect, optimistic innovations, 3-anchor fix) |
| INVALID | no navigation position: IMU startup (or failed startup: restart at rest), position sigma > 1 m, IMU stale, filter failed, UWB-only without a fix. The browser may show a fresh finite estimate in red for diagnostics only; it never enters valid trails. |

## Commands (from `MehmetAliAkinci/`; on the Pi from the unpacked folder, `python3`)

```
python -m fusion.uwb_ins params   [--set uwb.update=position ...]          # resolved configuration
python -m fusion.uwb_ins simulate dynamic --trajectory 0 --speed 1          # simulated live (synthetic, real time)
python -m fusion.uwb_ins replay   fusion/data/sessions/<session> [--mode fused|imu_only|uwb_only] [--out FILE]
python -m fusion.uwb_ins replay   <raptor/IMU raw recording> --arena FILE --mode imu_only --start manual --x0 0 --y0 0
python -m fusion.uwb_ins live     --start manual --x0 X --y0 Y --yaw0 DEG [--mode ...] [--set ...]   # Pi
python -m fusion.uwb_ins evaluate [--count 12] [--workers 4]                # results/ (about 3 min on the PC)
python -m fusion.uwb_ins pack     uwb_ins_deploy.tar.gz                     # Pi bundle (local file only)
python fusion/uwb_ins/live_smoke.py 45 OUT_DIR                              # offline smoke test of `live` (fakes)
python -m unittest fusion.tests.test_uwb_ins                                # 21 tests, about 1 min
```

`live` writes `data/uwb_ins/<time>/` with `inputs.jsonl` (raw events), `outputs.jsonl`, `arena.yaml` and
`config.json`. `replay` of that folder uses the recorded configuration and start, and reproduces the records exactly
(checked offline with `live_smoke.py`).

## Browser page (live localization page, `fusion_live.ps1`)

Since 2026-12-14 the existing page runs this engine: `ekf.engine=uwb_ins` (set by `fusion_cli.py live / station /
record`; `demo` and old sessions keep the planar EKF). `gui_core.UwbInsCore` keeps the page runtime (anchor editing,
map, recording, review) and publishes three independent tracks: `uwb` (existing solver), `imu` (IMU-only engine),
`fused` (ESKF). Estimator selection follows `fusion/GUI_CONTRACT.md`; default S3 `nhc_zupt_zaru`; S4/S5 drive only the IMU-only
track and appear only where torch / their modules exist (not in the Pi bundle). The start needs 30 s at rest.

```powershell
cd MehmetAliAkinci\fusion
.\fusion_live.ps1                                  # PC page http://127.0.0.1:8090/, estimators on the Pi
.\fusion_live.ps1 -Set 'ekf.engine=planar'         # the previous planar EKF
python fusion_cli.py review                         # recorded sessions, http://127.0.0.1:8091/
```

## Raspberry Pi deployment (not performed yet)

1. On the PC: `python -m fusion.uwb_ins pack uwb_ins_deploy.tar.gz` (about 190 files, 0.44 MB; no data, no weights).
2. Copy it: `scp -i $HOME\.ssh\raptor_logger uwb_ins_deploy.tar.gz <user>@<pi>:~/`. Use the address and key from
   `fusion_live.ps1`.
3. On the Pi: `mkdir -p ~/raptor/uwb_ins_root && tar xzf ~/uwb_ins_deploy.tar.gz -C ~/raptor/uwb_ins_root`. This
   folder is separate from `raptor/fusion_root`, which the live map page uses.
4. Dependencies: `python3-numpy python3-yaml python3-serial python3-smbus` (the `fusion/` live system already needs
   them). Check with `python3 -m fusion.uwb_ins params`.
5. Stop any other reader of the serial port or the IMU: `.\fusion_live.ps1 -Stop` and `..\raptor\UWB\live_map.ps1
   -Stop` on the PC.
6. Run it: `cd ~/raptor/uwb_ins_root && python3 -m fusion.uwb_ins live --start manual --x0 X --y0 Y --yaw0 DEG`.
   This uses `raptor/UWB/config/arena_live.yaml` from the bundle; give `--arena` for another file.
7. Copy `~/raptor/uwb_ins_root/data/uwb_ins/<time>/` back to the PC and replay it there.

## Physical test instructions (to be done; nothing here has been run)

Common to every test: measure the IMU-to-tag lever arm and set `--set geometry.tag_lever_arm_m=[f,l,u]`. Survey the
anchors (x, y, z) into `arena_live.yaml` (committed version: A2-A4 TODO; the local copy has values whose survey
accuracy is not recorded). Keep the robot still for **35 s** after the
start (the S0/S1 window is 30 s; the event `started` confirms it). Mark the start point and heading on the floor and
record them as `--x0 --y0 --yaw0`. Before every test, check that the UWB ranges are not `SYNC_LOST`: all three
2026-12-10 sessions had no valid range.

| # | test | procedure | pass evidence (record, do not assume) |
|---|---|---|---|
| P1 | static | 5 min still at a measured floor point | fused VALID; tag error vs. the tape point; NIS state consistent; UWB-only spread |
| P2 | straight line | push 3-5 m to a marked end point, stop 10 s | end error vs. tape (fused, UWB-only, IMU-only), heading convergence |
| P3 | closed loop | rectangle back to the start mark | return error; heading sigma falls below 10 deg after the first turn |
| P4 | dropout | cover / unplug the tag 10 s while moving | `uwb_outage` reported; error at re-acquisition; recovery time |
| P5 | NLOS | a person / metal plate blocks one anchor for 10-20 s | that anchor gated / excluded and readmitted; no reset storm |
| P6 | anchor moved | move one anchor 0.5 m during a run, then re-survey | exclusion or reset reported; error after the re-survey |
| P7 | timing | 10 min stationary + moving | `imu_time_grid` dropped / gaps, `late_input` count, PC vs. Pi latency (summary line) |

Only tape / floor-mark positions are ground truth. Intermediate positions of a hand-pushed run are not.

## Decisions

**Decision (2026-12-14, maa-2026-12-14-default-zupt-zaru-startup-norm, supersedes the default below):** the default is
`S3_nhc_zupt_zaru`, and for it the stationary detector takes its norm reference from the at-rest startup window
(`inertial.STARTUP_NORM`, existing `detector.norm_reference=startup`; thresholds unchanged). **Alternatives considered:**
keep S3 NHC-only; widen the detector thresholds. **Reason:** on the live robot profile B gives |f| ~ 9.90 m/s^2 at rest, so
the 0.042 m/s^2 norm test against 9.80665 never passed; S3 NHC-only showed 0 % stationary and 40+ cm/s false speed at rest.
Replay of `sondeneme1` (130 s, IMU-only): rest speed median 1.788 -> 0.006 m/s, no ZUPT/ZARU on moving samples.

**Decision:** S3 NHC-only through the S6 interface (`configs/ins/hybrid_ins_s3_nhc.yaml`) is the default propagation
model; S1, S2, S3+ZUPT/ZARU and S6 are selectable ESKF alternatives; S4/S5 are IMU-only alternatives.
**Alternatives considered:** S3 combined; S6 deterministic; S4/S5 learned. **Reason:** decision of the S6 report
(S6 failed covariance consistency; S3 NHC-only is the consistent core). The fused dynamic ablation agrees: S3
NHC-only median RMSE 0.033 m, NEES/2 0.82, no resets; S2 and S3+ZUPT/ZARU cause resets (50 and 12). Limitation:
without ZUPT, S3 NHC-only drifts at standstill when UWB is absent (IMUSTATICV1: 6.1 km in 10 min, flagged INVALID).

**Decision:** direct range updates are the default; position-level updates are selectable.
**Alternatives considered:** position-level fusion of the solver fix (existing `fusion/` style). **Reason:** on
identical synthetic inputs the two are equal under clean UWB (dynamic 0.033 vs. 0.032 m). With faults, ranges win:
NLOS 0.039 vs. 0.155 m (NEES/2 0.84 vs. 11.8), anchor relocation 0.034 vs. 0.232 m. Single bad anchors can be
isolated only at range level. Position updates are slightly better under random packet loss (0.055 vs. 0.061 m).

**Decision:** the filter's own state frame is the arena frame. The start pose is applied at the first navigation
epoch by rotating and translating the IMU stage's nominal state; the S4/S5 IMU-only outputs get a rigid transform.
**Alternatives considered:** a separate arena transform outside the filter. **Reason:** UWB updates must be
expressed in the filter state; one frame avoids a second, unmodelled transform.

**Decision:** horizontal covariance floor `uwb.bias_floor_m = 0.03 m`. **Alternatives considered:** augment
per-anchor bias states. **Reason:** that is a smaller change inside the reused 15-state ESKF. It removed the
overconfidence measured on the synthetic static case (NEES/2 4.25 to 1.30). The value is assumed, not measured.

**Decision:** an anchor is excluded only when the state-independent solver residuals also blame it; otherwise the
state is re-initialised. **Alternatives considered:** innovation-only exclusion. **Reason:** with a mis-surveyed
anchor, innovation-only exclusion removed a correct anchor and kept the error (synthetic H03 RMSE 0.99 m before,
0.38 m after).

## Known limitations

- The 2026-12-10 sessions fail
  the 30 s S0/S1 startup window, because the device moved, and contain only `SYNC_LOST` ranges.
- `anchor_mismatch` (a constant mis-survey of 0.5 m) is detected only partly: median RMSE 0.102 m vs. 0.147 m
  UWB-only, NEES/2 7.3 (overconfident), 10 resets over 12 trajectories. A survey error that is constant in time
  cannot be told apart from a state error at a single position: re-survey the anchors (P6).
- With profile A, or with S3 NHC-only at standstill without UWB, heading and position drift fast. The status
  reports it.
- The 30 s rest at every start is a requirement of the reused IMU stages, not of the fusion.
- Latency on the PC: mean 0.17-0.31 ms per IMU sample and 0.6-1.4 ms per UWB packet (varies between runs). Not measured on the Pi.
- S4/S5 need torch and local weights. They are excluded from the Pi bundle and were not run in the evaluation.
