# UWB + IMU fusion: replay of local recordings (2026-12-14)

Measured inputs replayed on the PC (Windows 11, Python 3.11.4). No new physical experiment. No dynamic ground truth
exists for any of these recordings; none is invented here.

## 1. Fusion sessions of 2026-12-10 (`fusion/data/sessions/`, Pi, MPU6500 + UWB tag, fusion 0.1.0)

Commands (from `MehmetAliAkinci/`):

```
python -m fusion.uwb_ins replay fusion/data/sessions/<session> --mode fused
python -m fusion.uwb_ins replay fusion/data/sessions/<session> --mode uwb_only
```

| session | IMU samples | UWB packets | fused / imu_only | uwb_only | IMU time grid (dropped, gaps, max error) | PC latency per IMU sample |
|---|---|---|---|---|---|---|
| imu_first_r1_20261210_232417 | 5716 | 285 | INVALID: `imu_startup_failed` | INVALID (every range `SYNC_LOST`) | 0, 0, 6.12 ms | 0.017 ms |
| imu_test2_r1_20261210_234913 | 5819 | 290 | INVALID: `imu_startup_failed` | INVALID (every range `SYNC_LOST`) | 0, 0, 6.80 ms | 0.014 ms |
| imu_test_r1_20261210_234806 | 3160 | 158 | INVALID: `imu_startup_failed` | INVALID (every range `SYNC_LOST`) | 0, 0, 5.13 ms | 0.015 ms |

- Every UWB range of all three sessions has status `SYNC_LOST`: these sessions contain **no usable UWB data**.
- The device moved during the 30 s S0 startup window (reasons: gyro/accel std and deviation exceeded, gravity
  direction changed). Fusion 0.1.0 used a 5 s window; the IMU stages need 30 s at rest (profile B; profile A also
  fails, its S1 window is stationary too). The engine reports this and never publishes a position.
- The Pi read times (jitter about +-2 ms, collisions on the 10 ms grid) are mapped to the S0 sample grid without
  dropping a sample; max read-to-grid error 6.8 ms (bound 7.5 ms).
- Conclusion: these recordings validate only input parsing, timing and the failure reporting. Fusion accuracy on
  real data is **not measured**.

## 2. IMUSTATICV1 (raptor/IMU, 10 min static, MPU6500, 2026-12-12) - IMU-only through the fusion engine

Truth: the sensor did not move (position = start). Command:

```
python -m fusion.uwb_ins replay raptor/IMU/datasets/raw/static/IMUSTATICV1_MPU6500_10M_20261212_214555 \
    --arena raptor/UWB/config/arena_demo.yaml --mode imu_only --set inertial.algorithm=<ALG> \
    --start manual --x0 0 --y0 0 --yaw0 0
```

| inertial.algorithm | final horizontal error | RMS horizontal error | status after start | PC latency mean / p99 |
|---|---|---|---|---|
| S3_nhc (fusion default) | 6142 m | 2859 m | DEGRADED for 20 s, then INVALID (position sigma above 1 m from 50.1 s) | 0.22 / 0.79 ms |
| S3_nhc_zupt_zaru | 0.006 m | 0.001 m | DEGRADED (IMU-only is never VALID) | 0.22 / 0.72 ms |
| S6_deterministic | 0.006 m | 0.001 m | DEGRADED | 0.23 / 0.72 ms |

- S3 NHC-only has no zero-velocity update: at standstill the forward velocity integrates the residual accelerometer
  error unbounded. The status logic flags it (INVALID once the position sigma exceeds `health.max_position_sigma_m`).
- In fused operation UWB bounds this drift; during long UWB outages at standstill, the default estimator
  degrades quickly. See README section "Known limitations".
- Raw data are local (`raptor/IMU/datasets/manifest.json` holds the checksums); not reproducible from a fresh clone.
