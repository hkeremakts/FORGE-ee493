"""IMU-only 2D odometry. No hardware access and no third-party packages.

live.py (on the Pi) and analyze.py (CSV replay) both use this module, so the same
samples and the same Params always give the same result.

Frame: origin and heading are those of the IMU at the end of calibration.
x forward, y left, z up, yaw counter-clockwise (the IMU lies flat, X forward, Z up).
Units: s, g, deg/s in; m, m/s, deg out.

Three algorithms, chosen with Params.algorithm:
  "tilt"  (default) Roll, pitch and yaw from all three gyro axes. The accelerometer corrects roll and
          pitch from gravity while standing still, and while moving only when the reading is
          close to 1 g and to the expected gravity direction and the gyro is quiet. Gravity is
          removed in the world frame, so a tilt change is not taken for acceleration. During a
          turn (see Params.turn_rate) only the rotation about the vertical is applied: a small
          error in the assumed vertical would otherwise make the gravity estimate wobble.
  "yaw"   The algorithm up to 2026-12-08: yaw from gz only; the calibration means of ax and ay
          are subtracted in the sensor frame. Right only while the IMU keeps its calibration tilt.
  "strapdown"  (experimental, 2026-12-11; not the default because the 12 recorded runs end farther from
          the measured position) Full three-axis gyro propagation from a gravity-aligned start, with an
          independently measured accelerometer bias and scale. Velocity is reset only at a rest that the
          operator confirmed. See StrapdownOdometry and fusion/DRIFT_AUDIT_20261211.md.

"tilt" and "yaw" take the calibration reading minus 1 g on Z as accelerometer offset, so the start is level
by definition. The tilt at calibration cannot be told apart from accelerometer offsets with the
IMU at rest in one position; the "tilt" algorithm follows tilt changes from that start.

State.x and State.y are always the causal integration. State.cx and State.cy add the retrospective
stop correction chosen with Params.stop_correction (see StopCorrection), as a jump when a stop is
confirmed. Both algorithms use the same correction.
"""
from collections import deque
from dataclasses import dataclass
import math
from typing import NamedTuple

G = 9.80665
ALGORITHMS = ("tilt", "yaw", "strapdown")
STOP_CORRECTIONS = ("off", "rewind", "debias", "both")
# Largest readings of the ranges used here (+/-2 g, +/-250 deg/s, 16-bit): at these the true value is unknown.
ACC_RAIL_G, GYRO_RAIL_DPS = 32767 / 16384, 32767 / 131


class Sample(NamedTuple):
    t: float
    ax: float
    ay: float
    az: float
    gx: float
    gy: float
    gz: float


class State(NamedTuple):
    t: float
    x: float
    y: float
    vx: float
    vy: float
    yaw: float      # deg, not wrapped: a full left turn reads 360
    still: bool     # the detector's decision, also when zupt is off
    roll: float = 0.0    # deg, change since calibration; always 0 for "yaw"
    pitch: float = 0.0   # deg, change since calibration; always 0 for "yaw"
    calm: bool = False   # the window passes the spread checks of the detector (low variance)
    cx: float = 0.0      # m, x and y with the stop correction (Params.stop_correction); x, y stay causal
    cy: float = 0.0


@dataclass(frozen=True)
class Params:
    """Initial detector values from imu_odom.py; tilt values from reasoning, none tuned on hardware."""
    algorithm: str = "tilt"    # "tilt", "yaw" or the experimental "strapdown", see the module text
    accel_bias_g: tuple = (0.0, 0.0, 0.0)  # g, strapdown: accelerometer offset in the body frame, measured with
                               # calibrate_faces.py or calibrate_spin.py. 0: not measured, not "no offset"
    accel_scale: tuple = (1.0, 1.0, 1.0)  # g/g, strapdown: accelerometer sensitivity per axis
    max_dt_s: float = 0.05     # s, strapdown: a longer gap, or clipped acceleration for longer, needs a restart
    window: int = 50           # samples (0.5 s at 100 Hz)
    acc_std: float = 0.008     # g, spread within the window (tilt: largest of x, y, z)
    gyro_std: float = 0.3      # deg/s (tilt: largest of x, y, z; yaw: z only)
    acc_max: float = 0.03      # g, tilt: | |mean a| - 1 g |; yaw: mean ax and ay against calibration
    acc_horizontal_max: float = 0.03  # g, tilt: horizontal part of the mean acceleration in the world
                                      # frame, with the gyro attitude; catches smooth acceleration
    tilt_wait: float = 1.0     # s, tilt: after this long with every other check passed, the horizontal
                               # check is skipped (a tilt the gyro missed must not block ZUPT for good)
    gyro_max: float = 1.0      # deg/s, tilt: |mean rate - calibration| over x, y, z; yaw: z only
    bias_gain: float = 0.02    # per sample while stationary; tilt: also levels roll and pitch
    tilt_gain: float = 0.2     # 1/s, roll/pitch correction while moving (tilt only; 0: gyro only)
    tilt_acc_gate: float = 0.01   # g, moving: correct only if |a - expected gravity| is below this
    tilt_gyro_gate: float = 2.0   # deg/s, moving: correct only if |rate| is below this
    turn_rate: float = 10.0    # deg/s, tilt: hold roll/pitch while the window mean rate about the vertical
                               # is above this (a turn); 0: roll/pitch follow the gyro also in turns
    zupt: bool = True          # False: plain integration, the stationary flag changes nothing
    stop_correction: str = "both"     # State.cx, cy: "off" (causal), "rewind", "debias" or "both"; see
                                      # StopCorrection. State.x, y are causal whatever this is

    def __post_init__(self):
        if self.algorithm not in ALGORITHMS:
            raise ValueError(f"algorithm must be one of {ALGORITHMS}, not {self.algorithm!r}")
        if self.stop_correction not in STOP_CORRECTIONS:
            raise ValueError(f"stop_correction must be one of {STOP_CORRECTIONS}, not {self.stop_correction!r}")
        if len(self.accel_bias_g) != 3 or not all(math.isfinite(v) for v in self.accel_bias_g):
            raise ValueError("accel_bias_g must contain three finite body-frame offsets")
        if len(self.accel_scale) != 3 or not all(math.isfinite(v) and v > 0 for v in self.accel_scale):
            raise ValueError("accel_scale must contain three positive finite sensitivities")
        if not math.isfinite(self.max_dt_s) or self.max_dt_s <= 0:
            raise ValueError("max_dt_s must be positive and finite")


class Calibration(NamedTuple):
    mean: Sample
    std: Sample
    still: bool


def mean_std(values):
    values = list(values)
    mean = sum(values) / len(values)
    return mean, math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))


def calibrate(samples, params=Params()):
    """Biases from samples taken at rest. `still` is False if the IMU seems to have moved."""
    if len(samples) < max(params.window, 2):
        raise ValueError(f"calibration has {len(samples)} samples, at least {max(params.window, 2)} needed")
    mean, std = zip(*(mean_std(axis) for axis in zip(*samples)))
    mean, std = Sample(*mean), Sample(*std)
    still = max(std.ax, std.ay, std.az) < params.acc_std and std.gz < params.gyro_std
    return Calibration(mean, std, still)


class StopCorrection:
    """Retrospective position correction when a stop is confirmed, applied as a jump.

    The detector confirms a stop only when its whole window (Params.window samples) looks stationary.
    Until then the velocity error left by the motion keeps being integrated. Modes:
      off     causal: cx, cy = x, y.
      rewind  (a) Back to the start of the quiet interval: the first sample of the first window in the
              run of low-variance windows (State.calm) that ends with the confirmation. What was
              integrated after that point is undone. Never further back than the last still sample.
      debias  (b) Remove the constant horizontal acceleration (world frame) over the motion segment,
              from the last still sample to the confirmation, that brings the end velocity v to zero:
              the position moves by -v T / 2 for a segment of T seconds.
      both    (a), then (b) over the segment up to the start of the quiet interval.
    The velocity is not changed: ZUPT sets it to zero at the confirmation. The jump is computed from
    past states only, so it works live. Without ZUPT nothing is corrected.
    """

    def __init__(self, mode, window, start_t, zupt=True):
        if mode not in STOP_CORRECTIONS:
            raise ValueError(f"mode must be one of {STOP_CORRECTIONS}, not {mode!r}")
        self.mode = mode if zupt else "off"
        self.previous = State(start_t, 0.0, 0.0, 0.0, 0.0, 0.0, True, calm=True)
        self.recent = deque([self.previous], maxlen=window + 1)   # states i - window .. i
        self.quiet_start = None      # state just before the first sample of the quiet interval
        self.segment_start = start_t
        self.dx = self.dy = 0.0
        self.events = []             # one per confirmed stop with a correction

    def update(self, state):
        """state: causal; returns it with cx, cy."""
        self.recent.append(state)
        if not state.calm:
            self.quiet_start = None
        elif self.quiet_start is None:
            # The window ending here covers recent[1:], so the quiet interval starts after recent[0].
            self.quiet_start = self.recent[0]
        if state.still:
            if not self.previous.still and self.mode != "off":
                # Both detectors need low variance for "still", so quiet_start is set; the fallback
                # (no rewind) is for hand-made state streams only.
                self._correct(state.t, self.previous, self.quiet_start or self.previous)
            self.recent.clear()
            self.recent.append(state)
            self.quiet_start = None
            self.segment_start = state.t
        self.previous = state
        return state._replace(cx=state.x + self.dx, cy=state.y + self.dy)

    def _correct(self, t, end, quiet):
        """end: the last moving state (position and velocity before the reset); quiet: see update."""
        if self.mode == "debias":
            dx, dy = -0.5 * end.vx * (end.t - self.segment_start), -0.5 * end.vy * (end.t - self.segment_start)
        else:
            dx, dy = quiet.x - end.x, quiet.y - end.y
            if self.mode == "both":
                dx -= 0.5 * quiet.vx * (quiet.t - self.segment_start)
                dy -= 0.5 * quiet.vy * (quiet.t - self.segment_start)
        self.dx += dx
        self.dy += dy
        self.events.append({"t": t, "segment_start": self.segment_start, "quiet_start": quiet.t,
                            "end_speed": math.hypot(end.vx, end.vy), "dx": dx, "dy": dy})


def stop_corrected(states, mode, window, start_t):
    """Causal states of a ZUPT replay with cx, cy for another stop correction mode, and its jumps.

    start_t: time of the last calibration sample. Returns (states, StopCorrection.events).
    """
    correction = StopCorrection(mode, window, start_t)
    return [correction.update(s) for s in states], correction.events


class YawOdometry:
    """Gyro yaw + double-integrated acceleration + zero-velocity update (ZUPT). Unchanged since 2026-12-08,
    except that the state now also carries the low-variance flag and the stop correction."""

    def __init__(self, calibration_samples, params=Params(algorithm="yaw")):
        self.params = params
        self.calibration = calibrate(calibration_samples, params)
        mean = self.calibration.mean
        self.bias_ax, self.bias_ay, self.bias_gz = mean.ax, mean.ay, mean.gz
        # Starting with a full window lets the detector work from the first sample.
        self.window = deque(calibration_samples[-params.window:], maxlen=params.window)
        self.t = calibration_samples[-1].t
        self.x = self.y = self.vx = self.vy = self.yaw = 0.0
        self.stop = StopCorrection(params.stop_correction, params.window, self.t, params.zupt)

    def update(self, sample):
        dt = sample.t - self.t
        if dt <= 0:
            raise ValueError(f"time does not advance at t = {sample.t} s")
        self.t = sample.t
        self.window.append(sample)
        still, calm, mean_ax, mean_ay, mean_gz = self._detect()
        if still and self.params.zupt:
            gain = self.params.bias_gain
            self.vx = self.vy = 0.0
            self.bias_ax += gain * (mean_ax - self.bias_ax)
            self.bias_ay += gain * (mean_ay - self.bias_ay)
            self.bias_gz += gain * (mean_gz - self.bias_gz)
        else:
            self.yaw += math.radians(sample.gz - self.bias_gz) * dt
            fx = (sample.ax - self.bias_ax) * G
            fy = (sample.ay - self.bias_ay) * G
            ax = fx * math.cos(self.yaw) - fy * math.sin(self.yaw)
            ay = fx * math.sin(self.yaw) + fy * math.cos(self.yaw)
            self.x += self.vx * dt + 0.5 * ax * dt * dt
            self.y += self.vy * dt + 0.5 * ay * dt * dt
            self.vx += ax * dt
            self.vy += ay * dt
        return self.stop.update(State(sample.t, self.x, self.y, self.vx, self.vy, math.degrees(self.yaw), still,
                                      calm=calm))

    def _detect(self):
        p, start = self.params, self.calibration.mean
        _, ax, ay, az, _, _, gz = zip(*self.window)
        mean_ax, std_ax = mean_std(ax)
        mean_ay, std_ay = mean_std(ay)
        mean_gz, std_gz = mean_std(gz)
        # Means are compared with the calibration, not with the refreshed bias. A refreshed
        # bias follows a slowly starting turn, so the turn would never be detected.
        calm = max(std_ax, std_ay, mean_std(az)[1]) < p.acc_std and std_gz < p.gyro_std
        still = (calm
                 and abs(mean_ax - start.ax) < p.acc_max
                 and abs(mean_ay - start.ay) < p.acc_max
                 and abs(mean_gz - start.gz) < p.gyro_max)
        return still, calm, mean_ax, mean_ay, mean_gz


# Unit quaternions (w, x, y, z) rotate sensor-frame vectors into the world frame.

def q_multiply(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw)


def q_from_rotation(rx, ry, rz):
    """Quaternion of a rotation vector (rad): axis times angle."""
    angle = math.sqrt(rx * rx + ry * ry + rz * rz)
    if angle < 1e-12:
        return 1.0, 0.5 * rx, 0.5 * ry, 0.5 * rz
    s = math.sin(0.5 * angle) / angle
    return math.cos(0.5 * angle), rx * s, ry * s, rz * s


def q_normalize(q):
    n = math.sqrt(sum(c * c for c in q))
    return tuple(c / n for c in q)


def q_rotate(q, v):
    w, x, y, z = q
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return vx + w * tx + y * tz - z * ty, vy + w * ty + z * tx - x * tz, vz + w * tz + x * ty - y * tx


def q_euler(q):
    """Roll, pitch, yaw in rad (rotation order z, y, x; pitch is positive nose down)."""
    w, x, y, z = q
    roll = math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
    pitch = math.asin(max(-1.0, min(1.0, 2 * (w * y - z * x))))
    yaw = math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    return roll, pitch, yaw


def level_error(q, acc):
    """World-frame rotation vector (sine of the angle) that turns the measured gravity towards up."""
    ux, uy, uz = q_rotate(q, acc)
    n = math.sqrt(ux * ux + uy * uy + uz * uz)
    return uy / n, -ux / n, 0.0       # (u / |u|) x (0, 0, 1)


class TiltOdometry:
    """Gyro attitude (roll, pitch, yaw) with gated accelerometer correction, world-frame gravity removal and ZUPT."""

    def __init__(self, calibration_samples, params=Params(algorithm="tilt")):
        self.params = params
        self.calibration = calibrate(calibration_samples, params)
        mean = self.calibration.mean
        self.acc_offset = (mean.ax, mean.ay, mean.az - 1.0)
        self.gyro_bias = [mean.gx, mean.gy, mean.gz]
        self.q = (1.0, 0.0, 0.0, 0.0)
        self.window = deque(calibration_samples[-params.window:], maxlen=params.window)
        self.t = calibration_samples[-1].t
        self.x = self.y = self.vx = self.vy = 0.0
        self.yaw = self.last_yaw = 0.0   # rad; yaw is unwrapped, last_yaw is the wrapped value
        self.quiet_time = 0.0            # s that every check except the horizontal one has passed
        self.stop = StopCorrection(params.stop_correction, params.window, self.t, params.zupt)

    def corrected(self, ax, ay, az):
        ox, oy, oz = self.acc_offset
        return ax - ox, ay - oy, az - oz

    def update(self, sample):
        dt = sample.t - self.t
        if dt <= 0:
            raise ValueError(f"time does not advance at t = {sample.t} s")
        self.t = sample.t
        p = self.params
        self.window.append(sample)
        calm, quiet, horizontal, mean_acc, mean_gyro = self._detect()
        self.quiet_time = self.quiet_time + dt if quiet else 0.0
        still = quiet and (horizontal or self.quiet_time >= p.tilt_wait)
        if still and p.zupt:
            # Hold the attitude, refresh the gyro bias and level roll/pitch from the gravity vector.
            self.vx = self.vy = 0.0
            self.gyro_bias = [b + p.bias_gain * (m - b) for b, m in zip(self.gyro_bias, mean_gyro)]
            ex, ey, _ = level_error(self.q, mean_acc)
            self.q = q_normalize(q_multiply(q_from_rotation(p.bias_gain * ex, p.bias_gain * ey, 0.0), self.q))
        else:
            rate = [math.radians(r - b) for r, b in zip(sample[4:], self.gyro_bias)]
            if p.turn_rate > 0:
                up = q_rotate((self.q[0], -self.q[1], -self.q[2], -self.q[3]), (0.0, 0.0, 1.0))
                turning = sum((m - b) * u for m, b, u in zip(mean_gyro, self.gyro_bias, up))
                if abs(turning) > p.turn_rate:
                    about_up = sum(r * u for r, u in zip(rate, up))
                    rate = [about_up * u for u in up]
            self.q = q_normalize(q_multiply(self.q, q_from_rotation(*(r * dt for r in rate))))
            acc = self.corrected(*sample[1:4])
            if p.tilt_gain > 0 and math.degrees(math.sqrt(sum(r * r for r in rate))) < p.tilt_gyro_gate:
                ux, uy, uz = q_rotate(self.q, acc)
                # |a - expected gravity| < gate also keeps |a| within the gate of 1 g.
                if math.sqrt(ux * ux + uy * uy + (uz - 1) ** 2) < p.tilt_acc_gate:
                    ex, ey, _ = level_error(self.q, acc)
                    k = p.tilt_gain * dt
                    self.q = q_normalize(q_multiply(q_from_rotation(k * ex, k * ey, 0.0), self.q))
            fx, fy, _ = q_rotate(self.q, acc)        # world frame; gravity is only on z
            ax, ay = fx * G, fy * G
            self.x += self.vx * dt + 0.5 * ax * dt * dt
            self.y += self.vy * dt + 0.5 * ay * dt * dt
            self.vx += ax * dt
            self.vy += ay * dt
        roll, pitch, yaw = q_euler(self.q)
        self.yaw += (yaw - self.last_yaw + math.pi) % (2 * math.pi) - math.pi
        self.last_yaw = yaw
        return self.stop.update(State(sample.t, self.x, self.y, self.vx, self.vy, math.degrees(self.yaw), still,
                                      math.degrees(roll), math.degrees(pitch), calm))

    def _detect(self):
        """(calm, quiet, horizontal, mean acceleration, mean rate) of the window.

        calm: the spreads only (low variance). quiet: spreads, the size of the mean acceleration and the mean rate. None of them compares
        accelerometer axes with the calibration, so a tilt change does not affect them. But |a|
        alone cannot tell a smooth horizontal acceleration from a tilt (it changes |a| only to second
        order: 0.1 g gives 0.005 g). horizontal: the horizontal part in the world frame is small;
        this can tell them apart as far as the gyro has followed the tilt (see Params.tilt_wait).
        """
        p, start = self.params, self.calibration.mean
        means, spreads = zip(*(mean_std(axis) for axis in list(zip(*self.window))[1:]))
        acc = self.corrected(*means[:3])
        gyro = means[3:]
        east, north, _ = q_rotate(self.q, acc)
        # The mean rate is compared with the calibration, not with the refreshed bias, so that a
        # slowly starting turn is not absorbed into the bias (see YawOdometry._detect).
        calm = max(spreads[:3]) < p.acc_std and max(spreads[3:]) < p.gyro_std
        quiet = (calm
                 and abs(math.sqrt(sum(a * a for a in acc)) - 1.0) < p.acc_max
                 and math.sqrt(sum((m - c) ** 2 for m, c in zip(gyro, start[4:]))) < p.gyro_max)
        return calm, quiet, math.hypot(east, north) < p.acc_horizontal_max, acc, gyro


def clipped(sample):
    """(accelerometer, gyro) at the end of the measuring range: the true value is at least this, not equal to it."""
    return (max(abs(v) for v in sample[1:4]) >= ACC_RAIL_G, max(abs(v) for v in sample[4:]) >= GYRO_RAIL_DPS)


class StrapdownOdometry(TiltOdometry):
    """Experimental: gyro-only attitude after a gravity-aligned start, velocity reset only at a confirmed rest.

    The start attitude is the direction of the mean calibration reading minus Params.accel_bias_g. One pose
    cannot tell an accelerometer offset from a tilt, so the offset must be measured separately. Nothing corrects
    the attitude while moving and there is no turn hold: an error in the assumed offset of 10 mg is an attitude
    error of 0.6 deg that a turn brings into the horizontal acceleration.

    Rest: a quiet IMU may also move at a constant velocity, so quiet alone never resets the velocity. The
    operator confirms a rest (confirm_rest); it ends by itself when the readings change (see _still_resting).

    Bad data: an invalid sample, a time gap or a clipped gyro leaves the attitude unknown and raises ValueError
    (a new start is needed). A clipped accelerometer sample leaves one velocity step unknown: the clipped
    reading is used, ``clipped`` tells the caller (the EKF adds uncertainty), and only clipping for longer than
    Params.max_dt_s, as long as a gap, needs a new start.
    """

    def __init__(self, calibration_samples, params=Params(algorithm="strapdown")):
        previous = None
        for sample in calibration_samples:
            self._check(sample, previous, params.max_dt_s)
            if clipped(sample)[0]:
                raise ValueError("accelerometer clipped during the calibration: repeat at rest")
            previous = sample.t
        super().__init__(calibration_samples, params)
        mean, std = self.calibration.mean, self.calibration.std
        if not self.calibration.still or max(std.gx, std.gy, std.gz) >= params.gyro_std:
            raise ValueError("calibration moved: repeat at confirmed rest")
        self.acc_offset = tuple(params.accel_bias_g)
        ax, ay, az = self.corrected(*mean[1:4])
        self.gravity_norm = math.sqrt(ax * ax + ay * ay + az * az)
        if not 0.8 < self.gravity_norm < 1.2:
            raise ValueError("calibration acceleration incompatible with gravity")
        roll, pitch = math.atan2(ay, az), math.atan2(-ax, math.hypot(ay, az))
        self.q = q_multiply(q_from_rotation(0.0, pitch, 0.0), q_from_rotation(roll, 0.0, 0.0))
        self.quiet_candidate = True        # the window looks like rest or like constant velocity
        self.rest_reference = None         # g, body frame: mean reading when the operator confirmed the rest
        self.rest_note = "unconfirmed"     # why there is (no) confirmed rest, for the records and the page
        self.horizontal_accel = (0.0, 0.0) # m/s^2, world frame
        self.clipped = False               # the last accelerometer sample was at the end of its range
        self.clipped_samples = 0
        self.clipped_s = 0.0               # s, length of the present clipped run

    @staticmethod
    def _check(sample, previous_t, max_dt):
        if not all(math.isfinite(v) for v in sample):
            raise ValueError("non-finite IMU sample: restart required")
        if previous_t is not None and not 0 < sample.t - previous_t <= max_dt:
            raise ValueError("IMU time discontinuity: restart required")
        if clipped(sample)[1]:
            raise ValueError("gyro clipped, attitude unknown: restart required")

    @property
    def rest_authorized(self):
        return self.rest_reference is not None

    @property
    def rest_source(self):
        return "operator_confirmed" if self.rest_authorized else "unconfirmed"

    def confirm_rest(self, enabled):
        """The operator says that the vehicle stands still (or takes it back). Returns whether a rest is in force.

        Refused while the window is not quiet. The horizontal acceleration is not checked: at a true rest it
        shows an attitude error (4 deg after a recorded 90 deg turn), and that is when the reset is needed most.
        """
        self.rest_reference = None
        if not enabled:
            self.rest_note = "withdrawn"
        elif not self.quiet_candidate:
            self.rest_note = "refused: IMU not quiet"
        else:
            self.rest_reference = tuple(mean_std(axis)[0] for axis in list(zip(*self.window))[1:4])
            self.rest_note = "confirmed"
        return self.rest_authorized

    def _still_resting(self, sample):
        """The readings have not changed since the confirmation. Each raw sample is compared, so that the
        window mean cannot hide a launch. A launch below Params.acc_horizontal_max stays unseen."""
        change = math.sqrt(sum((a - b) ** 2 for a, b in zip(sample[1:4], self.rest_reference)))
        return self.quiet_candidate and change < self.params.acc_horizontal_max

    def corrected(self, ax, ay, az):
        return tuple((a - b) / s for a, b, s in zip((ax, ay, az), self.acc_offset, self.params.accel_scale))

    def update(self, sample):
        p = self.params
        self._check(sample, self.t, p.max_dt_s)
        dt = sample.t - self.t
        self.clipped = clipped(sample)[0]
        self.clipped_s = self.clipped_s + dt if self.clipped else 0.0
        if self.clipped_s > p.max_dt_s:
            raise ValueError("accelerometer clipped for too long: restart required")
        self.clipped_samples += self.clipped
        self.t = sample.t
        self.window.append(sample)
        means, spreads = zip(*(mean_std(axis) for axis in list(zip(*self.window))[1:]))
        mean_acc = self.corrected(*means[:3])
        rate = [math.radians(r - b) for r, b in zip(sample[4:], self.gyro_bias)]
        calm = max(spreads[:3]) < p.acc_std and max(spreads[3:]) < p.gyro_std
        self.quiet_candidate = (calm and math.degrees(math.sqrt(sum(r * r for r in rate))) < p.gyro_max
                                and abs(math.sqrt(sum(a * a for a in mean_acc)) - self.gravity_norm) < p.acc_max)
        if self.rest_authorized and not self._still_resting(sample):
            self.rest_reference, self.rest_note = None, "ended: the readings changed"
        still = self.rest_authorized
        self.q = q_normalize(q_multiply(self.q, q_from_rotation(*(r * dt for r in rate))))
        if still and p.zupt:
            # Only here, at a rest known from outside, may gravity level the attitude and the gyro bias follow.
            self.vx = self.vy = 0.0
            self.horizontal_accel = (0.0, 0.0)
            ex, ey, _ = level_error(self.q, mean_acc)
            self.q = q_normalize(q_multiply(q_from_rotation(p.bias_gain * ex, p.bias_gain * ey, 0.0), self.q))
            self.gyro_bias = [b + p.bias_gain * (m - b) for b, m in zip(self.gyro_bias, means[3:])]
        else:
            fx, fy, _ = q_rotate(self.q, self.corrected(*sample[1:4]))
            ax, ay = self.horizontal_accel = (fx * G, fy * G)
            self.x += self.vx * dt + 0.5 * ax * dt * dt
            self.y += self.vy * dt + 0.5 * ay * dt * dt
            self.vx += ax * dt
            self.vy += ay * dt
        roll, pitch, yaw = q_euler(self.q)
        self.yaw += (yaw - self.last_yaw + math.pi) % (2 * math.pi) - math.pi
        self.last_yaw = yaw
        return self.stop.update(State(sample.t, self.x, self.y, self.vx, self.vy, math.degrees(self.yaw), still,
                                      math.degrees(roll), math.degrees(pitch), calm))


def create(calibration_samples, params=Params()):
    """The odometry chosen by params.algorithm."""
    kind = {"tilt": TiltOdometry, "yaw": YawOdometry, "strapdown": StrapdownOdometry}[params.algorithm]
    return kind(calibration_samples, params)


def replay(calibration_samples, samples, params=Params()):
    """States for a whole recording."""
    odometry = create(calibration_samples, params)
    return [odometry.update(s) for s in samples]
