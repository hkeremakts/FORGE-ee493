"""Software checks on synthetic data and a simulated sensor. No hardware is involved.

    python -m unittest -v
"""
import contextlib
import io
import json
import math
from pathlib import Path
import signal
import struct
import sys
import tempfile
import types
import unittest
from unittest import mock

import analyze
import live
from dataclasses import replace

from odometry import (ALGORITHMS, STOP_CORRECTIONS, Params, State, StopCorrection, TiltOdometry, calibrate, create,
                      replay, stop_corrected)
from recording import TESTS, load
import simulate
from simulate import Errors, MOTIONS, PERFECT, generate


def end_of(segments, errors=PERFECT, seed=1, start_tilt=(0.0, 0.0), **params):
    return replay(*generate(segments, errors, seed, start_tilt=start_tilt), Params(**params))[-1]


def errors_of(state, truth):
    return math.hypot(state.x - truth[0], state.y - truth[1]), abs(state.yaw - truth[2])


class FakeBus:
    """Simulated MPU6050 / MPU6500 registers: at rest, 1 g on Z, with bias and noise."""

    def __init__(self, who_am_i=0x68, ignored=()):
        self.number, self.writes, self.reads, self.closed, self.fail = None, [], 0, False, set()
        self.interrupt_at = None
        self.who_am_i, self.ignored = who_am_i, set(ignored)   # ignored: registers that keep 0x00
        self.registers, self.log = {}, []

    def write_byte_data(self, address, register, value):
        assert address == 0x68
        self.writes.append((address, register, value))
        self.log.append(("write", register))
        if register not in self.ignored:
            self.registers[register] = value

    def read_byte_data(self, address, register):
        assert address == 0x68
        self.log.append(("read", register))
        return self.who_am_i if register == 0x75 else self.registers.get(register, 0)

    def read_i2c_block_data(self, address, register, length):
        assert (address, register, length) == (0x68, 0x3B, 14)
        self.reads += 1
        if self.reads == self.interrupt_at:
            signal.raise_signal(signal.SIGINT)
        if self.reads in self.fail:
            raise OSError(121, "Remote I/O error")
        n = self.reads % 7
        return list(struct.pack(">7h", 300 + n, -200 - n, 16384 + n, 0, 10 + n, -20, 131 + n))

    def close(self):
        self.closed = True


AUTOMATIC = ("tilt", "yaw")      # these detect a rest themselves; strapdown needs the operator (test_strapdown.py)


class OdometryTest(unittest.TestCase):
    """Behaviour that both algorithms must have."""

    def test_error_free_motion_is_recovered(self):
        for algorithm in ALGORITHMS:
            for test, segments in MOTIONS.items():
                for zupt in (True, False):
                    with self.subTest(algorithm=algorithm, test=test, zupt=zupt):
                        state = end_of(segments, algorithm=algorithm, zupt=zupt)
                        position, yaw = errors_of(state, TESTS[test][0])
                        # ZUPT discards the slowest part of each start and stop.
                        self.assertLess(position, 0.10 if zupt else 0.01)
                        self.assertLess(yaw, 0.5)

    def test_right_turn_and_reverse_have_the_opposite_sign(self):
        right = [("wait", 2), ("move", 1, 2.5), ("wait", 1), ("turn", -90, 2.5), ("wait", 1), ("move", 1, 2.5), ("wait", 2)]
        for algorithm in ALGORITHMS:
            with self.subTest(algorithm=algorithm):
                position, yaw = errors_of(end_of(right, algorithm=algorithm, zupt=False), (1, -1, -90))
                self.assertLess(position, 0.01)
                self.assertLess(yaw, 0.5)
                reverse = end_of([("wait", 2), ("move", -1, 2.5), ("wait", 2)], algorithm=algorithm, zupt=False)
                self.assertAlmostEqual(reverse.x, -1, delta=0.01)

    def test_left_acceleration_moves_left(self):
        calibration, samples = generate([("wait", 1)], PERFECT)
        samples = [s._replace(ay=s.ay + 0.1) for s in samples]
        for algorithm in ALGORITHMS:
            with self.subTest(algorithm=algorithm):
                end = replay(calibration, samples, Params(algorithm=algorithm, zupt=False))[-1]
                self.assertAlmostEqual(end.y, 0.5 * 0.1 * 9.80665, delta=0.02)
                self.assertAlmostEqual(end.x, 0, delta=1e-3)

    def test_zupt_removes_static_drift_and_never_changes_the_flag(self):
        calibration, samples = generate(MOTIONS["static"], Errors(), seed=3)
        for algorithm in AUTOMATIC:
            with self.subTest(algorithm=algorithm):
                on, off = (replay(calibration, samples, Params(algorithm=algorithm, zupt=z)) for z in (True, False))
                self.assertLess(math.hypot(on[-1].x, on[-1].y), 0.01)
                self.assertGreater(math.hypot(off[-1].x, off[-1].y), 1)
                self.assertEqual([s.still for s in on], [s.still for s in off])

    def test_zupt_helps_with_sensor_errors(self):
        for algorithm in AUTOMATIC:
            for test in ("straight", "lturn"):
                with self.subTest(algorithm=algorithm, test=test):
                    errors = {zupt: sum(errors_of(end_of(MOTIONS[test], Errors(), seed, algorithm=algorithm, zupt=zupt),
                                                  TESTS[test][0])[0] for seed in range(5)) / 5 for zupt in (True, False)}
                    self.assertLess(errors[True], 0.3)
                    self.assertLess(errors[True], errors[False])

    def test_slowly_starting_turn_is_not_absorbed_as_bias(self):
        # 1 deg/s^2 up to 10 deg/s and back: 100 deg. With the comparison of imu_odom.py
        # (window against refreshed bias) the estimate is 0 deg.
        calibration, samples = generate([("wait", 22)], PERFECT)
        start = samples[0].t

        def rate(t):
            t -= start + 1
            return max(0.0, min(t, 10.0, 20.0 - t))

        for algorithm in ALGORITHMS:
            with self.subTest(algorithm=algorithm):
                end = replay(calibration, [s._replace(gz=rate(s.t)) for s in samples], Params(algorithm=algorithm))[-1]
                self.assertGreater(end.yaw, 85)
                self.assertLess(end.yaw, 101)

    def test_calibration_reports_motion(self):
        self.assertTrue(calibrate(generate(MOTIONS["straight"], Errors())[0]).still)
        self.assertFalse(calibrate(generate(MOTIONS["straight"], Errors())[1]).still)

    def test_bad_input_is_refused(self):
        calibration, samples = generate([("wait", 1)], PERFECT)
        with self.assertRaises(ValueError):
            Params(algorithm="madgwick")
        for algorithm in ALGORITHMS:
            with self.subTest(algorithm=algorithm):
                with self.assertRaises(ValueError):
                    create(calibration[:10], Params(algorithm=algorithm))
                odometry = create(calibration, Params(algorithm=algorithm))
                odometry.update(samples[0])
                with self.assertRaises(ValueError):
                    odometry.update(samples[0])


class YawOnlyTest(unittest.TestCase):
    def test_yaw_only_algorithm_is_unchanged(self):
        # End state and number of stationary samples of the code committed on 2026-12-08 (b615f2e).
        expected = {
            ("lturn", 1, True): (0.8241748441923402, 0.972346679090031, 90.09005639077259, 584),
            ("lturn", 1, False): (0.3319620442522211, 1.9684769656530317, 90.37368405618334, 584),
            ("rotate360", 2, True): (0.16243070382013564, -0.18030178973883693, 360.17900313622096, 461),
            ("rotate360", 2, False): (0.5343760567271226, 0.307786091489917, 360.3247731613736, 461),
            ("static", 3, True): (0.0, 0.0, 0.0, 6000),
            ("static", 3, False): (15.945673390601666, 17.122082364295512, 1.2608017437861405, 6000),
        }
        for (test, seed, zupt), (x, y, yaw, still) in expected.items():
            with self.subTest(test=test, zupt=zupt):
                states = replay(*generate(MOTIONS[test], Errors(), seed), Params(algorithm="yaw", zupt=zupt))
                self.assertAlmostEqual(states[-1].x, x, places=9)
                self.assertAlmostEqual(states[-1].y, y, places=9)
                self.assertAlmostEqual(states[-1].yaw, yaw, places=9)
                self.assertEqual(sum(s.still for s in states), still)
                self.assertEqual((states[-1].roll, states[-1].pitch), (0.0, 0.0))

    def test_level_motion_gives_the_yaw_only_result(self):
        # Error-free and level: the same stationary flags and practically the same path.
        for test, segments in MOTIONS.items():
            for zupt in (True, False):
                with self.subTest(test=test, zupt=zupt):
                    calibration, samples = generate(segments, PERFECT, seed=1)
                    new, old = (replay(calibration, samples, Params(algorithm=a, zupt=zupt)) for a in ("tilt", "yaw"))
                    self.assertEqual([s.still for s in new], [s.still for s in old])
                    for a, b in zip(new, old):
                        self.assertLess(math.hypot(a.x - b.x, a.y - b.y), 0.01)
                        self.assertAlmostEqual(a.yaw, b.yaw, delta=1e-6)
        # With sensor errors and level: the end points stay close.
        for test, segments in MOTIONS.items():
            with self.subTest(test=test, errors=True):
                calibration, samples = generate(segments, Errors(), seed=2)
                new, old = (replay(calibration, samples, Params(algorithm=a))[-1] for a in ("tilt", "yaw"))
                self.assertLess(math.hypot(new.x - old.x, new.y - old.y), 0.05)
                self.assertAlmostEqual(new.yaw, old.yaw, delta=0.01)


TILTED_PUSH = [("wait", 2), ("move", 1, 2.5), ("wait", 10)]   # the tilt change is added in each test


def tilted(roll, pitch):
    return [TILTED_PUSH[0], TILTED_PUSH[1] + (roll, pitch), TILTED_PUSH[2]]


class TiltTest(unittest.TestCase):
    def test_tilt_change_in_a_push_causes_no_drift(self):
        for roll, pitch in ((0, 3), (3, 0), (-2, 2.2)):
            for errors in (PERFECT, Errors()):
                with self.subTest(roll=roll, pitch=pitch, perfect=errors is PERFECT):
                    calibration, samples = generate(tilted(roll, pitch), errors, seed=4)
                    states = replay(calibration, samples)
                    stopped = calibration[-1].t + 4.5          # end of the push
                    first_still = next(s for s in states if s.t > stopped and s.still)
                    self.assertLess(first_still.t - stopped, 1.0)
                    self.assertTrue(all(s.still for s in states if s.t > first_still.t))
                    end = states[-1]
                    self.assertLess(math.hypot(end.x - 1, end.y), 0.1)
                    self.assertEqual((end.x, end.y), (first_still.x, first_still.y))
                    self.assertAlmostEqual(end.roll, roll, delta=0.3)
                    self.assertAlmostEqual(end.pitch, pitch, delta=0.3)
                    # Without ZUPT the tilt adds no drift of its own: the same error as the level push.
                    level = replay(*generate(TILTED_PUSH, errors, seed=4), Params(zupt=False))[-1]
                    plain = replay(calibration, samples, Params(zupt=False))[-1]
                    self.assertLess(abs(math.hypot(plain.x - 1, plain.y) - math.hypot(level.x - 1, level.y)), 0.1)

    def test_yaw_only_drifts_after_a_tilt_change(self):
        # The problem of the 2026-12-09 straight recording, reproduced: 3 deg is 0.05 g, above acc_max.
        states = replay(*generate(tilted(0, 3), PERFECT, seed=4), Params(algorithm="yaw"))
        self.assertFalse(states[-1].still)
        self.assertGreater(math.hypot(states[-1].x - 1, states[-1].y), 10)

    def test_tilt_the_gyro_missed_is_levelled_while_still(self):
        # The readings change by 3 deg of tilt and the gyro sees nothing (as if the gyro had missed
        # it). The horizontal check fails, but after tilt_wait the detector says stationary anyway,
        # roll/pitch follow gravity and the position stops changing.
        calibration, _ = generate([("wait", 1)], PERFECT)
        _, samples = generate([("wait", 20)], PERFECT, start_tilt=(1.0, 3.0))
        states = replay(calibration, samples)
        start = samples[0].t
        # Skip the first samples: the window still holds calibration samples there.
        first_still = next(s for s in states if s.t > start + 0.5 and s.still)
        self.assertLess(first_still.t - start, Params().tilt_wait + 0.6)
        self.assertTrue(all(s.still for s in states if s.t >= first_still.t))
        self.assertEqual((states[-1].x, states[-1].y), (first_still.x, first_still.y))
        self.assertLess(math.hypot(states[-1].x, states[-1].y), 1.0)
        self.assertAlmostEqual(states[-1].roll, 1.0, delta=0.05)
        self.assertAlmostEqual(states[-1].pitch, 3.0, delta=0.05)
        old = replay(calibration, samples, Params(algorithm="yaw"))[-1]
        self.assertGreater(math.hypot(old.x, old.y), 50)

    def test_gyro_bias_is_reestimated_while_still(self):
        calibration, samples = generate([("wait", 20)], Errors(gyro_shift=0.0, acc_shift=0.0), seed=5)
        step = (0.4, -0.3, 0.2)
        samples = [s._replace(gx=s.gx + step[0], gy=s.gy + step[1], gz=s.gz + step[2]) for s in samples]
        odometry = TiltOdometry(calibration)
        for s in samples:
            state = odometry.update(s)
        for estimate, start, change in zip(odometry.gyro_bias, odometry.calibration.mean[4:], step):
            self.assertAlmostEqual(estimate - start, change, delta=0.02)
        self.assertLess(max(abs(state.roll), abs(state.pitch), abs(state.yaw)), 0.05)

    def test_smooth_acceleration_is_not_taken_for_tilt(self):
        # 0.05 g forward for 1 s, no vibration, no rotation. |a| changes by 0.001 g only, so the
        # accelerometer alone could call it tilt; the gates must keep it as acceleration.
        # (Lasting longer than tilt_wait plus the window, it would be taken for tilt.)
        calibration, samples = generate([("wait", 3)], PERFECT)
        start = samples[0].t
        samples = [s._replace(ax=s.ax + (0.05 if start + 1 <= s.t < start + 2 else 0.0)) for s in samples]
        for zupt in (True, False):
            with self.subTest(zupt=zupt):
                states = replay(calibration, samples, Params(zupt=zupt))
                moving = [s for s in states if start + 1.6 <= s.t < start + 2]
                self.assertFalse(any(s.still for s in moving))
                self.assertLess(max(abs(s.pitch) + abs(s.roll) for s in moving), 0.01)
                self.assertAlmostEqual(moving[-1].vx, 0.05 * 9.80665 * 1, delta=0.02)

    def test_turn_with_a_tilted_imu(self):
        # The start is level by definition, so a sensor tilted at calibration has a wrong vertical.
        # Holding roll/pitch during the turn keeps the error near the yaw-only result.
        for test in ("lturn", "rotate360"):
            with self.subTest(test=test):
                errors = {}
                for name, params in (("yaw", Params(algorithm="yaw")), ("tilt", Params()), ("no hold", Params(turn_rate=0))):
                    errors[name] = sum(errors_of(end_of(MOTIONS[test], Errors(), seed, start_tilt=(1.0, 0.0), **params.__dict__),
                                                 TESTS[test][0])[0] for seed in range(3)) / 3
                self.assertLess(errors["tilt"], errors["yaw"] + 0.15)
                self.assertGreater(errors["no hold"], errors["tilt"])


# A 1 m push in 2.5 s whose 0.4 deg pitch change the gyro does not see, 1.5 s of wobble at the stop
# (vibration without motion, so the detector still sees motion), then rest. The tilt estimate lags
# the true tilt by about 0.4 deg until the stop is confirmed and levels it, and in the meantime the
# causal position keeps moving although the vehicle stands.
LAG_PUSH = [("wait", 2), ("move", 1, 2.5, 0, 0.4), ("shake", 1.5), ("wait", 3)]
LAG_PUSH_STOP = 6.0                  # s after the start of the run: end of the wobble
# The first low-variance window may still hold the last vibrating samples: with 0.0155 g of noise
# against the 0.008 g limit, about (0.008 / 0.0155)^2 * 50 = 13 of its 50 samples (0.13 s); up to
# 0.22 s was seen over 20 seeds.
QUIET_MARGIN = 0.3
VIBRATION_ONLY = replace(PERFECT, vibration=0.015)


def lag_push(seed=1, errors=VIBRATION_ONLY):
    return generate(LAG_PUSH, errors, seed, tilt_rates=False)


def first_stop(states):
    """Index of the stop confirmation after the fastest moment."""
    fastest = max(range(len(states)), key=lambda i: math.hypot(states[i].vx, states[i].vy))
    return next(i for i in range(fastest, len(states)) if states[i].still)


def stream_of(dt, moving, calm, x, v):
    """Hand-made causal states every dt s: moving from moving[0] to moving[1] (sample times, x(t), v(t)),
    still outside with the position held, calm (low variance) when still or from `calm` on."""
    states = []
    for t in (round(i * dt, 6) for i in range(1, 41)):
        still = t < moving[0] or t > moving[1]
        held = min(max(t, round(moving[0] - dt, 6)), moving[1])     # the position does not change while still
        states.append(State(t, x(held), 0.0, 0.0 if still else v(t), 0.0, 0.0, still, calm=still or t >= calm))
    return states


class StopCorrectionTest(unittest.TestCase):
    def test_push_with_a_tilt_estimate_lag(self):
        errors = {mode: 0.0 for mode in STOP_CORRECTIONS}
        seeds = range(1, 6)
        for seed in seeds:
            calibration, samples = lag_push(seed)
            start = samples[0].t
            states = replay(calibration, samples, Params(stop_correction="off"))
            stop = first_stop(states)
            # The scenario is what it says: the stop is confirmed after the wobble, with the tilt
            # estimate about 0.4 deg behind the level it reaches once ZUPT has levelled it.
            self.assertGreater(states[stop].t - start, LAG_PUSH_STOP)
            self.assertAlmostEqual(states[-1].pitch - states[stop - 1].pitch, 0.4, delta=0.06)
            self.assertGreater(math.hypot(states[stop - 1].vx, states[stop - 1].vy), 0.1)
            for mode in STOP_CORRECTIONS:
                corrected, events = stop_corrected(states, mode, Params().window, calibration[-1].t)
                errors[mode] += math.hypot(corrected[-1].cx - 1.0, corrected[-1].cy) / len(seeds)
                if mode != "off":
                    event = max(events, key=lambda e: math.hypot(e["dx"], e["dy"]))
                    self.assertEqual(event["t"], states[stop].t)
                    # The quiet interval starts at the end of the wobble.
                    self.assertGreater(event["quiet_start"] - start, LAG_PUSH_STOP - QUIET_MARGIN)
        # Mean position error over the seeds (m).
        self.assertGreater(errors["off"], 0.3)
        self.assertLess(errors["rewind"], errors["off"] - 0.05)
        self.assertLess(errors["debias"], errors["rewind"])
        self.assertLess(errors["both"], errors["rewind"])
        self.assertLess(errors["both"], 0.15)

    def test_yaw_only_algorithm_gets_the_same_correction(self):
        calibration, samples = lag_push()
        states = replay(calibration, samples, Params(algorithm="yaw", stop_correction="both"))
        self.assertLess(math.hypot(states[-1].cx - 1.0, states[-1].cy), math.hypot(states[-1].x - 1.0, states[-1].y) - 0.1)

    def test_rewind_goes_back_to_the_start_of_the_quiet_interval(self):
        # dt 0.1 s, window 5: the first calm window ends at 2.8 s and covers 2.4-2.8 s, so the quiet
        # interval starts after the state of 2.3 s. The stop is confirmed at 3.1 s.
        states = stream_of(0.1, (1.1, 3.0), 2.8, lambda t: t * t, lambda t: 2 * t)
        correction = StopCorrection("rewind", 5, 0.0)
        out = [correction.update(s) for s in states]
        event, = correction.events
        self.assertEqual((event["t"], event["quiet_start"], event["segment_start"]), (3.1, 2.3, 1.0))
        self.assertAlmostEqual(event["dx"], 2.3 ** 2 - 3.0 ** 2)
        confirmed = next(s for s in out if s.t == 3.1)
        self.assertAlmostEqual(confirmed.cx, 2.3 ** 2)
        # Not further back than the last still sample: a short segment is undone completely.
        short = stream_of(0.1, (1.1, 1.2), 1.2, lambda t: t, lambda t: 1.0)
        correction = StopCorrection("rewind", 5, 0.0)
        out = [correction.update(s) for s in short]
        self.assertEqual(correction.events[0]["quiet_start"], 1.0)
        self.assertAlmostEqual(out[-1].cx, 1.0)

    def test_constant_residual_acceleration_is_removed_exactly(self):
        # True motion: 1 m from 1.0 s to 2.0 s (smooth), then standing. The integration carries a constant
        # residual acceleration b from the last still sample (1.0 s) on, so x and v drift as b t^2 / 2 and b t.
        b = 0.3
        def true_x(t):
            u = min(max(t - 1.0, 0.0), 1.0)
            return 10 * u ** 3 - 15 * u ** 4 + 6 * u ** 5
        def true_v(t):
            u = min(max(t - 1.0, 0.0), 1.0)
            return 30 * u ** 2 * (1 - u) ** 2
        states = stream_of(0.1, (1.1, 3.0), 2.8, lambda t: true_x(t) + 0.5 * b * max(t - 1.0, 0.0) ** 2,
                           lambda t: true_v(t) + b * (t - 1.0))
        for mode, expected in (("debias", 1.0), ("both", 1.0), ("rewind", true_x(2.3) + 0.5 * b * 1.3 ** 2)):
            with self.subTest(mode=mode):
                correction = StopCorrection(mode, 5, 0.0)
                out = [correction.update(s) for s in states]
                self.assertAlmostEqual(out[-1].cx, expected, places=9)

    def test_causal_position_is_kept_and_jumps_only_at_a_confirmed_stop(self):
        calibration, samples = lag_push(errors=Errors())
        causal = replay(calibration, samples, Params(stop_correction="off"))
        self.assertTrue(all((s.cx, s.cy) == (s.x, s.y) for s in causal))
        for mode in STOP_CORRECTIONS:
            with self.subTest(mode=mode):
                states = replay(calibration, samples, Params(stop_correction=mode))
                self.assertEqual([(s.x, s.y, s.still) for s in states], [(s.x, s.y, s.still) for s in causal])
                offline, _ = stop_corrected(causal, mode, Params().window, calibration[-1].t)
                self.assertEqual([(s.cx, s.cy) for s in states], [(s.cx, s.cy) for s in offline])
                previous, before = causal[0], (0.0, 0.0)
                for s in states:
                    offset = (s.cx - s.x, s.cy - s.y)
                    if offset != before:
                        self.assertTrue(s.still and not previous.still, s.t)
                    previous, before = s, offset
        no_zupt = replay(calibration, samples, Params(zupt=False, stop_correction="both"))
        self.assertTrue(all((s.cx, s.cy) == (s.x, s.y) for s in no_zupt))
        with self.assertRaises(ValueError):
            Params(stop_correction="later")


class FakeClock:
    """Stands in for the time module: sleeping is instant, so runs are fast and repeatable."""

    def __init__(self):
        self.now = 100.0

    def monotonic(self):
        self.now += 1e-4
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def strftime(self, format_spec):
        return "20260101_000000"


class FileTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def quiet(self, function, *args, **kwargs):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = function(*args, **kwargs)
        return result, output.getvalue()


class ReplayTest(FileTest):
    def make(self, test="straight", errors=Errors()):
        calibration, samples = generate(MOTIONS[test], errors, seed=1)
        path = self.folder / f"{test}.csv"
        simulate.write_recording(path, test, 1, calibration, samples)
        return path, calibration, samples

    def test_csv_round_trip_is_exact(self):
        path, calibration, samples = self.make()
        recording = load(path)
        self.assertEqual((recording.calibration, recording.samples), (calibration, samples))

    def test_cut_last_row_is_accepted_and_a_bad_middle_row_is_not(self):
        path, _, samples = self.make()
        text = path.read_text(encoding="utf-8").rstrip()
        path.write_text(text[:text.rindex(",")], encoding="utf-8")
        self.assertEqual(len(load(path).samples), len(samples) - 1)
        lines = text.splitlines()
        lines[20] = "run,1.0"
        path.write_text("\n".join(lines), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "line 21"):
            load(path)

    def test_thresholds_change_the_result(self):
        path, calibration, samples = self.make()
        with mock.patch.object(analyze, "replay", wraps=replay) as spy:
            self.quiet(analyze.main, [str(path), "--no-plot", "--acc-std", "0.1", "--window", "20"])
        used = spy.call_args_list[0].args[2]
        self.assertEqual((used.acc_std, used.window, used.gyro_std), (0.1, 20, Params().gyro_std))
        self.assertNotEqual(replay(calibration, samples, used)[-1], replay(calibration, samples)[-1])

    def test_report_names_data_kind_and_problems(self):
        path, calibration, samples = self.make()
        samples = samples[:300] + [s._replace(gz=250.13) for s in samples[300:310]] + samples[330:400]
        simulate.write_recording(path, "straight", 1, calibration, samples)
        code, output = self.quiet(analyze.main, [str(path), "--no-plot"])
        self.assertEqual(code, 0)
        for text in ("SENTETİK", "sensör sınırına", "boşluk", "durmadan"):
            self.assertIn(text, output)

    def test_missing_truth_gives_no_error_value(self):
        path, _, _ = self.make()
        path.with_suffix(".json").unlink()
        _, output = self.quiet(analyze.main, [str(path), "--no-plot"])
        self.assertIn("gerçek bitiş konumu yok", output)
        _, output = self.quiet(analyze.main, [str(path), "--no-plot", "--truth", "1", "0", "0"])
        self.assertNotIn("gerçek bitiş konumu yok", output)

    def test_several_files_give_a_mean_row_and_bad_files_are_skipped(self):
        for run in (1, 2):
            simulate.write_recording(self.folder / f"s{run}.csv", "straight", run, *generate(MOTIONS["straight"], seed=run))
        (self.folder / "bad.csv").write_text("nothing\n", encoding="utf-8")
        code, output = self.quiet(analyze.main, [str(self.folder / "*.csv"), "--no-plot"])
        self.assertEqual(code, 1)
        self.assertIn("HATA", output)
        self.assertIn("n=2", output)

    def test_stop_correction_table_uses_measured_recordings_only(self):
        path = self.folder / "lag.csv"
        simulate.write_recording(path, "straight", 1, *lag_push())
        _, output = self.quiet(analyze.main, [str(path), "--no-plot", "--algorithm", "tilt"])
        for text in ("konum hatası, (a) geri sarma", "konum hatası, (b) sabit ivme", "konum hatası, (a)+(b)",
                     "durma düzeltmesi (a)+(b), yeni: ", "| lag | yeni | 1.000 / 0.000 |",
                     "| **straight, ortalama, n=1** | yeni |"):
            self.assertIn(text, output)
        # One run: no median or range row, no row for all tests together.
        for text in ("ortanca", "min–maks", "hepsi"):
            self.assertNotIn(text, output)
        meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        meta["truth"]["measured"] = ["yaw_deg"]
        path.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
        _, output = self.quiet(analyze.main, [str(path), "--no-plot", "--stop-correction", "off"])
        self.assertIn("ölçülmüş bitiş konumu olan kayıt yok", output)
        self.assertNotIn("durma düzeltmesi (", output)

    def test_summary_gives_mean_median_and_range(self):
        (name, mean), (_, median), (_, span) = analyze.summary([[0.1, 0.2, 10.0], [3, 1]], (".3f", ".1f"))
        self.assertEqual((name, mean, median, span), ("ortalama", ["3.433", "2.0"], ["0.200", "2.0"],
                                                       ["0.100–10.000", "1.0–3.0"]))

    def test_summary_rows_match_the_runs(self):
        for run in (1, 2, 3):
            simulate.write_recording(self.folder / f"s{run}.csv", "straight", run,
                                     *generate(MOTIONS["straight"], seed=run))
        simulate.write_recording(self.folder / "l1.csv", "lturn", 1, *generate(MOTIONS["lturn"], seed=1))
        _, output = self.quiet(analyze.main, [str(self.folder / "*.csv"), "--no-plot"])
        lines = output.splitlines()
        errors = sorted(float(line.split("|")[6]) for line in lines if line.startswith("| straight | "))
        self.assertEqual(len(errors), 3)
        mean_row, = [line for line in lines if line.startswith("| **straight** | ortalama mutlak, n=3 | yeni |")]
        median_row, = [line for line in lines if line.startswith("| **straight** | ortanca mutlak | yeni |")]
        range_row, = [line for line in lines if line.startswith("| **straight** | min–maks mutlak | yeni |")]
        # The mean is taken before rounding, so it may differ from the mean of the printed values in the last digit.
        self.assertAlmostEqual(float(mean_row.split("|")[6]), sum(errors) / 3, delta=0.0011)
        self.assertEqual(median_row.split("|")[6].strip(), f"{errors[1]:.3f}")
        self.assertEqual(range_row.split("|")[6].strip(), f"{errors[0]:.3f}–{errors[2]:.3f}")
        # Stop correction table: per test, then all tests together.
        for text in ("| **straight, ortalama, n=3** | yeni |", "| **straight, ortanca** | yeni |",
                     "| **straight, min–maks** | yeni |", "| **lturn, ortalama, n=1** | yeni |",
                     "| **hepsi, ortalama, n=4** | yeni |", "| **hepsi, ortanca** | yeni |"):
            self.assertIn(text, output)
        self.assertNotIn("| **lturn, ortanca**", output)
        self.assertLess(output.index("| **lturn, ortalama"), output.index("| **hepsi, ortalama"))

    def test_new_algorithm_and_both_corrections_are_the_default_and_the_old_stays_selectable(self):
        self.assertEqual((Params().algorithm, Params().stop_correction), ("tilt", "both"))
        path, _, _ = self.make()
        _, output = self.quiet(analyze.main, [str(path), "--no-plot"])
        self.assertIn("yeni ZUPT'lu", output)
        self.assertNotIn("eski ZUPT'lu", output)
        # The jump list shows the correction that the plot draws.
        self.assertIn("durma düzeltmesi (a)+(b), yeni: ", output)
        _, output = self.quiet(analyze.main, [str(path), "--no-plot", "--algorithm", "both"])
        self.assertIn("yeni ZUPT'lu", output)
        self.assertIn("eski ZUPT'lu", output)
        _, output = self.quiet(analyze.main, [str(path), "--no-plot", "--algorithm", "yaw"])
        self.assertNotIn("yeni ZUPT'lu", output)
        self.assertIn("eski ZUPT'lu", output)

    def test_plot_is_written(self):
        try:
            import matplotlib  # noqa: F401
        except ImportError:
            self.skipTest("matplotlib is not installed")
        path, _, _ = self.make("lturn")
        self.quiet(analyze.main, [str(path), "--out", str(self.folder / "plots")])
        self.assertGreater((self.folder / "plots" / "lturn.png").stat().st_size, 10000)


class PlaybackIMU:
    """Stands in for live.MPU: returns the readings of given samples in order."""

    def __init__(self, samples):
        self.readings, self.reads, self.closed = [s[1:] for s in samples], 0, False

    def description(self):
        return {"model": "playback", "who_am_i": "0x70", "readback": {}, "setup_warnings": []}

    def read(self):
        self.reads += 1
        return self.readings[min(self.reads, len(self.readings)) - 1]

    def close(self):
        self.closed = True


class LiveTest(FileTest):
    def run_live(self, *args, bus=None):
        self.bus = bus or FakeBus()
        module = types.SimpleNamespace(SMBus=self.open_bus)
        with mock.patch.dict(sys.modules, {"smbus": module}), mock.patch.object(live, "time", FakeClock()):
            return self.quiet(live.main, ["static", "1", "--duration", "3", "--out", str(self.folder), *args])[1]

    def open_bus(self, number):
        self.bus.number = number
        return self.bus

    def files(self):
        path, = self.folder.glob("*.csv")
        return load(path), json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))

    def test_run_is_saved_and_replays_to_the_same_result(self):
        output = self.run_live("--truth", "0.01", "-0.02", "0.5", "--note", "deneme")
        recording, meta = self.files()
        self.assertAlmostEqual(len(recording.calibration), 500, delta=3)
        self.assertAlmostEqual(len(recording.samples), 300, delta=3)
        self.assertEqual((self.bus.number, meta["sensor"]["who_am_i"]), (1, "0x68"))
        self.assertEqual(recording.samples[0].az, round(recording.samples[0].az * 16384) / 16384)
        self.assertEqual((meta["test"], meta["run"], meta["note"], meta["i2c_errors"]), ("static", 1, "deneme", 0))
        self.assertEqual(meta["truth"], {"x_m": 0.01, "y_m": -0.02, "yaw_deg": 0.5, "measured": ["x_m", "y_m", "yaw_deg"]})
        end = replay(recording.calibration, recording.samples, Params(**meta["live"]["params"]))[-1]
        self.assertEqual(end._asdict(), meta["live"]["state"])
        self.assertIn("BAŞLA", output)
        self.assertTrue(self.bus.closed)
        self.assertEqual({r: v for _, r, v in self.bus.writes}, {0x6B: 1, 0x1A: 3, 0x1B: 0, 0x1C: 0})

    def test_prompts_record_what_was_measured(self):
        with mock.patch("builtins.input", side_effect=["0,02", "abc", "", ""]):
            self.run_live()
        self.assertEqual(self.files()[1]["truth"], {"x_m": 0.02, "y_m": 0.0, "yaw_deg": 0.0, "measured": ["x_m"]})

    def test_ctrl_c_ends_the_run_normally(self):
        bus = FakeBus()
        bus.interrupt_at = 700
        self.run_live("--duration", "1000", "--truth", "0", "0", "0", bus=bus)
        recording, meta = self.files()
        self.assertEqual(len(recording.calibration) + len(recording.samples), 700)
        self.assertNotIn("error", meta)
        self.assertEqual(replay(recording.calibration, recording.samples)[-1]._asdict(), meta["live"]["state"])

    def test_closed_terminal_keeps_the_recording(self):
        with mock.patch("builtins.input", side_effect=EOFError):
            self.run_live()
        self.assertEqual(self.files()[1]["truth"]["measured"], [])

    def test_single_read_errors_are_counted(self):
        bus = FakeBus()
        bus.fail = {90, 91, 600}
        self.run_live("--truth", "0", "0", "0", bus=bus)
        self.assertEqual(self.files()[1]["i2c_errors"], 3)

    def test_lost_sensor_stops_the_run_and_keeps_the_data(self):
        bus = FakeBus()
        bus.fail = set(range(600, 2000))
        output = self.run_live("--truth", "0", "0", "0", bus=bus)
        recording, meta = self.files()
        self.assertIn("IMU okunamıyor", meta["error"])
        self.assertIn("HATA", output)
        self.assertTrue(recording.samples)

    def test_stop_during_calibration_is_reported(self):
        bus = FakeBus()
        bus.fail = set(range(5, 2000))
        with self.assertRaises(SystemExit) as raised:
            self.run_live(bus=bus)
        self.assertIn("kullanılamaz", str(raised.exception))


    def clean(self):
        for path in self.folder.glob("*"):
            path.unlink()

    def written(self):
        return {register: value for _, register, value in self.bus.writes}

    def test_mpu6500_accelerometer_filter_is_set_and_read_back(self):
        output = self.run_live("--truth", "0", "0", "0", bus=FakeBus(who_am_i=0x70))
        sensor = self.files()[1]["sensor"]
        self.assertEqual((sensor["model"], sensor["who_am_i"], sensor["accel_dlpf"]), ("MPU6500", "0x70", 3))
        expected = {"CONFIG": "0x03", "GYRO_CONFIG": "0x00", "ACCEL_CONFIG": "0x00", "ACCEL_CONFIG2": "0x03"}
        self.assertEqual(sensor["written"], expected)
        self.assertEqual(sensor["readback"], expected)
        self.assertEqual(sensor["setup_warnings"], [])
        self.assertEqual(self.written(), {0x6B: 0x01, 0x1A: 0x03, 0x1B: 0x00, 0x1C: 0x00, 0x1D: 0x03})
        # WHO_AM_I is read before any configuration is written; each register is read back after all writes.
        log = self.bus.log
        self.assertEqual(log[:2], [("write", 0x6B), ("read", 0x75)])
        last_write = max(i for i, (kind, _) in enumerate(log) if kind == "write")
        for register in (0x1A, 0x1B, 0x1C, 0x1D):
            self.assertGreater(log.index(("read", register)), last_write)
        self.assertIn("Sensör: MPU6500 (WHO_AM_I 0x70)", output)
        self.assertIn("ACCEL_CONFIG2 0x03", output)

    def test_mpu6050_register_0x1d_is_never_written(self):
        for option in ([], ["--accel-dlpf", "5"]):
            with self.subTest(option=option):
                self.clean()
                self.run_live("--truth", "0", "0", "0", *option)
                sensor = self.files()[1]["sensor"]
                self.assertNotIn(0x1D, self.written())
                self.assertEqual(sensor["model"], "MPU6050")
                self.assertNotIn("ACCEL_CONFIG2", sensor["written"])
                self.assertEqual(set(sensor["readback"]), {"CONFIG", "GYRO_CONFIG", "ACCEL_CONFIG", "ACCEL_CONFIG2"})
                self.assertEqual(sensor["setup_warnings"], [])

    def test_accelerometer_filter_option(self):
        for option, expected in (("0", 0x00), ("5", 0x05), ("7", 0x07), ("off", None)):
            with self.subTest(option=option):
                self.clean()
                self.run_live("--truth", "0", "0", "0", "--accel-dlpf", option, bus=FakeBus(who_am_i=0x70))
                self.assertEqual(self.written().get(0x1D), expected)
                self.assertEqual(self.files()[1]["sensor"]["accel_dlpf"], "off" if expected is None else expected)
        for bad in ("8", "-1", "3.0", "x", "03"):
            with self.subTest(bad=bad), self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                live.main(["static", "1", "--accel-dlpf", bad])

    def test_register_that_does_not_keep_its_value_is_reported(self):
        output = self.run_live("--truth", "0", "0", "0", bus=FakeBus(who_am_i=0x70, ignored={0x1D}))
        sensor = self.files()[1]["sensor"]
        self.assertEqual(sensor["readback"]["ACCEL_CONFIG2"], "0x00")
        self.assertEqual(sensor["setup_warnings"], ["ACCEL_CONFIG2 yazılan 0x03, okunan 0x00"])
        self.assertIn("UYARI: ACCEL_CONFIG2", output)

    def test_unknown_sensor_gets_no_accelerometer_filter_write(self):
        self.run_live("--truth", "0", "0", "0", bus=FakeBus(who_am_i=0x12))
        sensor = self.files()[1]["sensor"]
        self.assertEqual((sensor["model"], sensor["who_am_i"]), ("unknown", "0x12"))
        self.assertNotIn(0x1D, self.written())
        self.assertIn("bilinmeyen sensör", sensor["setup_warnings"][0])

    def test_live_shows_and_logs_the_causal_and_the_corrected_position(self):
        calibration, samples = lag_push()
        imu = PlaybackIMU(calibration + samples)
        with mock.patch.object(live, "time", FakeClock()):
            _, output = self.quiet(live.main, ["straight", "1", "--duration", "9", "--truth", "1", "0", "0",
                                               "--stop-correction", "both", "--out", str(self.folder)], imu=imu)
        recording, meta = self.files()
        state, stops = meta["live"]["state"], meta["live"]["stops"]
        self.assertEqual(meta["live"]["params"]["stop_correction"], "both")
        self.assertLess(math.hypot(state["cx"] - 1, state["cy"]), math.hypot(state["x"] - 1, state["y"]) - 0.1)
        jump = max(stops, key=lambda e: math.hypot(e["dx"], e["dy"]))
        self.assertGreater(jump["quiet_start"] - recording.samples[0].t, LAG_PUSH_STOP - QUIET_MARGIN)
        self.assertIn("DURDU: düzeltme", output)
        self.assertIn("(düz.", output)
        self.assertIn("Konum hatası, durma düzeltmeli", output)
        # The replay gives the same causal and corrected position.
        end = replay(recording.calibration, recording.samples, Params(**meta["live"]["params"]))[-1]
        self.assertEqual(end._asdict(), state)
        self.assertTrue(imu.closed)

    def test_a_strapdown_fault_stops_the_estimate_but_not_the_recording(self):
        calibration, samples = generate(MOTIONS["static"], seed=1)
        samples[100] = samples[100]._replace(gx=250.2)          # clipped gyro: the attitude is lost
        with mock.patch.object(live, "time", FakeClock()):
            _, output = self.quiet(live.main, ["static", "1", "--duration", "9", "--algorithm", "strapdown",
                                               "--truth", "0", "0", "0", "--out", str(self.folder)],
                                   imu=PlaybackIMU(calibration + samples))
        recording, meta = self.files()
        self.assertGreater(len(recording.samples), 850)         # 9 s at 100 Hz, not 1 s
        self.assertNotIn("error", meta)
        self.assertIn("gyro clipped", meta["estimator_fault"]["text"])
        self.assertIn("KONUM HESABI DURDU", output)
        self.assertNotIn("Tahmin:", output)                     # no end estimate is claimed
        # A later analysis with the default algorithm uses the whole recording and reports the fault.
        code, output = self.quiet(analyze.main, [str(recording.path), "--no-plot"])
        self.assertEqual(code, 0)
        self.assertIn("canlı konum hesabı", output)

    def test_live_defaults_to_the_new_algorithm_and_both_corrections(self):
        self.run_live("--truth", "0", "0", "0")
        _, meta = self.files()
        self.assertEqual((meta["live"]["params"]["algorithm"], meta["live"]["params"]["stop_correction"]),
                         ("tilt", "both"))
        for path in self.folder.iterdir():
            path.unlink()
        self.run_live("--truth", "0", "0", "0", "--algorithm", "yaw", "--stop-correction", "off")
        _, meta = self.files()
        self.assertEqual((meta["live"]["params"]["algorithm"], meta["live"]["params"]["stop_correction"]),
                         ("yaw", "off"))

    def test_analysis_flags_recordings_made_before_the_filter_setting(self):
        self.run_live("--truth", "0", "0", "0", bus=FakeBus(who_am_i=0x70))
        new, = self.folder.glob("*.csv")
        # The same data with the JSON of 2026-12-09: no register readback, hard-coded model name.
        old = self.folder / "old.csv"
        old.write_bytes(new.read_bytes())
        meta = json.loads(new.with_suffix(".json").read_text(encoding="utf-8"))
        meta["sensor"] = {"model": "MPU6050", "bus": 1, "address": "0x68", "who_am_i": "0x70"}
        old.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
        _, output = self.quiet(analyze.main, [str(new), "--no-plot"])
        self.assertIn("MPU6500 (WHO_AM_I 0x70), CONFIG 0x03", output)
        for text in ("karşılaştırılamaz", "farklı sensör ayarlarıyla", "sensör adı"):
            self.assertNotIn(text, output)
        _, output = self.quiet(analyze.main, [str(old), str(new), "--no-plot"])
        for text in ("karşılaştırılamaz", "WHO_AM_I 0x70: MPU6500", "farklı sensör ayarlarıyla"):
            self.assertIn(text, output)


if __name__ == "__main__":
    unittest.main()
