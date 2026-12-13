# NHC-aided ESKF (stage S3): continuation handoff

Status on 2026-12-13 (updated after S3.2): **Stage 3 is complete for the offline scope** (synthetic evaluation,
static and hand-rotation recordings, simulated live). It is NOT validated on a moving robot and NOT measured on the
Raspberry Pi. Records: `MehmetAliAkinci/LOG.md`, IDs `maa-2026-12-13-nhc-core-s3-1` (S3.1) and
`maa-2026-12-13-nhc-s3-2-complete` (S3.2). Current documentation: [README.md](README.md); evaluation:
`results/nhc_ins/report.md`.

Sections 1 - 9 below are the S3.1 handoff, kept as written. Section 10 records how each S3.2 item was closed and
what changed relative to sections 1 - 9 (configuration values, interfaces, known issues).

## 1. Implementation status

Done in S3.1:

- NHC pseudo-measurement with an analytical Jacobian, on the S2 15-state ESKF (`measurement.py`).
- Lateral (body y) and vertical (body z) constraints, enabled independently. Body x (forward) is never constrained.
- Optional IMU-to-constraint-point lever arm (`w x l`), with the matching bias Jacobian. Gyro white noise enters R
  through the lever arm.
- Configurable constraint sigmas, update interval, R inflation for correlated epochs, and chi-square gate by
  probability (1 or 2 dof).
- Scheduling: `always`, or `defer_to_zupt` (skip while the S2 detector reports STATIONARY and ZUPT is enabled).
- Causal validity checks on the current sample: yaw rate, roll/pitch rate, specific-force norm deviation. A failing
  epoch is skipped and counted per reason.
- Correction injection and covariance reset reuse the S2 path (`AidedNavigator._inject`, `ErrorStateUpdater.reset`).
- The covariance model is a replaceable callable (`nhc_covariance=`), as the extension point for S3.2 adaptive R.
- Modes: `nhc`, `nhc_zupt`, `nhc_zaru`, `nhc_zupt_zaru` (default). The S2 modes `baseline`, `zupt`, `zaru` and
  `combined` run with NHC off.
- Output columns `nhc_result`, `nhc_nis`, `nhc_v{x,y,z}_body_m_s` are appended to the S2 header. Run metadata gains an
  `nhc` block.
- 18 focused deterministic tests (`tests/test_nhc_ins.py`), all passing.

Not done (all S3.2): CLI, replay or evaluation scripts, real-data runs, tuning, adaptive R, ablation tables,
Monte Carlo, benchmarks, live/simulated-live checks, results directory, and final documentation.

## 2. Files

Created:

- `algorithms/nhc_ins/__init__.py`: public API.
- `algorithms/nhc_ins/measurement.py`: `constraint_velocity`, `jacobian`, `nhc_measurement`.
- `algorithms/nhc_ins/config.py`: `NhcConfig`, `NhcInsConfig`, `load_config`, `MODES`, `chi2_quantile`.
- `algorithms/nhc_ins/navigator.py`: `NhcNavigator`, `NhcNavigationPipeline`, `NhcNavOutput`,
  `constant_covariance`, `NHC_HEADER`.
- `algorithms/nhc_ins/HANDOFF.md`: this file.
- `configs/ins/nhc_ins.yaml`: status `experimental`, version 0.1.0.
- `tests/test_nhc_ins.py`.

Modified:

- `algorithms/zupt_zaru_ins/navigator.py`: `_after_propagation` is split. A new `_aid(sample) -> bool` hook runs the
  detector, ZUPT and ZARU, and returns whether a correction was injected. `_after_propagation` refreshes the
  propagation memory when `_aid` returns True. This is the same logic in the same order, so the numbers are
  unchanged. The 41 S2 tests and the 6 S2 evaluation tests pass, and the bit-exact S2/S1 comparison in
  `tests/test_nhc_ins.py` passes.
- `README.md` (IMU), `RESEARCH.md` (Stage 3 status), `LOG.md` (IMU) and `MehmetAliAkinci/LOG.md`.

Unchanged: the S1 code, the S2 detector, eskf, config and cli, all configuration files except the new one, raw
datasets, calibration profiles, and results.

## 3. Mathematical conventions

- Navigation frame N: local level, z up. Body frame B: x forward, y left, z up. B is the output of the S1 mounting
  transform (sensor to body). The identity mounting and the zero lever arm are **unverified experimental
  assumptions**.
- `C = R_NB = quat.to_matrix(q_nav_body)`, and `v_B = C^T v_N`.
- The error state follows the S2 `eskf.py` convention: `dx = [dp, dv, dtheta, dbg, dba]`, the true value minus the
  estimate. Attitude uses a GLOBAL (left) perturbation, `C_true = (I + [dtheta x]) C`. The rate is
  `w_true = w_B - dbg - n_g`, with `w_B = w_cal - bg_ins`.
- Constraint-point velocity: `v_c = C^T v_N + w_B x l_B`, where `l_B` is the constraint point relative to the IMU.
- Linearization: `v_c,true = v_c + C^T dv + C^T [v_N x] dtheta + [l x] dbg + [l x] n_g`.
- Jacobian, with columns ordered `dp | dv | dtheta | dbg | dba`:
  `H_full = [0 | C^T | C^T [v_N x] | [l x] | 0]`.
- Measurement for the enabled axes A (a subset of {1 lateral, 2 vertical}):
  - `z = 0`, `h = v_c[A]`, `r = -v_c[A]`, `H = H_full[A]`;
  - `R = R_c * inflation + ([l x] (Sg/dt) [l x]^T)[A, A]`;
  - `R_c = diag(sigma^2)`;
  - `inflation = max(1, correlation_time_s / interval_s)`.
- Update: the S2 Joseph form. Gate: `NIS > chi2_quantile(gate_probability, dof)`.
- Injection: `q <- Exp(dtheta) q`, followed by the reset `P <- G P G^T`, `G_theta = I + 1/2 [dtheta x]` (S2).
- The tests verify every Jacobian block against central finite differences (`dtheta` through `Exp(dtheta) q`, so
  the attitude convention itself is tested). The lever-arm term is checked against rigid-body truth.

## 4. Configuration (`configs/ins/nhc_ins.yaml`, `format: raptor-imu-nhc-ins-config/1`)

| Key | Default | Meaning |
|---|---|---|
| `aided_config` | `configs/ins/zupt_zaru_ins.yaml` | S2 configuration (detector, ZUPT, ZARU, bias treatment), loaded unchanged |
| `mode` | `nhc_zupt_zaru` | see `config.MODES` |
| `nhc.lateral.enabled` / `.sigma_m_s` | true / 0.05 | body-y constraint |
| `nhc.vertical.enabled` / `.sigma_m_s` | true / 0.05 | body-z constraint |
| `nhc.update_interval_s` | 0.1 | one epoch every 10 samples at 100 Hz |
| `nhc.correlation_time_s` | 0.1 | R inflation `max(1, tau / interval)`; currently 1 |
| `nhc.gate_probability` | 0.9999 | 1 dof gives 15.14, 2 dof gives 18.42; `off` disables |
| `nhc.lever_arm_m` | [0, 0, 0] | constraint point relative to the IMU, body frame, m (UNVERIFIED) |
| `nhc.schedule` | `defer_to_zupt` | or `always` |
| `nhc.validity.max_yaw_rate_deg_s` | 90 | `off` disables (UNVALIDATED placeholder) |
| `nhc.validity.max_roll_pitch_rate_deg_s` | 20 | `off` disables (placeholder) |
| `nhc.validity.max_accel_norm_deviation_m_s2` | 2.0 | `off` disables (placeholder) |

Programmatic overrides: `load_config(mode=...)`, `cfg.with_mode(m)` and `cfg.with_nhc(**fields)`. The overrides
re-validate the configuration and clear the hash. Profile B is the default through the S1 base configuration.
Profile C stays experimental and is not touched.

## 5. Interfaces and integration points

- `NhcNavigationPipeline(profile, mounting=None, config=None, *, covariance, noise_model, detector, update_sink,
  nhc_covariance, period_ns, ...)` has the same `process(raw)` interface as the S1/S2 pipelines and returns
  `NhcNavOutput` or None.
- `NhcNavigator._aid(sample)` calls the S2 `_aid` and then `_nhc_epoch`. `_skip_reason(w, f)` holds the schedule and
  validity checks; S3.2 extends this method for detector improvements.
- Adaptive covariance (S3.2) can be any callable `f(nhc_cfg, interval_s, v_c, w_B, f_B) -> (m x m)` passed as
  `nhc_covariance=`. Its name is recorded in the metadata `nhc.covariance_model`.
- `update_sink` receives every NHC `UpdateResult` (name `"nhc"`). Skipped epochs are not sent to it; they appear
  only in the output column and in `navigator.nhc_skips`.
- Counters are in `navigator.aid_counts` (`nhc_due`, `nhc_accepted`, `nhc_rejected`, `nhc_skipped`) and
  `navigator.updater.summary()["updates"]["nhc"]` (NIS statistics).
- S2 tools that can be reused for S3.2: `analysis/aided_evaluation/` (synthetic scenarios, `navigate`, replay
  helpers) and `algorithms/zupt_zaru_ins/cli.py`. Neither knows the NHC modes yet.

## 6. Tests

Completed: `python -m unittest tests.test_nhc_ins` ran 18 tests in about 14 s, all OK:

- Measurement residuals: zero for straight motion along x, nonzero for a side slip.
- Body-frame transform: `v_B = C^T v_N` under a random attitude.
- Jacobian against central finite differences, for every block, with and without a lever arm.
- Lever arm against rigid-body velocity under pure rotation.
- Lateral and vertical isolation: a single-axis H and R, and a lateral-only update leaving vertical unchanged.
- Gating: rejection leaves P and the state unchanged. The chi-square quantiles are checked.
- Injection and covariance reset through the S2 `_inject`; P stays PSD.
- Straight, curved and in-place rotation synthetic motion: lateral velocity error bounded, no false NHC rejection
  on a clean run.
- Validity skips: yaw rate and specific-force norm.
- With NHC disabled, the output matches S2 for every S2 mode and matches S1 (baseline) bit for bit.
- Configuration rejects unknown keys, a mode with no axis enabled, and a gate probability of 1 or more.

Also run after the S2 refactor: `tests.test_zupt_zaru_detector`, `test_zupt_zaru_eskf` and
`test_zupt_zaru_pipeline` (41 OK), and `tests.test_zupt_zaru_evaluation` (6 OK).

Not run in S3.1, on purpose: the full `unittest discover` suite, the long recordings, Monte Carlo runs and
benchmarks.

## 7. Known issues and unresolved decisions

- The sigmas (0.05 m/s), the validity thresholds and the correlation time are untuned placeholders.
- With an injected lateral accelerometer bias of 0.03 m/s^2 on a straight path, the lateral velocity error stays
  bounded (about 0.07 m/s), but the bias is only partly observable. A forward-axis bias appears in
  `ba_ins[0]` after the turn: this is coupling through attitude, not a bug. S3.2 must quantify it with NEES / NIS
  over Monte Carlo runs.
- The S3.1 velocity NEES probe showed a transient NEES of about 69 two seconds after the start, falling below 8 by
  4 s. The likely cause is unmodelled bias in the first epochs. It was not investigated further.
- Under `defer_to_zupt`, NHC skips stationary epochs only when ZUPT is enabled. In mode `nhc_zaru`, NHC runs
  during stops. That is correct (v ~ 0 satisfies the constraint) but needs to be confirmed on real data.
- No CLI entry point yet. `python -m algorithms.nhc_ins` does not exist.
- The validity check uses the current sample only (causal). There is no hysteresis yet, so the gating can flicker
  during sharp manoeuvres.
- The physical lever arm and mounting of RAPTOR are unmeasured.
- FR mapping: Unverified - Proposal Report mapping pending.

## 8. Commands to resume

From `MehmetAliAkinci/raptor/IMU`:

```bash
python -m unittest tests.test_nhc_ins -v                    # S3.1 focused tests (~14 s)
python -m unittest tests.test_zupt_zaru_detector tests.test_zupt_zaru_eskf tests.test_zupt_zaru_pipeline \
    tests.test_zupt_zaru_evaluation                         # S2 regression (~25 s)
python -c "from algorithms.nhc_ins import load_config; print(load_config().metadata()['nhc'])"
python -m unittest discover -s tests -t .                   # full suite (S3.2 final gate; longer)
```

Minimal programmatic run:

```python
from algorithms.nhc_ins import NhcNavigationPipeline, load_config
from calibration import profiles
pipe = NhcNavigationPipeline(profiles.load_profile("B"), config=load_config(mode="nhc_zupt_zaru"))
```

## 9. S3.2 checklist (remaining work, in order)

1. **Detector and validity improvements:**
   - add hysteresis and a minimum-duration window to the validity checks;
   - detect wheel slip and turning in place from the gyro and specific-force statistics, using the S2 rolling
     windows rather than single samples;
   - flag impacts from specific-force spikes;
   - derive the thresholds from development recordings only, using the S2 partition file.
2. **Adaptive covariance:**
   - implement callables for `nhc_covariance`, for example R that grows with |yaw rate|, with lateral acceleration,
     or with recent NIS;
   - keep the constant model as the default until data justify a change;
   - log the model in the metadata.
3. **Constraint-violation scenarios** (synthetic, labelled):
   - lateral slip, a bump or ramp (vertical violation), skidding during a turn in place;
   - a mounting misalignment (yaw / pitch offset);
   - a wrong lever arm;
   - for each one, check the gate and NIS response and that there is no divergence.
4. **Algorithm ablations**, all modes on the same streams:
   - `baseline`, `zupt`, `zaru`, `combined`, `nhc`, `nhc_zupt`, `nhc_zaru`, `nhc_zupt_zaru`;
   - lateral only, vertical only, both;
   - lever arm on and off;
   - schedule `always` against `defer_to_zupt`;
   - adaptive R against constant R.
5. **Real-data replay:**
   - add NHC modes to the S2 CLI or a new `algorithms/nhc_ins/cli.py`, with replay through
     `analysis/aided_evaluation`;
   - run IMUSTATICV1 and the S2 evaluation partition;
   - verify the raw checksums before and after;
   - note that no robot-motion dataset exists yet, and record that limitation.
6. **Synthetic comparisons:**
   - extend `analysis/aided_evaluation/scenarios.py` with planar robot drives (straight, curves, stops, in-place
     turns);
   - compare against S1 and S2 using the existing metrics.
7. **Monte Carlo consistency:**
   - at least 50 seeds of noise and bias random walk;
   - average NEES and NIS with chi-square bounds;
   - check PSD and symmetry over every run;
   - investigate the early-epoch NEES transient (section 7).
8. **Performance benchmarks:**
   - per-sample cost of the NHC epoch against S2 on the PC;
   - an estimate for the Raspberry Pi (numpy 3x15 update), and whether 10 Hz NHC fits the real-time budget.
9. **Simulated live verification:**
   - run `NhcNavigationPipeline` through the S1/S2 live runner path with the simulated sensor (`tests/helpers.py`
     clock, `algorithms/baseline_ins/live.py`);
   - no Pi deployment.
10. **Full regression suite:**
    - `python -m unittest discover -s tests -t .`;
    - confirm that the S1/S2 results are unchanged (summary hashes).
11. **Final documentation:**
    - `algorithms/nhc_ins/README.md` (mathematics, observability, results, limitations);
    - `results/nhc_ins/` report and manifest;
    - RESEARCH.md Stage 3 marked done only if every item above passes;
    - IMU README (Turkish section), both LOG files;
    - set config status `candidate` only after S3.2 evidence.

## 10. S3.2 completion record (2026-12-13)

Commands (from `raptor/IMU`): `python -m algorithms.nhc_ins evaluate` (all parts, about 35 min; the 5 h ALLAN
replay only with `--include-long`, not run), `python -m unittest discover -s tests -t .` (full suite).

| S3.1 checklist item | outcome |
|---|---|
| 1 detector and validity improvements | S2 detector: optional startup norm reference and bounded `f_ref` adaptation (keys default off; S2 numbers unchanged). NHC validity: optional hold-off (hysteresis). Thresholds tuned on development seeds only. Refinements and hold-off implemented and evaluated, NOT adopted as default (rule-based decision, report section 3). Slip detection from rolling-window statistics was not added: the gate plus the specific-force check were sufficient on the scenarios. |
| 2 adaptive covariance | `InnovationAdaptiveCovariance` (causal, bounded covariance matching), `nhc.adaptive`. Optional, off. |
| 3 constraint-violation scenarios | V1 skid, V2 sideways push, V3 bumps, V4 mounting yaw 2 and 5 deg, C3 pivot with lever arm (`analysis/nhc_evaluation/scenarios.py`, closed-form vehicle kinematics with slip, heave, lever arm and mounting). |
| 4 ablations | 8 modes + lateral only, vertical only, schedule always, no validity, no gate, adaptive R, S2 ZUPT policy, no guard / no recovery, refined detector, all on the same streams (report section 5). Lever arm on/off: C3 scenario plus `scenario_cfg(lever=False)`. |
| 5 real-data replay | `algorithms/nhc_ins/cli.py` replay; IMUSTATICV1 and the 23 registered rotation recordings; raw checksums verified unchanged; S2 output reproduced bit for bit. |
| 6 synthetic comparisons | S1 baseline, S2 combined and all S3 modes on C1 - C3 and V1 - V4 (evaluation seeds 2026121600+). |
| 7 Monte Carlo | 25 runs on the existing S2 seeds (2026121400+, the prompt fixed the S2 seeds; the S3.1 "at least 50" target was not used), oracle and runtime detector, PSD/symmetry per run, early-window NEES. |
| 8 benchmarks | PC only, about 228 us/sample, worst p99 880 us (budget 10 ms). Pi not measured. |
| 9 simulated live | `tests/test_nhc_s32.py::CliAndLive::test_simulated_live_session_replays_bit_for_bit` (live runner, simulated sensor, fake clock; replay of the session gives identical rows). |
| 10 full regression | `python -m unittest discover -s tests -t .` (see LOG for the count); S2 results manifest: 33/33 checksums verify. |
| 11 documentation | README.md, report, RESEARCH, IMU README, both LOG files. Config status `candidate`. |

Changes relative to sections 1 - 9:

- **Early NEES spike (section 7):** cause identified: the S3.1 probe added the accelerometer bias as a step after the
  alignment, which P0 does not model (P0 correlates tilt and horizontal bias for a bias present during the
  alignment). With the P0-consistent bias the maximum velocity NEES is 0.61 (step: 246). No covariance change.
- **New ZUPT policy in the NHC modes:** speed guard 0.2 m/s released after 10 s STATIONARY (`zupt:` section of the
  YAML; `NhcNavigator._zupt`). S2 modes unchanged.
- **Configuration v0.4.0:** sigma 0.02 m/s, yaw-rate check off, specific-force check 0.5 m/s^2, hold-off 0.
- **Interfaces added:** `NhcInsConfig.with_zupt()`, `.with_detector()`; `StationaryDetector.set_norm_reference()`;
  `analysis.aided_evaluation.synthetic_eval.navigate(pipeline_cls=...)`, `consistency.monte_carlo(pipeline_cls=...,
  variants=...)`, `study.Study.pipeline_cls/algorithm`, `Study.rotations(modes=...)` (defaults keep S2 behaviour).
- **S3.1 test adjusted:** `test_lateral_bias_straight_and_curved` pins the S3.1 sigma 0.05 m/s (with 0.02 m/s the
  NHC-only curved run is not better than the baseline under the P0-inconsistent step bias; documented limitation).

Remaining (outside Stage 3 software scope): robot motion recordings with ground truth, mounting and lever-arm
measurement, re-tuning on robot development data, Pi timing and live hardware runs.
