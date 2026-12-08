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
from odometry import Odometry, Params, calibrate, replay
from recording import TESTS, load
import simulate
from simulate import Errors, MOTIONS, PERFECT, generate


def end_of(segments, errors=PERFECT, seed=1, **params):
    return replay(*generate(segments, errors, seed), Params(**params))[-1]


def errors_of(state, truth):
    return math.hypot(state.x - truth[0], state.y - truth[1]), abs(state.yaw - truth[2])


class FakeBus:
    """Simulated MPU6050 registers: at rest, 1 g on Z, with bias and noise."""

    def __init__(self):
        self.number, self.writes, self.reads, self.closed, self.fail = None, [], 0, False, set()
        self.interrupt_at = None

    def write_byte_data(self, address, register, value):
        self.writes.append((address, register, value))

    def read_byte_data(self, address, register):
        return 0x68 if (address, register) == (0x68, 0x75) else 0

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


class OdometryTest(unittest.TestCase):
    def test_error_free_motion_is_recovered(self):
        for test, segments in MOTIONS.items():
            for zupt in (True, False):
                with self.subTest(test=test, zupt=zupt):
                    position, yaw = errors_of(end_of(segments, zupt=zupt), TESTS[test][0])
                    # ZUPT discards the slowest part of each start and stop.
                    self.assertLess(position, 0.10 if zupt else 0.01)
                    self.assertLess(yaw, 0.5)

    def test_right_turn_and_reverse_have_the_opposite_sign(self):
        right = [("wait", 2), ("move", 1, 2.5), ("wait", 1), ("turn", -90, 2.5), ("wait", 1), ("move", 1, 2.5), ("wait", 2)]
        position, yaw = errors_of(end_of(right, zupt=False), (1, -1, -90))
        self.assertLess(position, 0.01)
        self.assertLess(yaw, 0.5)
        reverse = end_of([("wait", 2), ("move", -1, 2.5), ("wait", 2)], zupt=False)
        self.assertAlmostEqual(reverse.x, -1, delta=0.01)

    def test_left_acceleration_moves_left(self):
        calibration, samples = generate([("wait", 1)], PERFECT)
        samples = [s._replace(ay=s.ay + 0.1) for s in samples]
        end = replay(calibration, samples, Params(zupt=False))[-1]
        self.assertAlmostEqual(end.y, 0.5 * 0.1 * 9.80665, delta=0.02)
        self.assertAlmostEqual(end.x, 0, delta=1e-3)

    def test_zupt_removes_static_drift_and_never_changes_the_flag(self):
        calibration, samples = generate(MOTIONS["static"], Errors(), seed=3)
        on, off = (replay(calibration, samples, Params(zupt=z)) for z in (True, False))
        self.assertLess(math.hypot(on[-1].x, on[-1].y), 0.01)
        self.assertGreater(math.hypot(off[-1].x, off[-1].y), 1)
        self.assertEqual([s.still for s in on], [s.still for s in off])

    def test_zupt_helps_with_sensor_errors(self):
        for test in ("straight", "lturn"):
            with self.subTest(test=test):
                errors = {zupt: sum(errors_of(end_of(MOTIONS[test], Errors(), seed, zupt=zupt), TESTS[test][0])[0]
                                    for seed in range(5)) / 5 for zupt in (True, False)}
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

        end = replay(calibration, [s._replace(gz=rate(s.t)) for s in samples])[-1]
        self.assertGreater(end.yaw, 85)
        self.assertLess(end.yaw, 101)

    def test_calibration_reports_motion(self):
        self.assertTrue(calibrate(generate(MOTIONS["straight"], Errors())[0]).still)
        self.assertFalse(calibrate(generate(MOTIONS["straight"], Errors())[1]).still)

    def test_bad_input_is_refused(self):
        calibration, samples = generate([("wait", 1)], PERFECT)
        with self.assertRaises(ValueError):
            Odometry(calibration[:10])
        odometry = Odometry(calibration)
        odometry.update(samples[0])
        with self.assertRaises(ValueError):
            odometry.update(samples[0])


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

    def test_plot_is_written(self):
        try:
            import matplotlib  # noqa: F401
        except ImportError:
            self.skipTest("matplotlib is not installed")
        path, _, _ = self.make("lturn")
        self.quiet(analyze.main, [str(path), "--out", str(self.folder / "plots")])
        self.assertGreater((self.folder / "plots" / "lturn.png").stat().st_size, 10000)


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


if __name__ == "__main__":
    unittest.main()
