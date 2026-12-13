"""Labelled synthetic vehicle scenarios of stage S3: NHC-compliant motion and constraint violations.

VehicleTrajectory (pure Python, analytic, independent of the navigator under test): a differential-drive vehicle on a
level floor. The constraint point c (e.g. the driven-axle centre on the floor) moves with forward speed s(t) along
the vehicle x axis, heading psi(t), an optional lateral slip velocity u(t) (vehicle y; a lateral NHC violation) and
an optional heave z(t) (navigation z; a vertical violation, e.g. a bump). The IMU sits at -l from c (l = c - IMU,
vehicle frame, metres) and may be rotated against the vehicle by a fixed mounting error M (roll, pitch, yaw):

    v_c = Rz(psi) (s, u, 0) + (0, 0, z')
    p_IMU = p_c - Rz(psi) l,   v_IMU = v_c - psi' Rz(psi) (-l_y, l_x, 0)
    a_IMU = Rz(psi) [(s', u', 0) + psi' (-u, s, 0)] + (0, 0, z'') - psi'' Rz(psi) (-l_y, l_x, 0)
            + psi'^2 Rz(psi) (l_x, l_y, 0)
    R_IMU = Rz(psi) M,   w_B = M^T (0, 0, psi')

Errors: the S2 error model (analysis.aided_evaluation.scenarios._errors: accelerometer bias on EVERY sample, absorbed
by the leveling as P0 models; residual gyro bias from the first navigation epoch; white noise at the noise-model
densities). Seeds: DEV_SEED_BASE for the development (tuning) variants, EVAL_SEED_BASE for the evaluation variants;
truth is evaluation-only and never reaches an estimator.
"""
from dataclasses import dataclass, field
import math
from typing import List, Optional, Tuple

from analysis import synthetic_motion as sm
from analysis.aided_evaluation import scenarios as S2

D = math.radians
DEV_SEED_BASE = 2026121500       # tuning (development) variants of the scenarios
EVAL_SEED_BASE = 2026121600      # evaluation variants (never used for a tuning decision)
ZERO = sm.Scalar()


class VehicleTrajectory(sm.PlanarRobotTrajectory):
    """See the module docstring. Subclass of PlanarRobotTrajectory: positions by the same Gauss-Legendre quadrature."""

    def __init__(self, duration_s, speed, heading, slip=ZERO, heave=ZERO, lever=(0.0, 0.0, 0.0),
                 mounting_rpy=(0.0, 0.0, 0.0), name="vehicle"):
        super().__init__(duration_s, speed, heading, name)
        self.slip, self.heave, self.lever = slip, heave, tuple(float(x) for x in lever)
        self.M = sm.euler_matrix(*mounting_rpy)

    def _rz(self, t):
        return sm.rot_z(self.heading.value(t))

    def velocity(self, t):
        psi, dpsi = self.heading.value(t), self.heading.d1(t)
        c, si = math.cos(psi), math.sin(psi)
        s, u = self.speed.value(t), self.slip.value(t)
        lx, ly, _ = self.lever
        jx, jy = -ly, lx                                   # e_z x l
        return (c * s - si * u - dpsi * (c * jx - si * jy),
                si * s + c * u - dpsi * (si * jx + c * jy),
                self.heave.d1(t))

    def accel_nav(self, t):
        psi, dpsi, ddpsi = self.heading.value(t), self.heading.d1(t), self.heading.d2(t)
        c, si = math.cos(psi), math.sin(psi)
        s, ds, u, du = self.speed.value(t), self.speed.d1(t), self.slip.value(t), self.slip.d1(t)
        lx, ly, _ = self.lever
        bx = ds - dpsi * u + ddpsi * ly + dpsi * dpsi * lx      # vehicle-frame acceleration of the IMU
        by = du + dpsi * s - ddpsi * lx + dpsi * dpsi * ly
        return (c * bx - si * by, si * bx + c * by, self.heave.d2(t))

    def attitude(self, t):
        return sm._mm(self._rz(t), self.M)

    def euler(self, t):
        R = self.attitude(t)
        return (math.atan2(R[2][1], R[2][2]), -math.asin(max(-1.0, min(1.0, R[2][0]))), math.atan2(R[1][0], R[0][0]))

    def omega_body(self, t):
        return sm._mv(sm._mt(self.M), (0.0, 0.0, self.heading.d1(t)))


@dataclass
class VehicleScenario:
    key: str
    name: str
    category: str                     # compliant | violation
    description: str
    expectation: str
    run: object
    labels: List[bool]
    lever: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    violation_s: List[Tuple[float, float]] = field(default_factory=list)   # (start, end) motion times
    seed: Optional[int] = None


def _pulse(t0, rise, hold, amp):
    """Smooth pulse: 0 -> amp over `rise`, hold, back to 0 over `rise` (exact derivatives, S2 ramp shape)."""
    return sm.Scalar(ramps=((t0, rise, amp), (t0 + rise + hold, rise, -amp)))


def _drive_profile(legs, t0=3.0, v=0.5, ramp=1.0, turn_s=2.0, stop_s=2.0):
    """Speed and heading of `legs` (cruise seconds, turn angle rad) with stops around each in-place turn."""
    speed, heading, t = [], [], t0
    for cruise, turn in legs:
        speed += [(t, ramp, v), (t + ramp + cruise, ramp, -v)]
        t += 2 * ramp + cruise + stop_s
        if turn:
            heading.append((t, turn_s, turn))
            t += turn_s + stop_s
    return sm.Scalar(ramps=tuple(speed)), sm.Scalar(ramps=tuple(heading)), t + 2.0


def _arc_profile(t0=3.0, v=0.6, ramp=1.5, cruise=30.0, turns=((5.0, 4.0, D(120)), (14.0, 3.0, D(-200)),
                                                               (22.0, 4.0, D(170)))):
    """Continuous driving with curved segments (turns while moving): heading ramps during the cruise."""
    speed = sm.Scalar(ramps=((t0, ramp, v), (t0 + ramp + cruise, ramp, -v)))
    heading = sm.Scalar(ramps=tuple((t0 + ramp + a, d, ang) for a, d, ang in turns))
    return speed, heading, t0 + 2 * ramp + cruise + 3.0


def _labels(run):
    return sm.stationary_labels(run)


def _finish(key, name, category, traj, description, expectation, seed_base, offset, lever=(0.0, 0.0, 0.0),
            violation_s=(), mutate=None):
    run = sm.sample(traj, prefix_s=S2.PREFIX_S)
    labels = _labels(run)
    seed = seed_base + offset
    S2._errors(run, seed)
    if mutate:
        mutate(run)
    return VehicleScenario(key, name, category, description, expectation, run, labels, tuple(lever),
                           list(violation_s), seed)


# --- scenario definitions --------------------------------------------------------------------------------------------

def c1_square(seed_base=EVAL_SEED_BASE):
    sp, hd, T = _drive_profile([(6.0, D(90))] * 4)
    return _finish("C1", "square_stops", "compliant", VehicleTrajectory(T, sp, hd, name="square"),
                   "Four 4 m legs at 0.5 m/s, stops and 90 deg turns in place (NHC holds exactly).",
                   "NHC bounds lateral/vertical velocity error between stops; position and yaw stay unobservable.",
                   seed_base, 1)


def c2_curves(seed_base=EVAL_SEED_BASE):
    sp, hd, T = _arc_profile()
    return _finish("C2", "continuous_curves", "compliant", VehicleTrajectory(T, sp, hd, name="curves"),
                   "33 s of continuous driving at 0.6 m/s with three turns while moving (up to 67 deg/s); no stop "
                   "between start and end.",
                   "Without stops ZUPT cannot help; NHC alone bounds the lateral/vertical velocity error.",
                   seed_base, 2)


def c3_pivot_lever(seed_base=EVAL_SEED_BASE):
    lever = (-0.25, 0.05, 0.0)
    sp, hd, T = _drive_profile([(4.0, D(180)), (4.0, D(-180))], turn_s=3.0)
    return _finish("C3", "pivot_with_lever_arm", "compliant",
                   VehicleTrajectory(T, sp, hd, lever=lever, name="pivot_lever"),
                   "Drive, 180 deg turn in place, drive back; the IMU sits 0.25 m ahead and 0.05 m right of the "
                   "constraint point (l = c - IMU = (-0.25, 0.05, 0) m).",
                   "The configured lever arm makes the constraint exact; a zero lever arm sees omega x l as a "
                   "violation during the turns.", seed_base, 3, lever=lever)


def v1_skid_turn(seed_base=EVAL_SEED_BASE):
    sp, hd, T = _arc_profile(turns=((6.0, 2.0, D(150)), (16.0, 2.0, D(-150))))
    slip = sm.SumScalar(_pulse(4.5 + 6.0, 0.3, 0.6, -0.2), _pulse(4.5 + 16.0, 0.3, 0.6, 0.2))
    return _finish("V1", "skid_in_fast_turns", "violation", VehicleTrajectory(T, sp, hd, slip=slip, name="skid"),
                   "Two fast turns while moving (75 deg/s peak) with an outward lateral skid of 0.2 m/s for 1.2 s each.",
                   "The skid violates the lateral constraint; the yaw-rate validity check should skip most of it; "
                   "the gate rejects the rest or the error is absorbed.", seed_base, 11,
                   violation_s=[(10.5, 11.7), (20.5, 21.7)])


def v2_side_push(seed_base=EVAL_SEED_BASE):
    sp, hd, T = _drive_profile([(16.0, 0.0)])
    slip = _pulse(8.0, 0.5, 1.5, 0.15)
    return _finish("V2", "sideways_push", "violation", VehicleTrajectory(T, sp, hd, slip=slip, name="push"),
                   "Straight drive at 0.5 m/s; the robot is pushed sideways at 0.15 m/s for 2.5 s (low yaw rate: no "
                   "validity check fires).",
                   "A violation that no causal check can see: NHC pulls the lateral velocity to zero (position error "
                   "about the pushed distance); the gate / adaptive R limit the damage.", seed_base, 12,
                   violation_s=[(8.0, 10.5)])


def v3_bumps(seed_base=EVAL_SEED_BASE):
    sp, hd, T = _drive_profile([(16.0, 0.0)])
    heave = sm.SumScalar(*[_pulse(t, 0.15, 0.0, 0.02) for t in (6.0, 9.0, 12.0, 15.0)])
    return _finish("V3", "bumps", "violation", VehicleTrajectory(T, sp, hd, heave=heave, name="bumps"),
                   "Straight drive over four 2 cm bumps (0.3 s each, vertical speed up to 0.27 m/s, vertical "
                   "acceleration up to 5.5 m/s^2).",
                   "Short vertical violations; the specific-force validity check skips the bump epochs.", seed_base, 13,
                   violation_s=[(t, t + 0.3) for t in (6.0, 9.0, 12.0, 15.0)])


def v4_mounting(yaw_deg=2.0, seed_base=EVAL_SEED_BASE):
    sp, hd, T = _drive_profile([(6.0, D(90))] * 4)
    return _finish(f"V4_{yaw_deg:g}", f"mounting_yaw_{yaw_deg:g}deg", "violation",
                   VehicleTrajectory(T, sp, hd, mounting_rpy=(0.0, 0.0, D(yaw_deg)), name="mounting"),
                   f"Square drive; the IMU is yawed by {yaw_deg:g} deg against the vehicle (identity assumed).",
                   "Forward speed leaks into the IMU lateral axis (0.5 m/s x sin(err)): a persistent bias in the "
                   "constraint; the mounting must be measured.", seed_base, 14 + int(yaw_deg))


def build_all(seed_base=EVAL_SEED_BASE, only=None):
    builders = [("C1", c1_square), ("C2", c2_curves), ("C3", c3_pivot_lever), ("V1", v1_skid_turn),
                ("V2", v2_side_push), ("V3", v3_bumps), ("V4_2", lambda sb: v4_mounting(2.0, sb)),
                ("V4_5", lambda sb: v4_mounting(5.0, sb))]
    return [b(seed_base) for k, b in builders if only is None or k in only]
