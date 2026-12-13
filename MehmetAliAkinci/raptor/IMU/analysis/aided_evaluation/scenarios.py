"""Labelled synthetic scenarios of stage S2 (pure Python generators from analysis/synthetic_motion.py).

Every scenario: a trajectory with known truth (position, velocity, attitude, body rate, navigation acceleration),
body-frame specific force f_B = R^T (a_N - g_N), a 30 s stationary startup prefix, white noise at the noise-model
densities, residual biases, optional stream faults, and per-sample ground-truth labels (stationary = true velocity,
acceleration and body rate exactly zero; a vibrating platform is labelled by its mean motion). Truth and labels are
EVALUATION ONLY: they never reach an estimator (the oracle detector, oracle.py, is a separate offline upper bound).

Seeds: configs/ins/zupt_zaru_partitions.yaml (synthetic.seeds.scenario_base + scenario number). No threshold or
filter parameter is fitted to these scenarios.
"""
from dataclasses import dataclass, field
import math
from typing import Callable, List, Optional

from analysis import synthetic_motion as sm

D = math.radians
PREFIX_S = 30.0
SEED_BASE = 2026121300
# Residual errors common to every scenario (unless a scenario says otherwise):
RESID_GYRO = (1.0e-4, -0.6e-4, 1.1e-4)        # rad/s from the first navigation epoch (0.0057, -0.0034, 0.0063 deg/s)
ACCEL_BIAS = (0.02, -0.015, 0.025)            # m/s^2 on every sample (leveling absorbs its horizontal part)


@dataclass
class Scenario:
    number: str
    name: str
    category: str                     # stationary | motion | ambiguity | fault
    description: str
    expectation: str
    run: object
    labels: List[bool]
    events: List[str] = field(default_factory=list)
    variant_of: Optional[str] = None

    @property
    def duration_s(self):
        return self.run.tau[-1]


def _noise_sigmas():
    from calibration.noise import NoiseModel
    nm = NoiseModel.load()
    return nm.accel_sample_sigma(0.01), nm.gyro_sample_sigma(0.01), nm


def _errors(run, seed, gyro=RESID_GYRO, accel=ACCEL_BIAS, noise_scale=1.0):
    sa, sg, _ = _noise_sigmas()
    sm.add_bias(run, accel=accel)
    sm.add_bias(run, gyro=gyro, from_tau=0.0)
    if noise_scale > 0:
        sm.add_white_noise(run, tuple(x * noise_scale for x in sa), tuple(x * noise_scale for x in sg), seed=seed)


def _make(number, name, category, traj, description, expectation, seed_offset=0, reference=None, mutate=None,
          errors=True, variant_of=None, **err):
    run = sm.sample(traj, prefix_s=PREFIX_S)
    labels = sm.stationary_labels(run, sm.sample(reference, prefix_s=PREFIX_S) if reference else None)
    if errors:
        _errors(run, SEED_BASE + seed_offset, **err)
    if mutate:
        mutate(run)
    return Scenario(number, name, category, description, expectation, run, labels,
                    events=[e[1] for e in run.events], variant_of=variant_of)


def _ramps(segments):
    """Scalar from (t_start, duration, delta) ramps."""
    return sm.Scalar(ramps=tuple(segments))


# --- scenario definitions ----------------------------------------------------------------------------------------------

def s01():
    _, _, nm = _noise_sigmas()

    def mutate(run):
        sm.add_bias_random_walk(run, nm.recommended_value("gyro_bias_random_walk_K_rad_s_per_sqrt_s"),
                                nm.recommended_value("accel_bias_random_walk_K_m_s2_per_sqrt_s"), seed=SEED_BASE + 101)
    return _make("01", "long_stationary", "stationary", sm.EulerTrajectory(300.0),
                 "300 s at rest, level; white noise, residual biases and bias random walks at the provisional K.",
                 "Detector stationary after the window fills; ZUPT bounds velocity, ZARU tracks the gyro bias; "
                 "position and yaw stay unobservable (sigma grows).", 1, mutate=mutate)


def s02():
    def gyro(t):
        return (D(0.02) * t / 300.0, 0.0, D(0.01) * math.sin(2 * math.pi * t / 120.0))
    return _make("02", "stationary_gyro_bias_drift", "stationary", sm.EulerTrajectory(300.0),
                 "300 s at rest; gyro bias drifting linearly (x: 0.02 deg/s over 300 s) and sinusoidally (z: 0.01 "
                 "deg/s, period 120 s) on top of the residual bias.",
                 "ZARU tracks the drifting bias (lag set by the random-walk K and R); baseline yaw/tilt drift grows.",
                 2, mutate=lambda run: sm.add_bias_profile(run, gyro=gyro, label="gyro bias drift"))


def _square_with_stops(side=2.0, move_s=5.0, stop_s=3.0, turn_s=3.0, t0=5.0, sides=4):
    xs, ys, yaw = [], [], []
    t = t0
    heading = 0.0
    for k in range(sides):
        dx, dy = side * math.cos(heading), side * math.sin(heading)
        if abs(dx) > 1e-12:
            xs.append((t, move_s, dx))
        if abs(dy) > 1e-12:
            ys.append((t, move_s, dy))
        t += move_s + stop_s
        yaw.append((t, turn_s, D(90.0)))
        heading += math.pi / 2
        t += turn_s + stop_s
    return sm.EulerTrajectory(t + 2.0, x=_ramps(xs), y=_ramps(ys), yaw=_ramps(yaw), name="square_stops"), t + 2.0


def s03():
    traj, _ = _square_with_stops()
    return _accel_bias_case(traj)


def _accel_bias_case(traj):
    sc = _make("03", "accelerometer_bias", "motion", traj,
               "Square with stops and 90 deg turns in place; an accelerometer bias step (0.04, -0.03, 0.05) m/s^2 at "
               "the first navigation epoch (NOT absorbed by the leveling) on top of the common bias.",
               "Vertical accelerometer bias observable from ZUPT at once; horizontal components only after attitude "
               "changes between stops (weakly observable).", 3,
               mutate=lambda run: sm.add_bias(run, accel=(0.04, -0.03, 0.05), from_tau=0.0))
    return sc


def s04():
    traj = sm.EulerTrajectory(120.0, roll=sm.Scalar(D(25.0)), pitch=sm.Scalar(D(-15.0)), yaw=sm.Scalar(D(30.0)))
    return _make("04", "inclined_stationary", "stationary", traj,
                 "120 s at rest, roll 25 deg, pitch -15 deg, yaw 30 deg.",
                 "Same as level: gravity is not along a body axis, so every body gyro bias projects on the vertical "
                 "partly; yaw and position remain unobservable.", 4)


def _stop_and_go(cycles=8, dist=1.0, move_s=4.0, stop_s=5.0, t0=5.0):
    xs = [(t0 + k * (move_s + stop_s), move_s, dist) for k in range(cycles)]
    return sm.EulerTrajectory(t0 + cycles * (move_s + stop_s), x=_ramps(xs), name="stop_and_go")


def s05():
    return _make("05", "stop_and_go", "motion", _stop_and_go(),
                 "8 cycles: 1 m along x in 4 s (peak 0.5 m/s, 0.39 m/s^2), then 5 s at rest.",
                 "ZUPT at every stop resets the velocity error and calibrates tilt/vertical accelerometer bias.", 5)


def s06():
    xs = []
    t = 4.0
    for _ in range(2):
        xs += [(t, 12.0, 0.5), (t + 16.0, 12.0, -0.5)]
        t += 32.0
    return _make("06", "slow_forward_backward", "motion", sm.EulerTrajectory(t, x=_ramps(xs)),
                 "0.5 m forward in 12 s, 4 s stop, 0.5 m back in 12 s, 4 s stop, twice (peak 0.083 m/s, 0.022 m/s^2).",
                 "The specific-force change (0.022 m/s^2) lies below the accelerometer thresholds and there is no "
                 "rotation: the detector cannot see this motion (false stationary). Gate must reject large velocity "
                 "residuals; small ones are accepted and bias the solution.", 6)


def s07():
    traj = sm.EulerTrajectory(70.0, x=sm.CruiseScalar(0.5, 5.0, 2.0, 47.0), name="cruise")
    return _make("07", "constant_velocity", "ambiguity", traj,
                 "5 s rest, accelerate to 0.5 m/s in 2 s, 40 s at constant velocity, decelerate in 2 s, 21 s rest.",
                 "Constant velocity is indistinguishable from rest: the detector declares 'stationary' during the "
                 "cruise; only the innovation gate (the filter KNOWS it moves at 0.5 m/s) prevents a false ZUPT.", 7)


def s08():
    yaw = _ramps([(10.0, 60.0, D(3.0)), (80.0, 60.0, D(12.0)), (150.0, 12.0, D(360.0))])
    return _make("08", "slow_and_in_place_rotation", "motion", sm.EulerTrajectory(172.0, yaw=yaw),
                 "Rotation in place about z: 3 deg in 60 s (peak 0.1 deg/s), 12 deg in 60 s (peak 0.4 deg/s), then "
                 "360 deg in 12 s (peak 60 deg/s), with 10 s stops between.",
                 "The 0.1 deg/s rotation is below the gyro noise floor of a 0.5 s window: classified stationary; "
                 "ZARU's gate is the only protection. The 360 deg turn is detected.", 8)


def s09a():
    traj, _ = _square_with_stops()
    return _make("09a", "square_with_stops", "motion", traj,
                 "2 m square: 5 s per side, 3 s stops, 90 deg turns in place (3 s).",
                 "ZUPT at each stop; ZARU during stops; heading error stays at the yaw drift of the gyro bias residual.",
                 9)


def s09b():
    speed = sm.Scalar(ramps=((3.0, 2.0, 0.4), (33.0, 2.0, -0.4)))
    heading = sm.Scalar(ramps=tuple((7.0 + 7.0 * k, 3.0, D(90.0)) for k in range(4)))
    traj = sm.PlanarRobotTrajectory(45.0, speed, heading, name="square_no_stops")
    return _make("09b", "square_without_stops", "motion", traj,
                 "Continuous 0.4 m/s square with 90 deg turns while driving (no stop for 32 s), rest at both ends.",
                 "No stationary period during motion: no update; aided = unaided until the final stop.", 10)


def s10():
    xs, t = [], 5.0
    for _ in range(15):
        xs.append((t, 0.5, 0.1))
        t += 0.9                                   # 0.4 s stops: shorter than window + min duration
    for _ in range(10):
        xs.append((t, 0.5, 0.1))
        t += 1.5                                   # 1.0 s stops
    return _make("10", "short_bursts_and_stops", "motion", sm.EulerTrajectory(t + 5.0, x=_ramps(xs)),
                 "15 bursts of 0.1 m in 0.5 s with 0.4 s stops, then 10 bursts with 1.0 s stops.",
                 "Stops shorter than the 0.5 s window + 0.3 s minimum duration are missed (by design: fewer false "
                 "ZUPTs, at the cost of recall).", 11)


def _vibration(amp_z, amp_roll_rad, t_on, t_off, freq=25.0):
    return sm.SineScalar(amp_z, freq, t_on, t_off), sm.SineScalar(amp_roll_rad, freq, t_on, t_off)


def s11(level="mild"):
    a_z, a_r = (2.0e-6, D(0.0003)) if level == "mild" else (2.0e-5, D(0.002))
    vz, vr = _vibration(a_z, a_r, 2.0, 68.0)
    xs = [(30.0, 10.0, 2.0)]
    base = sm.EulerTrajectory(70.0, x=_ramps(xs), name="vibration_base")
    traj = sm.EulerTrajectory(70.0, x=_ramps(xs), z=vz, roll=vr, name=f"vibration_{level}")
    acc = (2 * math.pi * 25.0) ** 2 * a_z
    rate = 2 * math.pi * 25.0 * math.degrees(a_r)
    return _make("11" + ("a" if level == "mild" else "b"), f"vibration_{level}", "motion", traj,
                 f"25 Hz platform vibration (vertical {acc:.2f} m/s^2, roll rate {rate:.2f} deg/s amplitude) at rest "
                 "(2-30 s), while moving 2 m (30-40 s) and at rest again; labels from the motion without vibration.",
                 "Mild: stationary detected through the vibration. Strong: the window variance exceeds the "
                 "quiet-table thresholds, the stop is not detected (no ZUPT: missed opportunity, not a false update).",
                 12 if level == "mild" else 13, reference=base)


def s12():
    traj = _stop_and_go(cycles=4)

    def mutate(run):
        k0 = run.nav_start_index
        for d in (int(7.0 * 100), int(7.0 * 100) + 1, int(7.0 * 100) + 2):     # mid first motion
            sm.saturate_accel(run, k0 + d, axis=0)
        sm.saturate_gyro(run, k0 + int(25.0 * 100), axis=2)                     # mid third motion
    return _make("12", "saturation", "fault", traj,
                 "Stop-and-go; three consecutive saturated accelerometer samples in the first motion (skipped and "
                 "bridged), one saturated gyro sample in the third motion.",
                 "Accelerometer saturation: detector window cleared, navigation DEGRADED. Gyro saturation: navigation "
                 "INVALID (S1 policy, the rotation is unknowable); no further update.", 14, mutate=mutate)


def s13():
    traj = _stop_and_go(cycles=4)

    def mutate(run):
        k0 = run.nav_start_index
        sm.drop(run, [k0 + 1000, k0 + 1001, k0 + 1002])          # 40 ms step inside the 2nd stop: bridged
        sm.make_non_finite(run, k0 + 1900)                         # inside the 3rd stop
        sm.duplicate(run, k0 + 2700)
        sm.drop(run, list(range(k0 + 3500, k0 + 3530)))            # 310 ms gap: navigation INVALID
    return _make("13", "timestamp_gaps_invalid", "fault", traj,
                 "Stop-and-go with a 3-sample gap and a non-finite sample during stops, a duplicated sample, and a "
                 "30-sample gap (310 ms) near the end.",
                 "Small gap: bridged (DEGRADED), detector reset, ZUPT resumes after a new window. Non-finite: skipped, "
                 "detector reset. Large gap: INVALID, navigation and updates stop.", 15, mutate=mutate)


def s14():
    def gyro(t):
        e = 1.0 - math.exp(-t / 60.0)
        return (D(0.03) * e, 0.0, D(0.05) * e)

    def accel(t):
        return (0.0, 0.0, 0.03 * (1.0 - math.exp(-t / 60.0)))
    return _make("14", "temperature_like_bias", "motion", _stop_and_go(cycles=18, move_s=4.0, stop_s=6.0),
                 "180 s stop-and-go with a warm-up-like exponential bias transient (time constant 60 s): gyro x 0.03, "
                 "z 0.05 deg/s, accelerometer z 0.03 m/s^2.",
                 "The bias change exceeds the provisional random walk; ZARU/ZUPT innovations grow until the estimate "
                 "catches up (NIS above 3 during the transient).", 16,
                 mutate=lambda run: sm.add_bias_profile(run, gyro=gyro, accel=accel, label="exponential transient"))


def s15():
    _, _, nm = _noise_sigmas()
    kg = tuple(10 * x for x in nm.recommended_value("gyro_bias_random_walk_K_rad_s_per_sqrt_s"))
    ka = tuple(10 * x for x in nm.recommended_value("accel_bias_random_walk_K_m_s2_per_sqrt_s"))
    return _make("15", "combined_mems_errors", "motion", _stop_and_go(cycles=18, move_s=4.0, stop_s=6.0),
                 "180 s stop-and-go with white noise x1.5 and bias random walks at 10x the provisional K.",
                 "Errors larger than the filter's noise model: NIS/NEES show the mismatch; aiding still bounds the "
                 "velocity.", 17, noise_scale=1.5,
                 mutate=lambda run: sm.add_bias_random_walk(run, kg, ka, seed=SEED_BASE + 115))


def s16():
    xs, t = [], 5.0
    for _ in range(3):
        xs.append((t, 0.6, 0.5))       # sharp: peak 8.7 m/s^2
        t += 0.6 + 5.0
        xs.append((t, 8.0, 0.5))       # smooth: peak 0.049 m/s^2
        t += 8.0 + 5.0
    return _make("16", "transitions", "motion", sm.EulerTrajectory(t, x=_ramps(xs)),
                 "Alternating sharp (0.5 m in 0.6 s) and smooth (0.5 m in 8 s) starts and stops with 5 s rests.",
                 "Sharp onsets: exit within a few samples (instantaneous test). Smooth onsets: the specific force stays "
                 "near the thresholds for seconds: late exit, false stationary at the start/end of the motion.", 18)


def s17(variant):
    """Ambiguity: identical IMU samples for rest and constant velocity (same noise seed and biases)."""
    if variant == "rest":
        traj = sm.EulerTrajectory(70.0, name="rest")
        desc = "Reference: 70 s at rest (same noise realization as 17b/17c)."
    elif variant == "cruise":
        traj = sm.EulerTrajectory(70.0, x=sm.CruiseScalar(0.5, 5.0, 2.0, 67.0), name="cruise_0.5")
        desc = "Accelerate to 0.5 m/s in 2 s, then 60 s at constant velocity (same noise realization as 17a)."
    else:
        traj = sm.EulerTrajectory(70.0, x=sm.CruiseScalar(0.02, 5.0, 2.0, 67.0), name="creep_0.02")
        desc = "Accelerate to 0.02 m/s in 2 s, then 60 s of creep at constant velocity (same noise as 17a)."
    letter = {"rest": "a", "cruise": "b", "creep": "c"}[variant]
    return _make("17" + letter, f"ambiguity_{variant}", "ambiguity", traj, desc,
                 "From 7.5 s on, the IMU samples of 17a, 17b and 17c are IDENTICAL, so every detector output is "
                 "identical. 17b: the 0.5 m/s velocity estimate makes the ZUPT innovation fail the gate. 17c: the "
                 "0.02 m/s residual passes the gate; ZUPT freezes a creeping robot (position error grows).",
                 19, variant_of="17")


BUILDERS = [("01", s01), ("02", s02), ("03", s03), ("04", s04), ("05", s05), ("06", s06), ("07", s07), ("08", s08),
            ("09a", s09a), ("09b", s09b), ("10", s10), ("11a", lambda: s11("mild")), ("11b", lambda: s11("strong")),
            ("12", s12), ("13", s13), ("14", s14), ("15", s15), ("16", s16), ("17a", lambda: s17("rest")),
            ("17b", lambda: s17("cruise")), ("17c", lambda: s17("creep"))]


def build_all(only=None):
    """Scenarios whose number (e.g. "05", "11a") or number stem ("11", "17") is in `only` (None: all)."""
    out = []
    for number, builder in BUILDERS:
        if only is None or number in only or number.rstrip("abc") in only:
            out.append(builder())
    return out
