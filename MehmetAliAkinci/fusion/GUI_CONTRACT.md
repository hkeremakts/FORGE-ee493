# Live localization page: data contract with the fusion backend

## Stationary tag display (2026-12-17)

The uwb_ins fused pose keeps the filter coordinates. Optional details.rest_display contains samples and xy (metres, null while collecting). The browser applies xy to the fused readout, trail and marker only, retaining heading. Duruşta sabitle (WGM) defaults on per page load. The switch is locked during statistics capture. Filter and displayed statistics use matching timestamps. A stable display does not imply accurate positioning.

The existing IMU stationary flag gates a 2 s window with at least 7 distinct in-bounds fixes. Weight is proportional to anchor count (capped at four), inverse squared HDOP (floor 1), and 1/(1+(residual_m/0.10)^2), halved for degraded fixes. At least 70% must lie within 12 cm of the weighted geometric median. A replacement must differ by over 15 cm, stay within 5 cm of its candidate for 2 s and exceed the original inlier weight per sample by over 10%. These are experimental heuristics. Motion, disabled UWB, NO_FIX, device reset or timeout discard the lock. No correction is fed into the filter.

Version `raptor.imu_estimator/1` (2026-12-14, branch `mehmetali/localization-gui-update`). GUI side:
`fusion/estimator_ui.py` (checks and view), `fusion/web.py` (status, `/control`, `/imu-estimators`),
`fusion/station.py` (PC link), `fusion/web/index.html` (page). Tests: `fusion/tests/test_estimator_ui.py`.

The page already consumes the existing messages (`arena`, `status`, `pose` from `livemap/state.py`). This contract
adds only what the page needs to show and select the IMU estimator (S1-S6). It does not change estimator
mathematics, the EKF, timing or recording. A backend that does not implement it keeps working: the page says that
S1-S6 cannot be selected and names the algorithm that really runs (`imu.algorithm`, today `tilt` or `strapdown`).

## 1. Status document: `imu_estimator`

On the uwb_ins backend, pose details retain wrapped yaw_deg for compatibility. yaw_unwrapped_deg
accumulates shortest signed heading increments and turn_deg subtracts the requested initial yaw.
These estimates include filter corrections. They are independent per engine and restart with each
experiment. A complete turn can therefore read 360 degrees while the map points forward.
This assumes less than 180 degrees of rotation per engine output. A latched IMU failure
requires a restart and provides no current pose. Old points remain historical only.

The backend adds this object to the runtime status document (`Runtime.status_doc`, published as `type: status`).
All fields are required unless marked optional.

| field | type | meaning |
|---|---|---|
| `contract` | string | exactly `raptor.imu_estimator/1` |
| `supported` | list of `{id, mode}` | the selections this backend can run now (empty list allowed) |
| `active` | `{id, mode}` or null | the estimator that produces the `imu` poses now |
| `requested` | `{id, mode}` or null (optional) | a selection received but not yet in force (e.g. applied at the next start) |
| `state` | string | `idle`, `calibrating`, `initializing`, `running`, `degraded`, `disconnected`, `failed` |
| `simulated` | bool | true when any input or output of the estimator is synthetic |
| `valid` | bool | false when the current IMU estimate must not be used |
| `rate_hz` | number or null (optional) | estimator output rate |
| `text` | string (optional) | one short Turkish line for the operator (max 200 characters shown) |

`{id, mode}` pairs must come from `estimator_ui.CATALOG` (`GET /imu-estimators`):

| id | modes | config (`raptor/IMU/`) |
|---|---|---|
| S1 | `baseline` | `configs/ins/baseline_ins.yaml` |
| S2 | `combined`, `zupt`, `zaru` | `configs/ins/zupt_zaru_ins.yaml` |
| S3 | `nhc` (**recommended**), `nhc_zupt_zaru`, `nhc_zupt`, `nhc_zaru` | `configs/ins/nhc_ins.yaml` |
| S4 | `heuristic`, `learned` | `configs/ins/rins_w.yaml` (torch; learned also weights) |
| S5 | `fixed`, `learned` | `configs/ins/ai_imu.yaml` (learned: local model bundle) |
| S6 | `s3_nhc`, `deterministic` | `configs/ins/hybrid_ins_s3_nhc.yaml`, `configs/ins/hybrid_ins.yaml` |

A block that breaks any rule (wrong version, unknown pair, unknown state, non-boolean flag, negative rate) is shown
as an error and selection is disabled; the page never guesses missing fields.

## 2. Page action: `imu_estimator`

`POST /control {"name": "imu_estimator", "value": {"id": "S3", "mode": "nhc"}}`.

- The page server (`FusionApp.control`) forwards it to `Runtime.control('imu_estimator', {id, mode})` **only** if the
  current status block lists the pair in `supported`; otherwise it answers 400 with the reason. The station (PC)
  forwards to the Pi only while connected.
- The backend must handle the control event in its core (today `FusionCore._control` logs unknown names and
  ignores them, so this contract must be implemented there before `supported` is non-empty).
- The backend decides when the selection takes effect and reports it through `requested` and `active`. The page
  never shows a selection as running until `active` says so.
- No silent fallback: if the backend cannot run the selection it keeps `active` unchanged and explains in `text`
  (or sets `state: failed`). It must never switch to simulated inputs; if it does use them, `simulated: true`.

## 3. Pose messages (`type: pose`, sources `uwb`, `imu`, `fused`)

Unchanged schema. Recognized optional additions in `details`:

| field | meaning on the page |
|---|---|
| `details.simulated: true` (or flag `simulated`) | readout labelled SİMÜLE; in live mode the readout turns red |
| `details.valid: false` | readout shows "geçersiz" even if a position is present |
| `heading` (existing, radians, CCW from arena +x) | shown as `yön` in degrees, (-180, 180] |

`status` keeps its meaning: `FIX` geçerli, `DEGRADED` kısıtlı, `NO_FIX` geçersiz (no position drawn).
Update rate on the page = pose messages per data second over the last 2 s (page side, no backend field needed).

## 4. Page states (what the operator sees)

| condition | source | shown |
|---|---|---|
| page server or Pi not reachable | station link | "Bağlantı yok" (red), estimator "Bilinmiyor" |
| `facts.experiment.phase == calibrating` or `state == calibrating` | backend | "Kalibrasyon: robotu kıpırdatmayın · N s" (amber) |
| `state == initializing` | backend | "Başlatılıyor" (amber) |
| `phase interrupted / failed`, `state failed / disconnected` | backend | red line with the cause |
| pose `DEGRADED` or `state == degraded` | backend | "kısıtlı" (amber) |
| synthetic demo, `simulated: true`, pose marked simulated | backend | "SİMÜLE"; in live mode also a status alert |

## 5. Integration checklist for the backend

1. Fill `status_doc['imu_estimator']` per section 1 on every status snapshot (on the Pi, `LiveApp`).
2. Handle control `imu_estimator` in the core; record it in `inputs.jsonl` like other controls so replay reproduces it.
3. Record `active` (id, mode, config path and version) in `session.json` so review shows what ran.
4. Keep `imu` poses from the active estimator only; mark any synthetic source.
5. Run `python -m unittest fusion.tests.test_estimator_ui` (from `MehmetAliAkinci`); the `FakeBackend` test shows
   the expected block.


## 6. Diagnostic telemetry (2026-12-14)

ESKF pose details advertise `diagnostics_contract: raptor.diagnostics/1`. Fresh finite INVALID
coordinates are carried only in `details.diagnostic_pose` (x/y metres, heading radians); `pose`
remains null, `status=NO_FIX`, `valid=false`. They never enter navigation trails. A missing
contract and missing coordinates on an INVALID message means the running backend cannot supply
that diagnostic; the PC proxy cannot reconstruct it. The page reports this explicitly.

`details.motion` (`raptor.motion/1`) carries the latest IMU sample's detector decision, reason,
flags, statistics and entry thresholds in SI, gyro quiet gate, estimated navigation-frame velocity
(x/y/z m/s), speed, profile, norm reference, sensor timestamp and integration step. ZUPT/ZARU each
report enabled, accepted at this sample, reason and NIS. No update can mean disabled, detector
rejection, or waiting for its update period; it does not necessarily mean innovation rejection.
Cumulative constraint counters cover every IMU sample, including updates between GUI publications.
Stationarity is an IMU heuristic, not independent proof of zero velocity. Unavailable telemetry
is shown as unavailable, never inferred from NO_FIX or from a legacy configuration checkbox.

The station attaches to an existing Pi process without replacing its code. A browser reload or
reattachment does not deploy backend changes. Deployment and Pi restart require authorization;
then verify this contract in `/state` before hardware acceptance.
