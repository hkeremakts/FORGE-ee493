# RINS-W upstream provenance

Paper: M. Brossard, A. Barrau, S. Bonnabel, "RINS-W: Robust Inertial Navigation System on Wheels", IROS 2019,
arXiv:1903.02210. Code: https://github.com/mbrossar/RINS-W, commit
`35fa92c14e8e5076ed9f0c9b860b165a260eeb62` (2020-08-08, latest at import on 2026-12-13). License: MIT
(Copyright (c) 2020 Martin Brossard), kept in `upstream/LICENSE`.

## Vendored files (`upstream/`)

| file | upstream sha256 | role |
|---|---|---|
| `src/iekf.py` | 227cdd62168203197769cc20a41d75ec7c9c086a682138ee33cd1a98631ccccb | BaseIEKF: invariant EKF, propagation, pseudo-measurement update |
| `src/networks.py` | 5ca9c204f4b169325857b49e14b0cc9cacb3ecdd3bd156e474b3e996c00fb70b | IMUNet (dilated causal CNN zero-velocity detector), BBBNet |
| `src/lie_algebra.py` | fe83f2ccb29945446fcb15e8c6f37711b5faf7d786762dec13a7e1a124704c0e | batch SO(3) (used by losses.py) |
| `src/utils.py` | d1f861440a535249f3b9a447b5743866dec91bdd02e740058c2cd89064c52d8b | batched matrix helpers |
| `src/losses.py` | 1f317ad88263cff55cb679888a73d12af6202f5990672a5232ff39c8673af8da | detector loss (kept for S4.2 training) |
| `LICENSE` | 5d761b28c6752817788e12254c158434570bb8b9c97edbe7d4ad06c57e8e6fbc | MIT |

Not vendored: `src/dataset.py`, `src/learning.py`, `main_*.py` (KAIST data loaders and the training loop; S4.2
writes a RAPTOR loader instead), `data/`, `results/` (data and weights, see below).

## Modifications

`upstream/upstream.patch` is the complete diff against the upstream files (both sides with trailing whitespace
stripped; that is the only other change). Every functional edit is marked `[RAPTOR]` in the code:

- imports made package-relative (`from src.x` -> `from .x`);
- matplotlib imports removed (plotting is not used; keeps the Pi install small); termcolor made optional;
- `torch.solve` -> `torch.linalg.solve` (removed in torch 1.13); `torch.cross` -> `torch.linalg.cross`;
- `.cuda()` calls in the code paths used here -> CPU / device of the existing tensor (the Pi has no GPU);
- `lie_algebra.py`: `ordering is 'xyzw'` -> `==` (string identity comparison, a latent bug);
- `losses.py`: positive-class weight created on the CPU;
- `iekf.py` `SO3.from_2vectors` (S4.2, LOG `maa-2026-12-13-rins-w-s4-2`): upstream `Id + W + (1-c)/s^2 W^2` is 0/0 =
  NaN for parallel vectors (exactly level gravity) and loses precision when nearly parallel, and the formula cannot
  represent a half turn (antiparallel vectors). Replaced by the algebraically identical `Id + W + W^2/(1+c)` (no
  division by `s^2`), with a half turn about an axis normal to `v1` first when `1 + c < 1e-6`. Same rotation as
  upstream wherever upstream is finite (regression tests in `tests/test_rins_w.py`).

The filter equations, the network architectures and all hyperparameters are unchanged (apart from that
numerically safe form of the same rotation). RAPTOR code wraps the
upstream classes instead of editing them (`filter.py`, `detector.py`, `navigator.py`).

## Upstream weights

| artifact | sha256 | size | status for RAPTOR |
|---|---|---|---|
| `results/Kaist/2020_08_06_14_17_25/weights.pt` (IMUNet, 77,139 parameters) | 82b0a16b16f591baa61a1e92f3dac417491f0f0798fb674fbca469d19dbed4ea | 314,827 B | **incompatible, refused**: 9 inputs (gyro, accelerometer and magnetometer of an Xsens MTi-300), trained on KAIST Urban cars. The MPU6500 has no magnetometer. |
| BBBNet (covariance network) | - | - | **not released**: the upstream test script creates it untrained, which gives constant pseudo-measurement standard deviations (1, 2, 3) m/s. RAPTOR uses that same untrained network with its own constants (S4.2: 1, 1, 1 m/s, tuned on synthetic development data). |

No weights are committed to this repository. The S4.2 pilot RAPTOR IMUNet (synthetic training only) is stored
outside Git; its model card, normalisation and SHA-256 sums are in `results/rins_w/`. `detector.KNOWN_UPSTREAM_WEIGHTS` recognises the KAIST file by
hash and `python -m algorithms.rins_w check-weights FILE` reports it as incompatible (exit 2).

## 2026-12-14 independent covariance correction

`filter.py:StreamingIEKF.standard_covariance` now uses negative skew matrices for velocity and position in the invariant-to-additive Jacobian. The upstream state retraction is left multiplicative: `Exp(dtheta) p = p - [p] dtheta` to first order. Upstream dump's positive signs are inconsistent with that retraction. A finite-difference test of `state_update` with a dense covariance verifies the corrected mapping. Internal P, state propagation and updates are unchanged; historical exported sigmas/NEES require reinterpretation. This is a wrapper correction, not an edit to vendored upstream sources. Record: `maa-2026-12-14-unified-s1-s5-review`.
