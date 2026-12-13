"""Synthetic verification suite of the strapdown INS baseline: 20 deterministic scenarios with known truth.

Every scenario goes through the complete runtime path: synthetic truth -> body-frame measurements (gravity included
in the specific force) -> raw samples that invert the calibration profile (plus a constant raw gyro offset the
startup window must remove) -> ImuCalibrator (profile B by default) -> StrapdownNavigator. A 30 s stationary prefix
is the startup window; the motion starts at the first navigation epoch. Truth is used only for the comparison.

Tolerances are NUMERICAL tolerances of the integration scheme, not accuracy requirements of RAPTOR:
  * exact cases (constant acceleration, constant velocity, constant rate, rest, constant biases): the scheme is exact,
    so only floating-point round-off remains (tolerances 1e-7 m, 1e-8 m/s, 1e-8 deg over at most 60 s);
  * smooth time-varying motion: the scheme is second order. Tolerances are about 3-4x the error observed at
    100 Hz on 2026-12-13, and the order itself is checked: doubling the rate must divide the error by 4 +- 0.5.
Pure Python (numpy only for the optional noise-consistency scenario).
"""
from dataclasses import dataclass, field
import math
from typing import List

from analysis import synthetic_motion as sm

GYRO_OFFSET = (0.02, -0.015, 0.01)     # rad/s (1.15, -0.86, 0.57 deg/s): raw offset the startup window removes
PREFIX_S = 30.0
D = math.radians
EXACT_P, EXACT_V, EXACT_A = 1e-7, 1e-8, 1e-8


@dataclass
class Check:
    name: str
    value: float
    limit: float
    kind: str = "max"          # max: value <= limit; min: value >= limit; range: limit = (lo, hi)
    lo: float = None

    @property
    def ok(self):
        if self.kind == "range":
            return self.lo <= self.value <= self.limit
        if self.kind == "min":
            return self.value >= self.limit
        if self.kind == "equal":
            return self.value == self.limit
        return self.value <= self.limit

    def as_dict(self):
        d = {"name": self.name, "value": self.value, "limit": self.limit, "kind": self.kind, "ok": self.ok}
        if self.lo is not None:
            d["lower"] = self.lo
        return d


@dataclass
class ScenarioResult:
    number: int
    name: str
    description: str
    checks: List[Check] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    skipped: str = None

    @property
    def passed(self):
        return self.skipped is None and all(c.ok for c in self.checks)

    def as_dict(self):
        return {"number": self.number, "name": self.name, "description": self.description,
                "passed": self.passed, "skipped": self.skipped, "checks": [c.as_dict() for c in self.checks],
                "metrics": self.metrics}


def _profile(letter="B"):
    from calibration import profiles
    return profiles.load_profile(letter, allow_experimental=(letter == "C"))


def navigate(run, profile=None, config=None, covariance=False, gyro_offset=GYRO_OFFSET, noise_model=None):
    """(outputs, pipeline) of a SyntheticRun through the full runtime pipeline."""
    from algorithms.baseline_ins import NavigationPipeline
    profile = profile or _profile()
    pipe = NavigationPipeline(profile, config=config, covariance=covariance, period_ns=run.period_ns,
                              noise_model=noise_model)
    outs = []
    for raw in sm.raw_stream(run, profile, gyro_offset if profile.requires_startup_bias else (0.0, 0.0, 0.0)):
        out = pipe.process(raw)
        if out is not None:
            outs.append(out)
    pipe.finish()
    return outs, pipe


def _truth_errors(traj, rate=100.0, config=None, prefix=PREFIX_S, mutate=None):
    run = sm.sample(traj, rate_hz=rate, prefix_s=prefix)
    if mutate:
        mutate(run)
    outs, pipe = navigate(run, config=config)
    return run, outs, pipe, sm.compare(run, outs)


def _exact(result, cmp, pipe, p=EXACT_P, v=EXACT_V, a=EXACT_A):
    result.checks += [Check("max position error (m)", cmp["max"]["position_m"], p),
                      Check("max velocity error (m/s)", cmp["max"]["velocity_m_s"], v),
                      Check("max attitude error (deg)", cmp["max"]["attitude_deg"], a),
                      Check("navigation status ok (1 = yes)", float(pipe.status == "ok"), 1.0, "equal")]
    result.metrics.update(max_errors=cmp["max"], final_errors=cmp["final"], epochs=cmp["epochs"])


def _smooth(result, traj, p, v, a, order_on=("position_m",), config=None):
    run, outs, pipe, c100 = _truth_errors(traj, 100.0, config)
    _, _, _, c200 = _truth_errors(traj, 200.0, config)
    result.checks += [Check("max position error (m)", c100["max"]["position_m"], p),
                      Check("max velocity error (m/s)", c100["max"]["velocity_m_s"], v),
                      Check("max attitude error (deg)", c100["max"]["attitude_deg"], a),
                      Check("navigation status ok (1 = yes)", float(pipe.status == "ok"), 1.0, "equal")]
    for key in order_on:
        ratio = c100["max"][key] / c200["max"][key] if c200["max"][key] > 0 else float("inf")
        result.checks.append(Check(f"convergence ratio {key} 100 Hz / 200 Hz (second order: 4)", ratio, 4.5,
                                   "range", 3.5))
    result.metrics.update(max_errors_100hz=c100["max"], max_errors_200hz=c200["max"], final_errors_100hz=c100["final"],
                          epochs=c100["epochs"])
    return run, outs, pipe


# --- scenarios -----------------------------------------------------------------------------------------------------

def s01_stationary_level():
    r = ScenarioResult(1, "stationary_level", "Stationary, perfectly horizontal IMU, 60 s.")
    run, outs, pipe, c = _truth_errors(sm.EulerTrajectory(60.0))
    _exact(r, c, pipe)
    init = pipe.navigator.initializer.result
    r.checks.append(Check("initial |roll|+|pitch| (deg)", abs(math.degrees(init.roll)) + abs(math.degrees(init.pitch)),
                          1e-9))
    return r


def s02_stationary_inclined():
    r = ScenarioResult(2, "stationary_inclined", "Stationary IMU at roll -15 deg, pitch +10 deg, 60 s.")
    run, outs, pipe, c = _truth_errors(sm.EulerTrajectory(60.0, roll=sm.Scalar(D(-15)), pitch=sm.Scalar(D(10))))
    _exact(r, c, pipe)
    init = pipe.navigator.initializer.result
    r.checks += [Check("initial roll error (deg)", abs(math.degrees(init.roll) + 15.0), 1e-9),
                 Check("initial pitch error (deg)", abs(math.degrees(init.pitch) - 10.0), 1e-9)]
    return r


def s03_constant_accel_x():
    r = ScenarioResult(3, "constant_accel_x", "Level, constant 0.2 m/s^2 along x from rest for 10 s (10 m).")
    run, outs, pipe, c = _truth_errors(sm.EulerTrajectory(10.0, x=sm.Scalar(acc0=0.2)))
    _exact(r, c, pipe)
    r.checks.append(Check("final x vs analytic 0.5 a t^2 (m)", abs(outs[-1].p[0] - 10.0), EXACT_P))
    return r


def s04_constant_accel_y():
    r = ScenarioResult(4, "constant_accel_y", "Level, constant -0.15 m/s^2 along y from rest for 10 s (-7.5 m).")
    run, outs, pipe, c = _truth_errors(sm.EulerTrajectory(10.0, y=sm.Scalar(acc0=-0.15)))
    _exact(r, c, pipe)
    r.checks.append(Check("final y vs analytic (m)", abs(outs[-1].p[1] + 7.5), EXACT_P))
    return r


def s05_constant_velocity():
    from algorithms.baseline_ins import load_config
    r = ScenarioResult(5, "constant_velocity", "Constant velocity (0.3, -0.1, 0) m/s, zero acceleration, 20 s. The "
                       "initial velocity is configured: an IMU cannot observe constant velocity.")
    cfg = load_config().with_overrides(initial_velocity_m_s=(0.3, -0.1, 0.0))
    traj = sm.EulerTrajectory(20.0, x=sm.Scalar(rate0=0.3), y=sm.Scalar(rate0=-0.1))
    run = sm.sample(traj, prefix_s=PREFIX_S)
    outs, pipe = navigate(run, config=cfg)
    c = sm.compare(run, outs)
    _exact(r, c, pipe)
    r.checks.append(Check("final position vs analytic v t (m)",
                          math.hypot(outs[-1].p[0] - 6.0, outs[-1].p[1] + 2.0), EXACT_P))
    return r


def s06_accel_decel():
    r = ScenarioResult(6, "accel_decel", "Level, smooth acceleration then deceleration along x: 2 m in 8 s, ends at rest.")
    _smooth(r, sm.EulerTrajectory(8.0, x=sm.Scalar(ramps=[(0.0, 8.0, 2.0)])), 5e-5, 1e-5, EXACT_A,
            order_on=("position_m", "velocity_m_s"))
    return r


def _yaw(number, name, total_deg, duration, ramp_s, p_tol, a_tol, desc):
    r = ScenarioResult(number, name, desc)
    run, outs, pipe = _smooth(r, sm.EulerTrajectory(duration, yaw=sm.Scalar(ramps=[(0.0, ramp_s, D(total_deg))])),
                              p_tol, 1e-8, a_tol, order_on=("attitude_deg",))
    r.checks.append(Check("final unwrapped yaw error (deg)", abs(math.degrees(outs[-1].yaw_unwrapped) - total_deg),
                          a_tol))
    wrapped = math.degrees(outs[-1].euler[2])
    r.checks.append(Check("wrapped yaw in (-180, 180] (1 = yes)", float(-180.0 < wrapped <= 180.0), 1.0, "equal"))
    r.metrics.update(final_yaw_unwrapped_deg=math.degrees(outs[-1].yaw_unwrapped), final_yaw_wrapped_deg=wrapped)
    return r


def s07_yaw_positive_90():
    return _yaw(7, "yaw_positive_90", 90.0, 6.0, 4.0, 1e-9, 1e-3, "Smooth +90 deg yaw turn in 4 s, in place.")


def s08_yaw_negative_90():
    return _yaw(8, "yaw_negative_90", -90.0, 6.0, 4.0, 1e-9, 1e-3, "Smooth -90 deg yaw turn in 4 s, in place.")


def s09_yaw_720():
    return _yaw(9, "yaw_720_fast", 720.0, 8.0, 6.0, 1e-9, 3e-3,
                "Two full turns (+720 deg) in 6 s, peak rate 240 deg/s (inside the +-250 deg/s range): rotation "
                "beyond 360 deg, yaw wrapping and large valid rates.")


def s10_roll():
    r = ScenarioResult(10, "roll_rotation", "Roll 0 -> 60 deg in 3 s at a fixed position: gravity compensation while "
                       "the gravity direction moves in the body frame.")
    _smooth(r, sm.EulerTrajectory(5.0, roll=sm.Scalar(ramps=[(0.0, 3.0, D(60))])), 3e-4, 2e-4, 1e-3,
            order_on=("position_m", "attitude_deg"))
    return r


def s11_pitch():
    r = ScenarioResult(11, "pitch_rotation", "Pitch 0 -> 45 deg in 3 s at a fixed position.")
    _smooth(r, sm.EulerTrajectory(5.0, pitch=sm.Scalar(ramps=[(0.0, 3.0, D(45))])), 3e-4, 2e-4, 1e-3,
            order_on=("position_m", "attitude_deg"))
    return r


def s12_combined():
    r = ScenarioResult(12, "combined_three_axis", "Overlapping roll +30, pitch -20, yaw +120 deg ramps with a 1 m x "
                       "displacement in 10 s.")
    traj = sm.EulerTrajectory(10.0, x=sm.Scalar(ramps=[(0.0, 8.0, 1.0)]), roll=sm.Scalar(ramps=[(1.0, 4.0, D(30))]),
                              pitch=sm.Scalar(ramps=[(2.0, 4.0, D(-20))]), yaw=sm.Scalar(ramps=[(0.0, 6.0, D(120))]))
    _smooth(r, traj, 2e-3, 5e-4, 1e-3, order_on=("position_m", "attitude_deg"))
    return r


def s13_coning():
    from algorithms.baseline_ins import load_config
    r = ScenarioResult(13, "coning", "Classical coning, half-angle 10 deg at 1 rev/s, 10 s, fixed position. Midpoint "
                       "scheme vs the optional two-sample coning correction.")
    traj = sm.ConingTrajectory(10.0, D(10), 2.0 * math.pi)
    res = {}
    for method in ("midpoint", "midpoint_coning"):
        cfg = load_config().with_overrides(attitude_integration=method)
        for rate in (100.0, 200.0):
            res[(method, rate)] = _truth_errors(traj, rate, cfg)[3]["max"]
    m, c = res[("midpoint", 100.0)], res[("midpoint_coning", 100.0)]
    r.checks += [Check("midpoint max attitude error (deg)", m["attitude_deg"], 0.2),
                 Check("coning-corrected max attitude error (deg)", c["attitude_deg"], 0.1),
                 Check("coning correction reduces the attitude error (ratio midpoint / corrected)",
                       m["attitude_deg"] / c["attitude_deg"], 1.5, "min"),
                 Check("midpoint max position error (m)", m["position_m"], 0.1),
                 Check("convergence ratio attitude 100/200 Hz, midpoint", m["attitude_deg"] /
                       res[("midpoint", 200.0)]["attitude_deg"], 4.5, "range", 3.5)]
    r.metrics.update({f"{k[0]}_{int(k[1])}hz": v for k, v in res.items()})
    return r


def _forward_turn():
    return sm.PlanarRobotTrajectory(14.0, speed=sm.Scalar(ramps=[(0.0, 2.0, 0.3), (11.0, 2.0, -0.3)]),
                                    heading=sm.Scalar(ramps=[(5.0, 3.0, D(90))]), name="forward_turn")


def s14_forward_then_turn():
    r = ScenarioResult(14, "forward_then_turn", "Ground robot: accelerate to 0.3 m/s, drive, turn +90 deg while "
                       "driving, drive, stop (14 s). Truth position by Gauss-Legendre quadrature.")
    _smooth(r, _forward_turn(), 5e-5, 2e-5, 2e-3, order_on=("position_m", "attitude_deg"))
    return r


def square_trajectory(side_m=2.0):
    speed, heading, t = [], [], 0.0
    cruise = (side_m - 0.8) / 0.4
    for _ in range(4):
        speed += [(t, 2.0, 0.4), (t + 2.0 + cruise, 2.0, -0.4)]
        heading.append((t + 4.0 + cruise + 0.5, 3.0, D(90)))
        t += 4.0 + cruise + 4.0
    return sm.PlanarRobotTrajectory(t, speed=sm.Scalar(ramps=speed), heading=sm.Scalar(ramps=heading), name="square")


def s15_square():
    r = ScenarioResult(15, "square", "Ground robot square, 2 m sides: drive, stop, turn +90 deg in place, four times "
                       "(40 s); returns to the start pose.")
    run, outs, pipe = _smooth(r, square_trajectory(), 3e-5, 2e-5, 2e-3, order_on=("position_m",))
    final = math.sqrt(sum(x * x for x in outs[-1].p))
    r.checks += [Check("final distance from the start (m)", final, 1e-6),
                 Check("final unwrapped yaw error vs 360 deg (deg)", abs(math.degrees(outs[-1].yaw_unwrapped) - 360.0),
                       1e-6)]
    r.metrics["final_position_m"] = list(outs[-1].p)
    return r


def s16_accel_bias():
    r = ScenarioResult(16, "accelerometer_bias", "Stationary, level. (a) Body accelerometer bias (0.02, -0.01, 0.005) "
                       "m/s^2 appearing after initialization: p = b t^2 / 2. (b) The same bias already present in the "
                       "startup window: leveling absorbs the horizontal part, only |f| - g integrates vertically.")
    b = (0.02, -0.01, 0.005)
    T = 20.0
    run = sm.sample(sm.EulerTrajectory(T), prefix_s=PREFIX_S)
    sm.add_bias(run, accel=b, from_tau=0.0)
    outs, pipe = navigate(run)
    err_a = max(math.sqrt(sum((o.p[i] - 0.5 * b[i] * o.elapsed_s ** 2) ** 2 for i in range(3))) for o in outs)
    run = sm.sample(sm.EulerTrajectory(T), prefix_s=PREFIX_S)
    sm.add_bias(run, accel=b, from_tau=None)
    outs_b, _ = navigate(run)
    excess = math.sqrt(b[0] ** 2 + b[1] ** 2 + (sm.G + b[2]) ** 2) - sm.G
    err_h = max(math.hypot(o.p[0], o.p[1]) for o in outs_b)
    err_z = max(abs(o.p[2] - 0.5 * excess * o.elapsed_s ** 2) for o in outs_b)
    r.checks += [Check("(a) max error vs b t^2 / 2 (m)", err_a, EXACT_P),
                 Check("(b) max horizontal position (m)", err_h, EXACT_P),
                 Check("(b) max vertical error vs (|f| - g) t^2 / 2 (m)", err_z, EXACT_P)]
    r.metrics.update(final_position_a_m=list(outs[-1].p), final_position_b_m=list(outs_b[-1].p),
                     analytic_final_a_m=[0.5 * x * T * T for x in b])
    return r


def s17_gyro_bias():
    r = ScenarioResult(17, "gyroscope_bias", "Stationary, level. (a) z gyro bias 0.001 rad/s after initialization: "
                       "yaw = b t, no position error. (b) x gyro bias 0.001 rad/s: roll = b t tilts gravity into y; "
                       "analytic y(t) = -g (t/b - sin(b t)/b^2) (t^3 growth).")
    T, bz, bx, g = 20.0, 0.001, 0.001, sm.G
    run = sm.sample(sm.EulerTrajectory(T), prefix_s=PREFIX_S)
    sm.add_bias(run, gyro=(0.0, 0.0, bz), from_tau=0.0)
    outs, _ = navigate(run)
    yaw_err = max(abs(o.yaw_unwrapped - bz * o.elapsed_s) for o in outs)
    pos_a = max(math.sqrt(sum(x * x for x in o.p)) for o in outs)
    run = sm.sample(sm.EulerTrajectory(T), prefix_s=PREFIX_S)
    sm.add_bias(run, gyro=(bx, 0.0, 0.0), from_tau=0.0)
    outs_b, _ = navigate(run)

    def analytic(t):
        return (0.0, -g * (t / bx - math.sin(bx * t) / bx ** 2), g * ((1.0 - math.cos(bx * t)) / bx ** 2 - 0.5 * t * t))
    rel = 0.0
    for o in outs_b[100:]:
        y = analytic(o.elapsed_s)
        rel = max(rel, math.sqrt(sum((o.p[i] - y[i]) ** 2 for i in range(3))) / math.sqrt(sum(v * v for v in y)))
    r.checks += [Check("(a) max yaw error vs b t (deg)", math.degrees(yaw_err), EXACT_A),
                 Check("(a) max position (m)", pos_a, EXACT_P),
                 Check("(b) max relative position error vs analytic (t >= 1 s)", rel, 1e-4)]
    r.metrics.update(final_position_b_m=list(outs_b[-1].p), analytic_final_b_m=list(analytic(T)),
                     final_roll_b_deg=math.degrees(outs_b[-1].euler[0]))
    return r


def s18_noise(runs=30, duration=30.0):
    """White measurement noise at the noise-model level: reproducibility and covariance consistency (numpy)."""
    r = ScenarioResult(18, "measurement_noise", f"Stationary, level, white noise at the measured MPU6500 densities. "
                       f"Same seed -> identical output; {runs} Monte Carlo runs of {duration:g} s compared with the "
                       f"propagated covariance (noise-only P0: zero initial bias uncertainty, zero bias random walk).")
    from calibration.noise import NoiseModel
    nm = NoiseModel.load()
    sa, sg = nm.accel_sample_sigma(0.01), nm.gyro_sample_sigma(0.01)

    def noisy(seed):
        run = sm.sample(sm.EulerTrajectory(duration), prefix_s=0.0)
        sm.add_white_noise(run, sa, sg, seed=seed)
        return run
    first = _direct(noisy(7))[0]
    again = _direct(noisy(7))[0]
    other = _direct(noisy(8))[0]
    r.checks.append(Check("same seed: max |difference| of final position (m)",
                          max(abs(a - b) for a, b in zip(first[-1].p, again[-1].p)), 0.0, "equal"))
    r.checks.append(Check("different seed: final positions differ (1 = yes)",
                          float(first[-1].p != other[-1].p), 1.0, "equal"))
    try:
        import numpy as np
    except ImportError:
        r.skipped = "numpy not installed: Monte Carlo consistency not evaluated"
        return r
    from algorithms.baseline_ins import load_config
    from algorithms.baseline_ins.config import BiasSigmas
    cfg = load_config().with_overrides(initial_bias_sigmas={k: BiasSigmas(0.0, 0.0) for k in
                                                            ("validated", "experimental", "baseline")},
                                       initial_velocity_sigma_m_s=0.0)
    _, cov_pipe = _direct(sm.sample(sm.EulerTrajectory(duration), prefix_s=0.0), config=cfg, covariance=True,
                          noise_model=_NoiseModelNoK(nm))
    P = cov_pipe.navigator.covariance.P[3:9, 3:9]         # velocity and attitude block (m/s, rad)
    Pinv = np.linalg.inv(P)
    errs = []
    for seed in range(100, 100 + runs):
        o = _direct(noisy(seed))[0][-1]
        # Truth: v = 0, level, yaw 0. For small angles the estimate's roll/pitch/yaw equal minus the nav-frame
        # attitude error; a common sign flip of the whole error vector does not change the NEES.
        errs.append([*o.v, o.euler[0], o.euler[1], o.yaw_unwrapped])
    errs = np.array(errs)
    nees = np.einsum("ij,jk,ik->i", errs, Pinv, errs)     # chi-square with 6 dof per run if consistent
    mean_nees = float(nees.mean())
    lo, hi = _chi2_mean_bounds(6, runs)
    r.checks.append(Check("mean NEES of velocity + attitude (6 dof, full covariance)", mean_nees, hi, "range", lo))
    sig = np.sqrt(np.diag(P))
    r.metrics.update(mean_nees=mean_nees, nees_bounds_99=[lo, hi], runs=runs,
                     empirical_std=errs.std(axis=0, ddof=1).tolist(), predicted_sigma=sig.tolist(),
                     order=["vx_m_s", "vy_m_s", "vz_m_s", "roll_rad", "pitch_rad", "yaw_rad"])
    return r


class _NoiseModelNoK:
    """Noise model view with zero bias random walk (noise-only consistency check)."""

    def __init__(self, nm):
        self._nm = nm
        self.gyro_N, self.accel_N = nm.gyro_N, nm.accel_N

    def recommended_value(self, name):
        if "random_walk" in name or "initial_bias" in name:
            return (0.0, 0.0, 0.0)
        return self._nm.recommended_value(name)

    def summary(self):
        return dict(self._nm.summary(), note="bias random walk set to zero for the noise-only check")


def _chi2_mean_bounds(dof, runs):
    """99 % bounds of the mean of `runs` independent chi-square(dof) variables (Wilson-Hilferty approximation)."""
    k = dof * runs
    z = 2.5758293035489
    lo = k * (1 - 2 / (9 * k) - z * math.sqrt(2 / (9 * k))) ** 3
    hi = k * (1 - 2 / (9 * k) + z * math.sqrt(2 / (9 * k))) ** 3
    return lo / runs, hi / runs


def _direct(run, config=None, covariance=False, noise_model=None):
    """Navigate from the TRUE initial attitude (no startup window): for noise statistics without leveling noise."""
    from algorithms.baseline_ins import NavigationPipeline, load_config
    from algorithms.baseline_ins.initialization import InitializationResult, SOURCE_INS_WINDOW
    from algorithms.baseline_ins import quaternion as quat
    profile = _profile("B")
    pipe = NavigationPipeline(profile, config=config or load_config(), covariance=covariance,
                              period_ns=run.period_ns, noise_model=noise_model)
    pipe.calibrator.set_gyro_bias((0.0, 0.0, 0.0), source="synthetic: true bias is zero")
    nav = pipe.navigator
    q0 = quat.from_matrix(run.truth_R[0])
    r0, p0, y0 = quat.to_euler(q0)
    nav.initializer.result = InitializationResult(True, SOURCE_INS_WINDOW, (), roll=r0, pitch=p0, yaw=y0, q0=q0,
                                                  accel_mean_body=run.f_body[0], up_body=(0.0, 0.0, 1.0),
                                                  note="synthetic test: true initial attitude")
    outs = [o for o in (pipe.process(s) for s in sm.raw_stream(run, profile, (0.0, 0.0, 0.0))) if o is not None]
    return outs, pipe


def s19_timestamp_gaps():
    r = ScenarioResult(19, "timestamp_faults", "Forward-then-turn motion with stream faults: (a) 2 missing samples "
                       "(30 ms step, bridged, DEGRADED); (b) 25 missing samples (260 ms > 50 ms limit: not integrated, "
                       "INVALID, state frozen); (c) a duplicated sample (ignored); (d) a backward timestamp (skipped, "
                       "bridged); (e) a non-finite sample (skipped, bridged).")
    traj = _forward_turn()
    clean_run = sm.sample(traj, prefix_s=PREFIX_S)
    clean, _ = navigate(clean_run)
    k0 = clean_run.nav_start_index + 600       # tau = 6 s, during the turn

    def faulty(mutate):
        run = sm.sample(traj, prefix_s=PREFIX_S)
        mutate(run)
        outs, pipe = navigate(run)
        return run, outs, pipe
    run, outs, pipe = faulty(lambda rr: sm.drop(rr, [k0, k0 + 1]))
    c = sm.compare(run, outs)
    gaps = [o for o in outs if o.step == "propagated_gap"]
    r.checks += [Check("(a) status degraded (1 = yes)", float(pipe.status == "degraded"), 1.0, "equal"),
                 Check("(a) bridged steps", float(len(gaps)), 1.0, "equal"),
                 Check("(a) bridged dt (s)", gaps[0].dt_s if gaps else -1.0, 0.03 + 1e-12, "range", 0.03 - 1e-12),
                 Check("(a) max position error after bridging (m)", c["max"]["position_m"], 1e-3)]
    run, outs, pipe = faulty(lambda rr: sm.drop(rr, list(range(k0, k0 + 25))))
    rejected = [i for i, o in enumerate(outs) if o.step == "rejected_gap"]
    frozen = outs[rejected[0] - 1].p if rejected else None
    after = outs[rejected[0]:] if rejected else []
    r.checks += [Check("(b) status invalid (1 = yes)", float(pipe.status == "invalid"), 1.0, "equal"),
                 Check("(b) rejected steps", float(len(rejected)), 1.0, "equal"),
                 Check("(b) max |position change| after the rejected gap (m)",
                       max((max(abs(a - b) for a, b in zip(o.p, frozen)) for o in after), default=0.0), 0.0, "equal"),
                 Check("(b) outputs after the gap that are not halted/rejected",
                       float(sum(o.step not in ("halted", "rejected_gap") for o in after)), 0.0, "equal")]
    run, outs, pipe = faulty(lambda rr: sm.duplicate(rr, k0))
    diff = max(max(abs(a - b) for a, b in zip(o.p, c_.p)) for o, c_ in
               zip([o for o in outs if o.step != "skipped"], clean))
    r.checks += [Check("(c) duplicate: max |p - p_clean| (m)", diff, 0.0, "equal"),
                 Check("(c) status ok (1 = yes)", float(pipe.status == "ok"), 1.0, "equal")]
    run, outs, pipe = faulty(lambda rr: sm.set_timestamp(rr, k0, rr.t_ns[k0 - 5]))
    skipped = [o for o in outs if o.step == "skipped"]
    r.checks += [Check("(d) backward timestamp skipped", float(len(skipped)), 1.0, "equal"),
                 Check("(d) status degraded (1 = yes)", float(pipe.status == "degraded"), 1.0, "equal")]
    run, outs, pipe = faulty(lambda rr: sm.make_non_finite(rr, k0))
    c = sm.compare(run, outs)
    r.checks += [Check("(e) non-finite skipped", float(sum(o.step == "skipped" for o in outs)), 1.0, "equal"),
                 Check("(e) status degraded (1 = yes)", float(pipe.status == "degraded"), 1.0, "equal"),
                 Check("(e) max position error (m)", c["max"]["position_m"], 1e-3)]
    return r


def s20_saturation():
    r = ScenarioResult(20, "saturation", "Forward-then-turn motion. (a) One accelerometer sample at full scale: "
                       "skipped and bridged (DEGRADED). (b) One gyroscope sample at full scale: navigation stops "
                       "(INVALID).")
    traj = _forward_turn()
    run = sm.sample(traj, prefix_s=PREFIX_S)
    k0 = run.nav_start_index + 600
    sm.saturate_accel(run, k0, axis=0)
    outs, pipe = navigate(run)
    c = sm.compare(run, outs)
    r.checks += [Check("(a) status degraded (1 = yes)", float(pipe.status == "degraded"), 1.0, "equal"),
                 Check("(a) accel-saturated samples skipped", float(pipe.navigator.counts["accel_saturated"]), 1.0,
                       "equal"),
                 Check("(a) max position error (m)", c["max"]["position_m"], 1e-3)]
    run = sm.sample(traj, prefix_s=PREFIX_S)
    sm.saturate_gyro(run, k0, axis=2)
    outs, pipe = navigate(run)
    halted = sum(o.step == "halted" for o in outs)
    r.checks += [Check("(b) status invalid (1 = yes)", float(pipe.status == "invalid"), 1.0, "equal"),
                 Check("(b) halted outputs after the saturated sample", float(halted), float(len(outs) - 601), "equal")]
    r.metrics["invalid_reason_b"] = pipe.navigator.invalid_reason
    return r


SCENARIOS = (s01_stationary_level, s02_stationary_inclined, s03_constant_accel_x, s04_constant_accel_y,
             s05_constant_velocity, s06_accel_decel, s07_yaw_positive_90, s08_yaw_negative_90, s09_yaw_720,
             s10_roll, s11_pitch, s12_combined, s13_coning, s14_forward_then_turn, s15_square, s16_accel_bias,
             s17_gyro_bias, s18_noise, s19_timestamp_gaps, s20_saturation)


def run_all(numbers=None, progress=None):
    results = []
    for fn in SCENARIOS:
        number = int(fn.__name__[1:3])
        if numbers and number not in numbers:
            continue
        res = fn()
        results.append(res)
        if progress:
            progress(f"  {res.number:2d} {res.name:24s} {'PASS' if res.passed else ('SKIP' if res.skipped else 'FAIL')}")
    return results
