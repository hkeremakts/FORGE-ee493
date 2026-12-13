"""Baseline INS pipeline: initialization, timestamps, integrity, profiles, restart, dependencies (no numpy needed)."""
import dataclasses
import math
import subprocess
import sys
import unittest

import tests.helpers  # noqa: F401
from tests.helpers import ROOT
from algorithms.baseline_ins import NavigationPipeline, NavStatus, OUTPUT_HEADER, Step, load_config
from analysis import synthetic_motion as sm
from calibration import profiles

GYRO_OFFSET = (0.02, -0.015, 0.01)


def run_pipeline(run, letter="B", covariance=False, config=None, gyro_offset=GYRO_OFFSET):
    prof = profiles.load_profile(letter, allow_experimental=letter == "C")
    pipe = NavigationPipeline(prof, config=config, covariance=covariance, period_ns=run.period_ns)
    outs = []
    for raw in sm.raw_stream(run, prof, gyro_offset if prof.requires_startup_bias else (0.0, 0.0, 0.0)):
        out = pipe.process(raw)
        if out is not None:
            outs.append(out)
    pipe.finish()
    return pipe, outs


class Initialization(unittest.TestCase):
    def test_no_output_during_startup_and_first_epoch(self):
        run = sm.sample(sm.EulerTrajectory(5.0), prefix_s=30.0)
        pipe, outs = run_pipeline(run)
        nav = pipe.navigator
        self.assertEqual(nav.counts["inputs_before_navigation"], 3000)
        self.assertEqual(outs[0].step, Step.INITIAL)
        self.assertEqual(outs[0].elapsed_s, 0.0)
        self.assertEqual(outs[0].t_sensor_ns, run.t_ns[run.nav_start_index])
        self.assertEqual(outs[0].p, (0.0, 0.0, 0.0))
        self.assertEqual(outs[0].v, (0.0, 0.0, 0.0))
        self.assertEqual(len(outs), 501)
        self.assertEqual(len(outs[0].as_row()), len(OUTPUT_HEADER))
        self.assertEqual(math.degrees(outs[0].euler[2]), 0.0)       # yaw = relative reference

    def test_motion_in_startup_window_is_rejected(self):
        traj = sm.EulerTrajectory(40.0, yaw=sm.Scalar(ramps=[(0.0, 10.0, math.radians(90))]))
        run = sm.sample(traj, prefix_s=0.0)
        pipe, outs = run_pipeline(run)
        self.assertEqual(pipe.status, NavStatus.INIT_FAILED)
        self.assertEqual(outs, [])
        self.assertTrue(pipe.navigator.initializer.result.reasons)

    def test_short_stream_fails_cleanly(self):
        run = sm.sample(sm.EulerTrajectory(0.0), prefix_s=10.0)
        pipe, outs = run_pipeline(run)
        self.assertEqual(outs, [])
        self.assertEqual(pipe.status, NavStatus.INIT_FAILED)
        self.assertIn("stream_ended_before_first_navigation_epoch", pipe.navigator.initializer.result.reasons)

    def test_profile_a_levels_without_corrections(self):
        """Profile A: no gyro bias removal (the raw offset stays), leveling from its own stationary window."""
        run = sm.sample(sm.EulerTrajectory(2.0, roll=sm.Scalar(math.radians(5))), prefix_s=30.0)
        pipe, outs = run_pipeline(run, "A")
        init = pipe.navigator.initializer.result
        self.assertTrue(init.succeeded)
        self.assertEqual(init.source, "ins_uncorrected_startup_window")
        self.assertAlmostEqual(math.degrees(init.roll), 5.0, places=6)
        self.assertEqual(pipe.status, NavStatus.OK)

    def test_profile_b_removes_startup_gyro_offset(self):
        run = sm.sample(sm.EulerTrajectory(20.0), prefix_s=30.0)
        _, outs = run_pipeline(run, "B")
        self.assertLess(max(abs(x) for x in outs[-1].p), 1e-8)
        _, outs = run_pipeline(run, "B", gyro_offset=(0.0, 0.0, 0.0))
        self.assertLess(max(abs(x) for x in outs[-1].p), 1e-8)

    def test_restart_starts_a_new_segment(self):
        run = sm.sample(sm.EulerTrajectory(5.0), prefix_s=30.0)
        prof = profiles.load_profile("B")
        pipe = NavigationPipeline(prof, covariance=False, period_ns=run.period_ns)
        raws = list(sm.raw_stream(run, prof, GYRO_OFFSET))
        for raw in raws:
            pipe.process(raw)
        self.assertEqual(pipe.status, NavStatus.OK)
        pipe.restart()
        self.assertEqual(pipe.status, NavStatus.INITIALIZING)
        self.assertEqual(pipe.navigator.segment, 1)


class Timestamps(unittest.TestCase):
    def test_host_time_is_ignored(self):
        """dt comes from the nominal sensor timestamps; jittered host read times change nothing."""
        import random
        traj = sm.PlanarRobotTrajectory(6.0, speed=sm.Scalar(ramps=[(0.0, 3.0, 0.3)]),
                                        heading=sm.Scalar(ramps=[(1.0, 3.0, 1.0)]))
        run = sm.sample(traj, prefix_s=30.0)
        _, a = run_pipeline(run)
        prof = profiles.load_profile("B")
        pipe = NavigationPipeline(prof, covariance=False, period_ns=run.period_ns)
        rng = random.Random(1)
        b = []
        for raw in sm.raw_stream(run, prof, GYRO_OFFSET):
            raw = dataclasses.replace(raw, t_host_ns=raw.t_host_ns + rng.randint(0, 50_000_000))
            out = pipe.process(raw)
            if out is not None:
                b.append(out)
        self.assertEqual([o.p for o in a], [o.p for o in b])

    def test_gap_limit_is_configurable(self):
        traj = sm.EulerTrajectory(10.0, x=sm.Scalar(acc0=0.1))
        run = sm.sample(traj, prefix_s=30.0)
        sm.drop(run, list(range(run.nav_start_index + 100, run.nav_start_index + 110)))    # 110 ms step
        pipe, outs = run_pipeline(run)
        self.assertEqual(pipe.status, NavStatus.INVALID)
        cfg = load_config().with_overrides(max_integration_gap_s=0.2)
        pipe, outs = run_pipeline(run, config=cfg)
        self.assertEqual(pipe.status, NavStatus.DEGRADED)
        self.assertEqual(sum(o.step == Step.PROPAGATED_GAP for o in outs), 1)
        self.assertEqual(pipe.navigator.counts["bridged_missing_periods"], 10)
        # constant acceleration: bridging a gap is still exact
        self.assertAlmostEqual(outs[-1].p[0], 0.05 * outs[-1].elapsed_s ** 2, delta=1e-9)

    def test_status_never_recovers_after_degradation(self):
        traj = sm.EulerTrajectory(10.0)
        run = sm.sample(traj, prefix_s=30.0)
        sm.drop(run, [run.nav_start_index + 50])
        pipe, outs = run_pipeline(run)
        self.assertEqual(outs[-1].status, NavStatus.DEGRADED)
        self.assertTrue(all(o.status == NavStatus.DEGRADED for o in outs[50:]))


class Dependencies(unittest.TestCase):
    def test_navigation_only_needs_no_numpy_and_live_no_matplotlib(self):
        code = ("import sys; sys.path.insert(0, '.');"
                "import algorithms.baseline_ins.live;"
                "from algorithms.baseline_ins import NavigationPipeline;"
                "from calibration import profiles;"
                "from analysis import synthetic_motion as sm;"
                "run = sm.sample(sm.EulerTrajectory(1.0), prefix_s=30.0);"
                "p = profiles.load_profile('B');"
                "pipe = NavigationPipeline(p, covariance=False);"
                "[pipe.process(r) for r in sm.raw_stream(run, p)];"
                "assert pipe.status == 'ok', pipe.status;"
                "bad = [m for m in ('numpy', 'matplotlib', 'pandas', 'scipy') if m in sys.modules];"
                "print(bad); sys.exit(1 if bad else 0)")
        res = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


if __name__ == "__main__":
    unittest.main()
