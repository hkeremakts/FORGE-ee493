# Hybrid IMU-only error-state INS (stage S6)

Status 2026-12-14: **experimental**, offline and synthetic only. Not validated on a moving robot; Raspberry Pi not
measured. Evaluation: [results/hybrid_ins/report.md](../../results/hybrid_ins/report.md). Continuation:
[HANDOFF.md](HANDOFF.md).

## What it is

The S3 NHC/ZUPT/ZARU error-state INS (`algorithms/nhc_ins/`, itself built on the S2 ESKF and the S1 / S0 front end)
with the constraints gated independently:

- ZUPT behind a stop-consistency guard (refuses a ZUPT that contradicts the filter's own speed and velocity variance;
  releases after 30 s of one continuous stationary interval);
- ZARU behind its own gyro-only detector (zero rate does not need zero translation);
- NHC deferred only to an *accepted* ZUPT (never both velocity constraints in one interval);
- optional S5 learned NHC covariance (bounded inflation only) and optional S4 learned stationarity (ZUPT veto only),
  both off by default with counted deterministic fallbacks;
- a fusion interface: `FusionState` (timestamps, p / v / q / biases, 15x15 covariance, validity and reasons,
  constraint status) and `apply_measurement()` for external error-state measurements on the same filter.

Calibration, timestamps, frames, mounting, lever arm, initialization, noise model, propagation, gates, Joseph update,
injection and covariance reset are the S0-S3 code, unchanged. With S3 gating (`nhc_schedule: defer_to_detector`,
`zaru_gate: detector`, `zupt_guard.mode: s3`) the output equals S3 combined bit for bit; the preset
`configs/ins/hybrid_ins_s3_nhc.yaml` equals S3 NHC-only bit for bit.

## Result and recommendation

S6 deterministic passed 9 of 10 predeclared criteria on 24 fresh synthetic trajectories (lower ATE, heading error and
false ZUPTs than both S3 variants) but **failed covariance consistency** (5 trajectories with NEES/dof > 10, S3 NHC-only
0). S3 therefore stays the recommended estimator; for UWB fusion use `configs/ins/hybrid_ins_s3_nhc.yaml` (S3 NHC-only
numerics with the fusion interface). Keep `configs/ins/hybrid_ins.yaml` as the opt-in candidate.

## Files

| file | content |
|---|---|
| `config.py` | strict parser of `configs/ins/hybrid_ins.yaml`; the S3 configuration is the core, loaded unchanged |
| `navigator.py` | `HybridNavigator` (gating) and `HybridNavigationPipeline` (same interface as S1-S3) |
| `learned.py` | bounded learned NHC covariance (S5) and learned ZUPT veto (S4), with fallbacks |
| `interface.py` | `FusionState` and its validity rule |
| `cli.py` | `python -m algorithms.hybrid_ins` commands |

## Commands (from `raptor/IMU`)

```bash
python -m algorithms.hybrid_ins validate [FILE]
python -m algorithms.hybrid_ins show-config
python -m algorithms.hybrid_ins replay RECORDING [--profile B] [--out DIR]
python -m algorithms.hybrid_ins --config configs/ins/hybrid_ins_s3_nhc.yaml replay RECORDING
python -m algorithms.hybrid_ins live --simulate --duration-s 60      # no hardware
python -m algorithms.hybrid_ins benchmark                            # PC latency, synthetic stream
python -m algorithms.hybrid_ins evaluate all --workers 4             # development, validation, previous held-out
python -m unittest tests.test_hybrid_ins -v
```

## Using it in fusion

```python
pipe = HybridNavigationPipeline(profile, config=load_config(path), period_ns=10_000_000)
out = pipe.process(raw)                 # one raw IMU sample
if out is not None:
    s = pipe.fusion_state(out)          # use only if s.valid; s.P is the 15x15 error covariance
nav = pipe.navigator
nav.apply_measurement(Measurement("uwb", z, h, H, R))   # H over (dp dv dtheta dbg dba), at the last sample time
```

The caller aligns the observation time to the last output `t_sensor_ns` and is responsible for its independence from
this IMU. Never average an IMU-derived position with another IMU-derived position.
