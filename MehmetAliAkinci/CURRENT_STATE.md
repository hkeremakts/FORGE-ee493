# Current state - MehmetAliAkinci (localization, state estimation, sensor fusion)

Updated 2026-12-13. Short pointer file; the record of decisions and evidence is [LOG.md](LOG.md).

## IMU navigation stages (`raptor/IMU/`, roadmap [RESEARCH.md](raptor/IMU/RESEARCH.md))

| stage | status | entry point |
|---|---|---|
| S1 strapdown INS baseline | done (offline; live runner not hardware-validated) | `algorithms/baseline_ins/` |
| S2 ZUPT/ZARU ESKF | done (offline + synthetic; no moving-robot validation) | `algorithms/zupt_zaru_ins/` |
| S3 NHC-aided ESKF | done for the offline scope (synthetic, static and hand-rotation recordings, simulated live); not validated on a moving robot; Pi not measured | `algorithms/nhc_ins/` ([README](raptor/IMU/algorithms/nhc_ins/README.md), [HANDOFF](raptor/IMU/algorithms/nhc_ins/HANDOFF.md), [report](raptor/IMU/results/nhc_ins/report.md)) |
| S4 RINS-W, S5 AI-IMU, hybrids | not started | - |

## Blocking evidence gaps

- No robot motion recordings with ground truth.
- The IMU mounting and the NHC lever arm are not measured.
- No Raspberry Pi timing or live hardware run of S2/S3 (needs authorization).

## Next actions

1. Measure the mounting and the lever arm.
2. Record and partition the robot motion sessions.
3. Re-tune the S3 values on robot development data.
4. Pi deployment, then `scripts/nhc.sh test`, `benchmark` and `live-sim`.

## Validate (from `raptor/IMU`)

```bash
python -m unittest discover -s tests -t .      # 316 tests (4 skipped on a PC with numpy)
python -m algorithms.nhc_ins evaluate          # S3 evaluation, about 25 min
```
