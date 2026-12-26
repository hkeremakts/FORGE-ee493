"""Common time base and the input event envelope shared by live acquisition, replay and the demo.

Every time used for estimation is an integer number of nanoseconds on one monotonic clock:
``time.monotonic_ns()`` of the computer that reads both sensors (the Pi). The wall clock is used only
for session names and for display (``time_utc``); it never enters an integration step.

Fields of an input event (one JSON object per line in ``inputs.jsonl``):

    kind            imu, uwb, control, display, tick, imu_link, uwb_link
    seq             sequence number from the producer of this kind (reader thread or GUI), from 1
    t_ns            effective measurement time used by the estimators (monotonic, ns)
    t_recv_ns       when the reading reached the Pi (monotonic, ns)
    time_source     how t_ns was obtained, see below
    latency_corr_ns correction subtracted from the receive/read time; 0 means "not measured, not corrected"
    arrival, session  added by the runtime when the event enters the estimator thread (arrival order)

IMU (MPU6500 over I2C, no sensor timestamp): t_ns is the midpoint of the 14-byte block read
(``read_start_ns`` .. ``t_recv_ns``) minus latency_corr_ns. The sensor's own low-pass filter delay
(about 12 ms accelerometer, 6 ms gyro at the configured A_DLPF_CFG 3 / DLPF_CFG 3, from the datasheet) is
NOT corrected unless configured; time_source "pi_monotonic_read_midpoint".
UWB (tag report on USB serial): the tag's own clock (``device_time_ms``, uint32 ms, wraps, unrelated to the
Pi clock) is stored raw but not mapped. t_ns is the Pi receive time minus latency_corr_ns;
time_source "pi_monotonic_receive". The delay from ranging to receive is unknown (the protocol only
guarantees ranges < 100 ms older than the report), so it is 0 unless configured.
GUI controls: t_ns is when the estimator process received them; time_source "pi_monotonic_receive".
"""
import math
import time

NS_PER_S = 1_000_000_000
KINDS = ('imu', 'uwb', 'control', 'display', 'tick', 'imu_link', 'uwb_link')
SENSOR_KINDS = ('imu', 'uwb')


def now_ns():
    return time.monotonic_ns()


def to_s(ns):
    return ns / NS_PER_S


def to_ns(seconds):
    return int(round(seconds * NS_PER_S))


def imu_event(seq, read_start_ns, read_end_ns, acc_g, gyro_dps, latency_ns=0):
    """One raw IMU reading: acceleration in g and rate in deg/s, sensor frame, exactly as read."""
    return {'kind': 'imu', 'seq': seq, 't_ns': (read_start_ns + read_end_ns) // 2 - latency_ns,
            't_recv_ns': read_end_ns, 'read_start_ns': read_start_ns, 'time_source': 'pi_monotonic_read_midpoint',
            'latency_corr_ns': latency_ns, 'acc_g': list(acc_g), 'gyro_dps': list(gyro_dps)}


def uwb_event(seq, recv_ns, packet, time_utc=None, latency_ns=0):
    """One validated tag report as parsed by communication.protocol (the only UWB parser)."""
    return {'kind': 'uwb', 'seq': seq, 't_ns': recv_ns - latency_ns, 't_recv_ns': recv_ns,
            'time_source': 'pi_monotonic_receive', 'latency_corr_ns': latency_ns,
            'device_time_ms': packet.get('timestamp_ms'), 'time_utc': time_utc, 'packet': packet}


def control_event(seq, recv_ns, name, value=None, origin='gui', kind='control'):
    """A user action. kind 'display' marks one that must not change any estimate (logged only)."""
    return {'kind': kind, 'seq': seq, 't_ns': recv_ns, 't_recv_ns': recv_ns, 'time_source': 'pi_monotonic_receive',
            'latency_corr_ns': 0, 'name': name, 'value': value, 'origin': origin}


def link_event(kind, seq, recv_ns, state, text='', info=None):
    """kind imu_link or uwb_link; state up, down or reset (UWB: serial reconnect, estimator history cleared)."""
    return {'kind': kind, 'seq': seq, 't_ns': recv_ns, 't_recv_ns': recv_ns, 'time_source': 'pi_monotonic_receive',
            'latency_corr_ns': 0, 'state': state, 'text': text, 'info': info}


def tick_event(t_ns):
    """No input for a while (live only): lets buffered events be released. Logged so replay does the same."""
    return {'kind': 'tick', 't_ns': t_ns}


def _int(value):
    return type(value) is int


def problem(event):
    """Why an event cannot be used, or None. Checks the envelope only, not the sensor content."""
    if not isinstance(event, dict):
        return 'not_an_object'
    kind = event.get('kind')
    if kind not in KINDS:
        return f'unknown_kind {kind!r}'
    if not _int(event.get('t_ns')):
        return 'time_missing'
    if kind == 'tick':
        return None
    if not _int(event.get('seq')) or not _int(event.get('t_recv_ns')):
        return 'envelope_incomplete'
    if kind == 'imu':
        if event.get('accel_range_g', 2) not in (2, 4):
            return 'imu_range_invalid'
        values = event.get('acc_g'), event.get('gyro_dps')
        if not all(isinstance(v, list) and len(v) == 3 for v in values):
            return 'imu_values_missing'
        if not all(type(x) in (int, float) and math.isfinite(x) for v in values for x in v):
            return 'imu_values_not_finite'
    if kind == 'uwb' and not isinstance(event.get('packet'), dict):
        return 'uwb_packet_missing'
    if kind in ('control', 'display') and not isinstance(event.get('name'), str):
        return 'control_name_missing'
    return None
