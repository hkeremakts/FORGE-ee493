# Current state - MehmetAliAkinci (localization, state estimation, sensor fusion)

Updated 2026-12-14. Short pointer file; the record of decisions and evidence is [LOG.md](LOG.md).

## IMU navigation stages (`raptor/IMU/`, roadmap [RESEARCH.md](raptor/IMU/RESEARCH.md))

| stage | status | entry point |
|---|---|---|
| S1 strapdown INS baseline | done (offline; live runner not hardware-validated) | `algorithms/baseline_ins/` |
| S2 ZUPT/ZARU ESKF | done (offline + synthetic; no moving-robot validation) | `algorithms/zupt_zaru_ins/` |
| S3 NHC-aided ESKF | done for the offline scope (synthetic, static and hand-rotation recordings, simulated live); not validated on a moving robot; Pi not measured | `algorithms/nhc_ins/` ([README](raptor/IMU/algorithms/nhc_ins/README.md), [HANDOFF](raptor/IMU/algorithms/nhc_ins/HANDOFF.md), [report](raptor/IMU/results/nhc_ins/report.md)) |
| S5 AI-IMU dead reckoning | done offline (upstream IEKF reused; causal covariance network trained on synthetic data only; held-out synthetic evaluation, static / hand-rotation replay, simulated live); not validated on a moving robot; Pi not measured; learned beats fixed covariance but not S3 | `algorithms/ai_imu/` ([README](raptor/IMU/algorithms/ai_imu/README.md), [HANDOFF](raptor/IMU/algorithms/ai_imu/HANDOFF.md), [report](raptor/IMU/results/ai_imu/report.md), [model card](raptor/IMU/models/ai_imu/README.md)) |
| S4 RINS-W, S6 hybrids | not started | - |

## Blocking evidence gaps

- No robot motion recordings with ground truth.
- The IMU mounting and the NHC lever arm are not measured.
- No Raspberry Pi timing or live hardware run of S2/S3/S5 (needs authorization).
- S5 weights are local only (`models/ai_imu/`, Git-ignored): upload to the team Google Drive and link them.
- Upstream AI-IMU pretrained KITTI weights are unavailable (dead Dropbox link); KITTI reproduction not done.

## Next actions

1. Measure the mounting and the lever arm.
2. Record and partition the robot motion sessions.
3. Re-tune the S3 values on robot development data; retrain the S5 network on robot sessions split by session.
4. Pi deployment, then `scripts/nhc.sh test`, `benchmark` and `live-sim`.

## Validate (from `raptor/IMU`)

```bash
python -m unittest discover -s tests -t .      # 338 tests (4 skipped on a PC with numpy and torch)
python -m algorithms.nhc_ins evaluate          # S3 evaluation, about 25 min
python -m algorithms.ai_imu evaluate           # S5 evaluation, about 12 min (needs the local model bundle)
```
