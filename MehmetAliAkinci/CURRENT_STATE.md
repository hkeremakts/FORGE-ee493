# Current state - MehmetAliAkinci (localization, state estimation, sensor fusion)

Updated 2026-12-13. Short pointer file; the record of decisions and evidence is [LOG.md](LOG.md).

## IMU navigation stages (`raptor/IMU/`, roadmap [RESEARCH.md](raptor/IMU/RESEARCH.md))

| stage | status | entry point |
|---|---|---|
| S1 strapdown INS baseline | done (offline; live runner not hardware-validated) | `algorithms/baseline_ins/` |
| S2 ZUPT/ZARU ESKF | done (offline + synthetic; no moving-robot validation) | `algorithms/zupt_zaru_ins/` |
| S3 NHC-aided ESKF | done for the offline scope (synthetic, static and hand-rotation recordings, simulated live); not validated on a moving robot; Pi not measured | `algorithms/nhc_ins/` ([README](raptor/IMU/algorithms/nhc_ins/README.md), [HANDOFF](raptor/IMU/algorithms/nhc_ins/HANDOFF.md), [report](raptor/IMU/results/nhc_ins/report.md)) |
| S4 RINS-W | partially implemented (S4.1 integration; S4.2 synthetic pilot): upstream IEKF and IMUNet integrated, causal replay and simulated live; pilot IMUNet trained on synthetic data only and **failed** the acceptance rule, so the labelled heuristic fallback stays the default; pseudo std tuned on synthetic validation data; needs torch; Pi not measured | `algorithms/rins_w/` ([README](raptor/IMU/algorithms/rins_w/README.md), [HANDOFF](raptor/IMU/algorithms/rins_w/HANDOFF.md), [PROVENANCE](raptor/IMU/algorithms/rins_w/PROVENANCE.md), [S4.2 report](raptor/IMU/results/rins_w/report.md)) |
| S5 AI-IMU, hybrids | not started | - |

## Blocking evidence gaps

- No robot motion recordings with ground truth.
- The IMU mounting and the NHC lever arm are not measured.
- No Raspberry Pi timing or live hardware run of S2/S3/S4 (needs authorization); torch not installed on the Pi.
- No labelled stationary/moving RAPTOR data, so no validated RINS-W detector (the S4.2 synthetic pilot did not beat the heuristic).

## Next actions

1. Measure the mounting and the lever arm.
2. Record and partition the robot motion sessions.
3. Re-tune the S3 values on robot development data.
4. Pi deployment, then `scripts/nhc.sh test`, `benchmark` and `live-sim`.
5. S4: retrain the IMUNet detector on labelled robot sessions (tooling in `analysis/rins_w_evaluation/`), re-tune the pseudo-measurement std on robot development data, check the alignment window for rest, time torch on the Pi.

## Validate (from `raptor/IMU`)

```bash
python -m unittest discover -s tests -t .      # full suite (see LOG for the current count)
python -m algorithms.nhc_ins evaluate          # S3 evaluation, about 25 min
python -m unittest tests.test_rins_w tests.test_rins_w_evaluation -v   # S4, 34 tests (need torch)
python -m analysis.rins_w_evaluation evaluate  # S4.2 synthetic evaluation, about 16 min (needs the pilot weights)
```
