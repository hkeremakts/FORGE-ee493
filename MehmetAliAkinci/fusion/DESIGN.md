# UWB + IMU fusion: design record

English project record. Usage is in [README.md](README.md) (Turkish).

## 1. Architecture

```text
 Pi (acquisition and estimation)                                        PC browser
 IMU reader thread (imu_odometry/live.py MPU) --\
 UWB reader thread (SerialSource, the only      --+-> Inbox (bounded) -> estimator thread -> Hub -> page
   reader and parser of the tag's serial port)  /        drop+count       FusionCore           (bounded per
 page controls (HTTP thread) -------------------/                          |                    browser)
                                                                           +-> SessionWriter thread -> disk
```

- Reading, timing, estimation, recording and display are separate. Readers only read, timestamp and emit;
  `Inbox.emit` never blocks (a full inbox drops the event and counts it by kind). The session writer has
  its own bounded queue and thread, and counts dropped lines. The browser hub keeps a bounded queue per
  browser and drops the oldest message for a stalled browser (existing livemap behaviour).
- Live, replay and demo run the same `FusionCore`. The core reads no clock and never sleeps; its results
  depend only on the input events and their arrival order.
- Reused without copying: `communication` (serial link, the single packet parser), `localization`
  (`LocalizationEngine`), `ranging` (range calibration), `livemap` (`LiveMap`, `UwbEstimator`, `Hub`,
  `MapServer`, `pose_message`, `arena_message`) and `imu_odometry` (`MPU` driver, `odometry`). The adapters
  are `fusion/uwb_adapter.py` (LiveMap on the fusion clock, keeps the last fix record, adds `hdop` and
  `anchors_used` to the message details) and `fusion/sensors.py`.

## 2. Time base

All estimation times are integer nanoseconds of `time.monotonic_ns()` on the acquisition computer.
The wall clock names sessions and is shown to people; it never enters an integration step.

| stream | sensor time | effective time `t_ns` | `time_source` |
|---|---|---|---|
| IMU (MPU6500, I2C) | none | midpoint of the block read minus `timing.imu_latency_s` (default 0) | `pi_monotonic_read_midpoint` |
| UWB (tag report, USB serial) | `device_time_ms`: tag clock, uint32 ms, stored raw, not mapped | Pi receive time minus `timing.uwb_latency_s` (default 0) | `pi_monotonic_receive` |
| page control | none | Pi receive time | `pi_monotonic_receive` |

- **Decision:** Use receive/read times on the Pi clock, with optional fixed latency corrections that default
  to 0 and are labelled "not measured". **Alternatives considered:** map the tag clock to the Pi clock with a
  minimum-offset or drift estimator; correct the MPU low-pass group delay from the datasheet. **Reason:** One
  clock is simple and robust for the first field day. The latency between ranging and USB receive is not
  measured, so assuming one would present an unmeasured value as known. The raw tag clock is stored, and the
  page shows the receive jitter (`uwb_receive_jitter_ms`: spread of receive ms - device ms over the last 50
  packets), so a mapping can be added later from recorded data.
- The MPU's own filter delay (about 11.8 ms accelerometer at A_DLPF_CFG 3 and 5.9 ms gyro at DLPF_CFG 3,
  MPU-6500 datasheet values quoted in `imu_odometry/live.py`) is known but not corrected.

### Ordering, late, duplicate and jumping data

`reorder.ReorderBuffer` holds each event until its time is at most `newest time seen - timing.reorder_hold_s`
(0.15 s) and releases events in time order (ties: control, link, IMU, UWB, display, then arrival).

| case | policy |
|---|---|
| out of order by less than the hold | sorted, processed in time order |
| late (older than the last processed event) | IMU: rejected. UWB: still shown and recorded as UWB-only, rejected by the fusion. Controls and link events: applied at once. All counted (`late_*`) |
| IMU duplicate sequence, or same time as the previous sample | rejected (`duplicate_sequence`, `time_not_increasing`) |
| IMU dt above `timing.imu_gap_s` (0.05 s) | counted as a gap and recorded as an event |
| UWB duplicate tag sequence, tag restart | handled by the existing `LocalizationEngine` sequence tracker |
| no input for `timing.tick_s` (live only) | a tick event releases held events; ticks are logged so replay does the same |

- **Decision:** bounded re-ordering with rejection of late data, no state history and re-propagation.
  **Alternatives considered:** keep a history of filter states and re-run the IMU steps after a delayed UWB
  measurement. **Reason:** With receive-time stamping, the only delay between the two reader threads is
  thread scheduling (milliseconds), far below the 0.15 s hold. The buffer makes the order a function of the
  event times and arrival order only, so replay is exact. Limit: a latency correction must stay below the
  hold (`config.TimingParams.check` refuses larger values); larger delays would all arrive late and be
  counted, not silently applied at the wrong time.

## 3. Recording and replay

Folder layout and fields: [README.md](README.md#oturum-klasörü). Key properties:

- `inputs.jsonl` holds every input in the order the estimator thread received it, with `arrival` and
  `session` ids, the producer's `seq`, `t_ns`, `t_recv_ns`, `time_source` and `latency_corr_ns`. IMU values
  are the driver's g and deg/s (exact multiples of 1/16384 g and 1/131 deg/s, so the raw counts are
  recoverable). UWB packets are stored as parsed by `communication.protocol`; the unparsed bytes, including
  rejected lines and firmware messages, are in `uwb_serial_raw.log`.
- A new session starts a fresh core (and a fresh UWB estimator history); its first logged event is
  `session_begin` with the test description, its last `session_end`. Replay builds a fresh core with the
  stored parameters and arena copy and feeds the same events: `fusion_cli.py check <session>` must report
  that all recorded output lines are reproduced exactly.
- `session.json` is rewritten atomically (temporary file + rename). `complete` is true only after a clean
  stop. Ctrl+C in `record` is a normal stop; SIGTERM/SIGHUP (SSH lost) closes the session as incomplete.
  After a kill or power loss, flushed lines remain; the reader accepts a cut last line and reports it.
- Measured references are stored in `session.json` under `reference.end` / `reference.points`, each with
  the list of fields that were really measured; the planned target is kept apart under `reference.nominal`.
  Raw files are never modified.
- Session folders live under `fusion/data/`, which the repository `.gitignore` excludes (`data/`).

## 4. Estimators (stage 3)

Three estimates of the same experiment, side by side; none of them sees the synthetic truth.

| | point | input | position source | yaw |
|---|---|---|---|---|
| UWB-only | tag antenna | UWB fix (`LocalizationEngine`, arena file) | trilateration | none |
| IMU-only | IMU | raw IMU, `imu_odometry.odometry` unchanged | dead reckoning from the initial pose | gyro |
| Fused | IMU | raw IMU + UWB fix x, y, HDOP, status | EKF below | EKF |

### Decision: loose coupling on the existing UWB fix

**Decision:** The EKF takes the UWB *position fix* (x, y, fix status, HDOP), not the anchor ranges.
**Alternatives considered:** tight coupling with one range update per anchor (works with 2-3 anchors and
lets the filter weight anchors individually); a complementary filter with fixed gains.
**Reason:** the fix already carries range calibration, outlier exclusion and the geometry check, and it is
what the live map shows, so the fused result is comparable with UWB-only. Tight coupling needs per-anchor
range noise and bias models that have not been measured yet. Its inputs (`ranges_used_m`, raw ranges and
anchor positions) are recorded, so it can be added later and replayed on tomorrow's sessions.

### State, dynamics and inputs (`ekf.py`)

State `[px, py, vx, vy, yaw, bg]`: IMU position in the arena frame (m), velocity (m/s), yaw (rad,
continuous, counter-clockwise from arena +x), residual bias of the vertical rate (rad/s).

- Input: the raw IMU sample rotated into the body frame (`mount.body_from_sensor`), levelled with the roll
  and pitch of imu_odometry's tilt quaternion (its yaw part cancels), calibration offset removed, so the
  horizontal specific force `f = (fx, fy)` in the heading frame is the horizontal acceleration (gravity is
  removed by the levelling, not by subtracting a constant from one axis). The vertical rate `w` is the
  calibrated gyro rate projected on the estimated vertical.
- Prediction: `a = R(yaw) f`, `p += v dt + a dt²/2`, `v += a dt`, `yaw += (w - bg) dt`, `bg` random walk.
  `dt` is the real time to the next event (IMU sample or UWB fix); a UWB fix between two IMU samples is
  applied at its own time after predicting to it with the last input.
- Planar assumptions: the floor is level and flat; vertical motion, roll and pitch are not states. Tilt
  only enters through the levelling. Accelerometer biases are not states: with a planar loosely coupled
  model they are only weakly observable (they look like a slow position drift that UWB already corrects);
  their effect is absorbed by `ekf.accel_noise`.
- IMU gap above `timing.imu_gap_s`: constant-velocity prediction with `ekf.gap_accel_sigma`, counted and
  logged (`fused_coast`). A gap above `timing.imu_stale_s` interrupts the experiment (section 5).

### Measurements

| update | model | noise | when |
|---|---|---|---|
| UWB tag position | `z = p + R(yaw) l` (`l = mount.tag_offset_m`, Jacobian includes `∂/∂yaw`) | σ = max(`uwb_range_sigma_m` · HDOP, `uwb_sigma_min_m`), ×`uwb_degraded_factor` for DEGRADED | each FIX/DEGRADED fix that passes the checks below |
| zero velocity (ZUPT) | `v = 0` | `zupt_sigma_mps` | imu_odometry's stillness detector says still, at most every `zupt_period_s` |
| zero rate (bias) | `w - bg = 0` | `zaru_sigma_dps` | same as ZUPT |
| no sideways velocity | body lateral velocity = 0 | `nhc_sigma_mps` | off by default (unverified for this robot) |

- **`residual_rms` and HDOP are quality indicators, not covariances.** HDOP scales an assumed per-range
  sigma (geometry); the residual is recorded and shown but does not set the noise. The start value
  `uwb_range_sigma_m = 0.06` comes from the T2-A1 static raw RMSE (59 mm, one link): an initial
  assumption for the 4-anchor fix. Tomorrow's taped-point recordings are meant to measure it.
- UWB fix checks, in order (each rejection is logged with its reason and counted): late (beyond the
  reorder hold), switched off by the user, NO_FIX, outside the arena, DEGRADED with `uwb_degraded=reject`,
  IMU stale, older than the filter, measured before the last re-enable. Then the NIS gate
  (`uwb_gate_chi2`, 2 dof 99.9 %). `uwb_reset_after` consecutive gated fixes that agree with each other
  (within `uwb_reset_spread_m`) reset the position to them (`fused_position_reset`), so a filter that has
  drifted away is not locked out forever; a single outlier never moves it.
- Yaw innovations (yaw update, angle errors) are wrapped to (-180°, 180°]; the state keeps a continuous
  yaw so a full turn reads 360°.
- Updates use the Joseph form, `P` is symmetrised after every step, and a non-finite or non-positive
  variance stops the fused estimate (`fusion_failed`, NO_FIX) instead of publishing nonsense.

### Noise values (all initial assumptions, `fusion_cli.py ... --set ekf.<name>=...`)

| parameter | value | unit | basis |
|---|---|---|---|
| `accel_noise` | 0.3 | m/s²/√Hz | assumption: covers MPU noise, vibration, unmodelled accel bias and levelling error |
| `gyro_noise_dps` | 0.3 | °/s/√Hz | assumption |
| `bias_walk_dps` | 0.01 | °/s/√s | assumption |
| `uwb_range_sigma_m` | 0.06 | m | T2-A1 static raw RMSE, one link; not measured for the 4-anchor fix |
| `uwb_degraded_factor` | 3 | - | assumption |
| `zupt_sigma_mps`, `zaru_sigma_dps` | 0.02, 0.2 | m/s, °/s | assumption |
| `init.position_sigma_m`, `init.uwb_position_sigma_m`, `init.yaw_sigma_deg` | 0.05, 0.15, 3 | m, m, ° | assumption (tape, UWB start, alignment by eye) |

### Observability notes

- Position: observed by UWB. Velocity: by UWB over time and by ZUPT at rest.
- Yaw: not observed at rest (only the gyro integrates it). It becomes observable from UWB when the robot
  moves (the direction of travel) and, with a non-zero tag offset, when it rotates. Expect the yaw sigma to
  stay near its start value during the static and in-place tests.
- `bg`: observed at rest by the zero-rate update; otherwise only weakly through yaw.

### IMU-only

`imu_odometry.odometry.create(calibration, params)` with the default parameters (tilt algorithm, ZUPT,
`stop_correction=both`), placed in the arena by the initial pose only. It never receives UWB data (tested:
its outputs are identical with, without and with shifted UWB data). Its position shown and stored as
`x_m, y_m` is the stop-corrected one (a retrospective jump when a stop is confirmed, logged as
`stop_correction`); the causal one is stored as `causal_x_m, causal_y_m`. Neither is ever fed to the EKF.

### Decision: one stillness detector

**Decision:** The fused ZUPT uses imu_odometry's stillness detector (the same one as IMU-only).
**Alternatives considered:** a separate detector with fused-velocity checks.
**Reason:** one definition of "IMU quiet" across both estimators, already tested on the 12-run campaign.
Limitation (documented by the `cruise` synthetic test): smooth constant-speed motion without vibration
looks still, so ZUPT then fights UWB (gated fixes, a visible transient, recovery by the position reset).
"IMU quiet" is not proof of a physical stop; `ekf.zupt=false` turns it off for comparison in replay.

## 5. Experiment start, IMU loss and the UWB switch

- An experiment starts with `session_begin` carrying `init`, or with an `experiment_start` control:
  `init.calibration_s` (5 s) at rest for the IMU calibration, as imu_odometry. Then:
  `manual` = typed x0, y0, yaw0 of the IMU; `uwb` = x0, y0 from the mean of at least `init.uwb_min_fixes`
  FIX records during the calibration (spread below `init.uwb_max_spread_m`, tag offset removed with the
  typed yaw0), typed yaw0. The source is stored with every IMU-only and fused estimate (`init_source`).
  After the start, IMU-only never sees UWB data.
- A new start resets IMU-only and fused (new calibration, new pose); UWB-only and recording are untouched.
- **IMU loss** (gap above `timing.imu_stale_s`): during the calibration the start fails; while running
  the experiment is `interrupted`. IMU-only and fused then publish NO_FIX (no position) until a new start.
  Without the IMU the fused filter would be a UWB-only track and must not be labelled as fusion.
- **UWB switch** (`uwb_fusion` control): off stops only the fused UWB updates (reason `disabled_by_user`,
  fused state `uwb_off`, status DEGRADED). The serial reader, UWB-only and raw recording continue. On
  re-enable nothing measured while it was off is applied (no backlog); the next fixes go through the gate
  and, if the filter has drifted far, the consistent-fix position reset.
- Fused states: `running` (FIX), `no_uwb` (DEGRADED, no accepted fix for `ekf.uwb_timeout_s`), `uwb_off`
  (DEGRADED), `stale` (NO_FIX, no IMU), `failed` (NO_FIX).

## 6. Synthetic scenarios (`synthetic.py`)

SYNTHETIC: they check the software, not the sensors. Truth is a separate list read only by the evaluation
(and the demo's truth marker). Scenarios: static, straight + stop, L-turn, in-place 360° with a 15 cm tag
offset, UWB outage and return, UWB outliers, delayed/out-of-order/duplicate/gap data, smooth constant
speed without vibration, UWB switched off for 8 s on a rectangle, and a demo tour. Tests in
`tests/test_fusion.py`; the fusion is not required to win everywhere (the cruise test documents a failure
mode of the stillness detector).

## 7. Map page and server (stage 4)

```text
 Pi:  fusion_cli.py live    = LiveAcquisition + Runtime (estimator thread) + FusionServer(LiveApp)
 PC:  fusion_cli.py station = Station (SSH probe/deploy/start/stop, HTTP follower of the Pi program)
                              + FusionServer(Station) on 127.0.0.1           <- the normal start (fusion_live.ps1)
 PC:  fusion_cli.py review  = ServeApp(purpose='review') player; nothing loaded until the page opens one
 PC:  fusion_cli.py demo    = ServeApp(purpose='demo') synthetic scenarios, developer only
 browser: web/index.html  <- /events (SSE: arena, status, pose 'uwb' | 'imu' | 'fused' | 'truth')
                          -> /control, /arena, /arena-preview (JSON), /arena-form, /arena-sources,
                             /trails, /sessions, /state
```

- `web.py` subclasses livemap's `MapServer`/`Handler` and `Hub` (same SSE stream, headers, bounded queue per
  browser). Pose messages follow `livemap/state.py` (metres, heading in radians counter-clockwise).
- Page actions become ordinary input events (`Runtime.control`), so they are recorded with the sensor data
  and replayed: `experiment_start`, `uwb_fusion`, `marker`; display actions (`show_point`, `show_trail`,
  `clear_trails`) are logged as `display` events that the core counts and ignores (since the layout of section 10
  the page sends only `clear_trails`; showing and hiding stay in the browser). `session_start` /
  `session_stop` / `reference` exist only live. A measured reference is written to the session that has
  just ended (`session.update_reference`, raw files untouched); the nominal target of the basic tests is
  stored separately by the server, never typed as a measurement.
- Ages: the status message carries the data clock `now` and `rate` (1 live; the speed, or 0 when paused, in
  replay), so the page lets ages run between messages. A pose older than its stale limit (UWB 1 s, IMU and
  fused 0.5 s) is drawn hollow and labelled; NO_FIX has no position and nothing is drawn.
- `TrailHub` keeps a bounded, thinned (0.1 s) history of published positions, so a reloaded page or a
  dropped Wi-Fi connection gets the trails back (`/trails`). It never feeds anything back to the core. A point
  after a data gap longer than `GAP_S` (UWB 1 s, IMU and fused 0.5 s) or after a NO_FIX of its source starts
  a new segment (`brk`), on the server and on the page, so a trail never bridges missing data.
- Replay player: one thread does all core work; page actions are stamped with the data time of the last
  event fed in, and released with a tick when no data flows (paused or finished). Replay speed and pauses
  do not change the outputs (tested), and at the end the player compares them with the recorded outputs
  when the page did not interfere.

**Decision:** Serve the fusion page from a separate program and port (8090), not inside the live map.
**Alternatives considered:** add fusion sources to `livemap/index.html`.
**Reason:** the live map stays as tested for UWB-only work; both use the same server classes, and the tag's
serial port has a single reader in either program (the station refuses to start while the live map runs).

**Decision:** Deploy to a separate Pi folder `~/raptor/fusion_root` with the PC's relative layout, stamped with
the PC's git commit (`DEPLOYED_VERSION.json`, stored in every session).
**Alternatives considered:** run from `~/raptor/uwb_cal` and `~/raptor/imu_odometry`.
**Reason:** those folders keep working as they are; the fusion uses exactly the code it was tested with.

## 8. Evaluation (`report.py`)

- Errors are computed only against fields listed as measured in `reference.end` / `reference.points`; the
  nominal plan is printed apart and never used. x and y separately, horizontal only when both were measured,
  yaw wrapped to (-180°, 180°], and the total-turn error (continuous difference) for full turns.
- End estimate = mean of the last `--end-window` seconds (default 2 s); flagged when the IMU was not quiet or
  the fused state was not `running` in that window. Stop points: mean over 1 s after a marker whose label
  equals a measured point label. No trajectory RMSE is computed from field data (no full-path ground truth).
- UWB-only is compared at the tag, IMU-only (stop-corrected, and causal as `imu_causal`) and fused at the
  IMU. A reference is moved between the two points only with a measured yaw (or a zero offset).
- `uwb_point` / `static` sessions also give the spread of the UWB-only fixes and the error of their mean,
  next to the sigma the EKF assumes, to check the UWB noise assumption.
- Campaign summary per test and method: n, mean, median, min-max of absolute errors. Incomplete and
  synthetic sessions, sessions without a measured reference and sessions excluded by the user
  (`--exclude SESSION=REASON`) are listed with the reason. `--set` replays with changed parameters into a new
  analysis folder; the session files are not modified (tested).

## 9. The real-system interface (station, status rows, arena panel)

The page was simplified around the old live map's working flow and the field day: one big XY map, a short
toolbar (Alan ve Anchor Ayarları, Başlangıç Konumu, Kaydı Başlat / Durdur, İzleri Temizle, Gelişmiş), three
compact rows (x, y, and yaw in (−180°, 180°] for IMU and fused only; state veri yok / güncel / eski /
bağlantı kesildi; point and trail toggles), the "Füzyonda UWB kullan" switch, and six status rows. Technical
values (HDOP, residual, NIS, σ, bias, counters, rates, ages, timing, causal vs corrected IMU, total turn,
markers, reference, parameters, link detail) moved to the Gelişmiş panel, closed by default. The fusion
mathematics, the raw record format and the timing policy are unchanged. (The rows, toggles and map alerts of
this paragraph were replaced by the layout of section 10.)

```text
 PC  fusion_cli.py station (fusion_live.ps1)                       Pi  fusion_cli.py live (unchanged role)
   FusionServer(Station) 127.0.0.1:8090 <- browser                    sensors -> Runtime -> LiveApp :8090
   Station thread: ssh probe -> [blocked | deploy (tar+scp) -> setsid nohup start] -> HTTP /state, /trails,
                   /events (SSE) -> own TrailHub; controls and arena saves are POSTed to the Pi program
```

- **Normal start = the real system.** `station` never plays synthetic or recorded data and never switches to
  them on failure. Before the first contact it shows the arena of the PC file (`raptor/UWB/config/arena_live.yaml`,
  never the demo file) and no pose; every sensor row is "unknown". Demo is `fusion_cli.py demo` only; old
  recordings are `fusion_cli.py review` only, labelled "KAYIT İNCELEME — CANLI DEĞİL", and nothing plays until
  the user opens one.
- **Link states** (`station.py`): checking, unreachable, blocked, arena_invalid, deploying, deploy_failed,
  starting, start_failed, exited, connecting, http_failed, connected, lost. Each text is built from what was
  observed (ssh's own error text, the program's log tail, an HTTP error); a network failure is never called
  "the Pi is off". Retries: 2, 4, 8, 15, 30 s (then every 30 s) for network failures; 10 s while another
  program holds a sensor; none after a start failure or an exit (shown with the log tail; "Yeniden dene").
- **Single reader.** The probe (`pgrep`) blocks the start while `uwb_cli.py map live` (serial port), unfetched
  live-map page values (`*.page` marker) or `imu_odometry/live.py` (IMU) are found, and never kills them. An
  already running fusion program is attached to, not started twice. The tag's port is opened once per Pi
  program (tested through arena changes and recordings).
- **Detached Pi program.** Started with `setsid nohup … < /dev/null` so a dropped SSH/Tailscale link does not
  stop a recording; the station reconnects, takes the Pi's trails (which keep their real gaps) and says how long
  the link was down. While disconnected, the status `now` keeps running from the last Pi clock value, so every
  last pose ages and is drawn as "Son geçerli konum · N s", never as current.
- **Status rows** (`status.py`): `facts()` is taken in the estimator thread (snapshot); `conditions()` turns it
  into rows link, uwb_data, uwb_fix, imu_data, imu_pose, fusion, each ok/wait/warn/error/off/unknown with a
  Turkish text and an optional action (arena, start, retry, open). `alerts()` keeps the error rows that must
  stay on the map with the advanced panel closed (an IMU row only while the IMU is in use) plus recording
  drops, inbox drops and software errors. The UWB map never depends on IMU readiness; a missing or failing
  IMU is an "off"/"error" IMU row, not an alert, until an experiment uses it.
- **Arena panel** (`arena_edit.py`): the form values, the file text and every check are `livemap.editor`
  (`form_values`, `build`) and `livemap.check`, unchanged; the page never converts units — it posts the typed
  values (file units) and draws the server's preview (`arena_message`, metres). The only page-side factor is
  `per_metre`, from the server, for "Haritada seç". Messages are translated to Turkish by pattern (unknown ones
  stay English).

**Decision:** The PC page talks to a small PC station that follows the Pi program over HTTP, instead of the
browser opening the Pi's address directly.
**Alternatives considered:** keep `fusion_live.ps1` as an SSH-attached launcher and open `http://<pi>:8090/`;
serve a static page on the PC that connects to the Pi with CORS.
**Reason:** the user must see an explanatory page when the Pi cannot be reached (a browser pointed at the Pi
only shows "site can't be reached"); SSH and deploy failures must be shown in the page; the SSH key must stay
out of the browser; and a CORS page would mix browser access with sensor connection. Sensing and estimation
stay on the Pi; the station estimates nothing.

**Decision:** Live arena changes go through the estimator thread (`Runtime.request('arena_set')`), which writes
the arena file atomically and starts a fresh core; refused while recording; a running IMU/fused experiment
ends.
**Alternatives considered:** swap the UWB estimator in place (as `LiveMap.set_arena`) and keep the experiment.
**Reason:** a session keeps one coordinate frame (its `arena.yaml` copy never changes, tested), and an
experiment's start pose was given in the old frame. A fresh core is also what replay needs. The PC file is the
source of truth: it is copied to the Pi at every start, and a save writes it after the Pi accepted the values
(or alone when the Pi is not connected). Demo changes go to a temporary file (the demo file is never written);
review is read-only.

**Decision:** IMU-only recordings of `imu_odometry/data` are reviewed through the same core with a manual start
(0, 0, yaw 0) in the recording's own frame; only the 'imu' source is published and the arena has no anchors.
**Alternatives considered:** not supporting them; drawing them on the live arena.
**Reason:** they have no UWB and no common clock with any UWB data; nothing may be invented or mixed with live
data. The calibration window is set so that exactly the recording's calibration samples calibrate.

## 10. Page layout: the old live map's simplicity with the new functions (2026-12-10, night)

Only `web/index.html` changed (plus `tests/test_page.py`); the server, the status rows, the estimators, the
recording and the replay are unchanged.

```text
 top:   [mode][recording] [● Pi ● UWB ● IMU ● Füzyon  most important problem, ≤ 2 lines, +N] [action] [tools]
        [UWB  X: … m  Y: … m] [IMU  X: … m  Y: … m] [Füzyon  X: … m  Y: … m] [Füzyonda UWB kullan]  (player in review)
 main:  map (full width)                                       [Haritaya sığdır] [Görünüm box]   | panel, when open
```

- **Readouts.** One per source, coloured as on the map. A value is shown only from a valid pose of that source;
  no valid pose: "—". States: güncel; "Güncel değil · N s önce" (older than the stale limit, or the newest
  message of the source has no position, e.g. NO_FIX) with the last values greyed; "Bağlantı yok" when the page's
  server or the Pi link is lost; "Veri yok". A click opens that source's details (state, age, yaw in
  (−180°, 180°], technical values, its status rows); yaw is no longer on the first view.
- **Status summary.** Built from the server's `alerts` and `conditions` only: errors first, then warnings, then
  the first waiting row, else "Sorun yok." One or two lines, red for an error, with the row's action button
  (Yeniden dene, Ayarlar, Başlat…). A click opens the Durum panel (all six rows with their texts and actions,
  problems that are not a row, the Pi log tail). Nothing is printed over the map. A lost page server makes the
  summary red and every dot "unknown" (the last rows are shown as "son bilinen durum").
- **Görünüm.** Per-source boxes (point, trail and heading arrow together), İzler, Yön okları, Mesafe çemberleri
  (UWB; drawn from `details.anchors[id].floor_radius` of the current UWB message, no new computation), İzleri
  Temizle. Stored in `localStorage` (`raptor.fusion.gorunum.v1`); defaults: all three sources visible.
- **Panels.** Status, arena, start, recording, review list and Gelişmiş open on the right only while open; the map
  takes the full width otherwise. Long texts (file path, units and version of the arena file, start-pose
  definitions, recording and review notes, the fusion switch) are behind "i" buttons that open on click.

**Decision:** Showing or hiding a source is kept in the browser and never sent to the server.
**Alternatives considered:** keep sending `show_point`/`show_trail` as `display` events (stage 4 design);
send them but exclude display events from the replay comparison.
**Reason:** in review every injected page action, display ones included, turns off the "replay matched the
recording" comparison (checked: with layers toggled during a replay the comparison still reported a match
only because nothing was sent); live they put extra lines into the recording; a restored preference would have
to be re-sent at every page load; and with the Pi disconnected the station refused them with an error. A local
preference cannot reach the estimators by construction. The server still accepts the actions (older pages).

**Decision:** One short status summary at the top plus a Durum panel, instead of alert boxes over the map and
status rows on the main screen.
**Alternatives considered:** keep the alert boxes over the map (up to three) and the six rows beside it.
**Reason:** the same error appeared in an alert box and in a row, and long texts covered the map. The summary
keeps critical states (Pi link lost, page server lost, no valid position) on the first view; the readouts say
"Bağlantı yok"/"Güncel değil" for each source; the explanation and the remedy are one click away.
