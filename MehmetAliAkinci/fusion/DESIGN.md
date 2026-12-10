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
