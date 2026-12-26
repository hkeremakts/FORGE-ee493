"""Heading (yaw) from the MPU6500 gyro only; hardware independent (live_heading.py and replay_heading.py both use
HeadingEstimator). Pure Python (math only) so that one sample costs little on the Raspberry Pi.

Conventions: world z up; heading is a counter-clockwise (left) rotation about up, positive, radians, wrapped to
[-pi, pi); heading 0 is the orientation at the end of the accepted start window. No position is estimated.

Per sample (raw int16 counts, Pi monotonic time):
1. Start: the first start.duration_s of usable samples give the gyro bias (mean) and the unit up vector (normalised
   mean accelerometer, so a tilted mount is handled). The window is rejected, with reasons, if it is not quiet
   enough (start.* limits); the next window is then tried. The 0.5 s windows of the accepted start give the
   stationarity thresholds: mean + k x std of each metric.
2. yaw_rate = (w - bias) . up. The heading integrates yaw_rate x dt with the Pi time step (at most max_dt_s).
3. Stationarity per window: metric 1 = mean |w - bias| (deg/s), metric 2 = variance of |a| (g^2). A window is
   quiet when both are at or below their thresholds. motion_windows consecutive non-quiet windows declare motion;
   still_windows consecutive quiet windows declare stationarity.
4. While stationary the heading is frozen: the increments of a quiet window are discarded when it closes. A window
   that is not quiet is always integrated, even before motion is declared, so the start of a turn is not lost.
   Within the current window the output already contains the provisional increment.
5. ZARU: while stationary and quiet for at least zaru.after_still_s, each quiet window moves the bias towards
   the window mean: bias += alpha x (mean w - bias).
6. sigma (1-sigma heading uncertainty, rad): sigma^2 += q x (window duration) for every integrated window, and
   skip_q x (time not integrated) for reinit samples and gaps longer than max_dt_s. Reinit samples are skipped.
   valid = start accepted and sigma <= max_valid_sigma_deg.
"""
from collections import namedtuple
import math

import dataset
import imu_driver

DEG = math.pi / 180.0
Estimate = namedtuple("Estimate", "t_ns heading_rad yaw_rate_rad_s stationary bias_rad_s sigma_rad valid")
# bias_rad_s: gyro bias about the up axis (bias . up). yaw_rate_rad_s: bias-corrected rate of this sample.
GYRO_SCALE = 1.0 / dataset.GYRO_LSB_PER_DPS
ACC_SCALE = 1.0 / dataset.ACCEL_LSB_PER_G


def wrap(angle):
    """Angle in [-pi, pi)."""
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


def _norm(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _mean_std(values):
    n = len(values)
    mean = sum(values) / n
    return mean, math.sqrt(max(sum((v - mean) ** 2 for v in values) / n, 0.0))


class _Window:
    """Running sums of one stationarity window."""

    def __init__(self, t_ns):
        self.t0 = t_ns
        self.n = 0
        self.omega = 0.0                    # sum |w - bias|
        self.acc = 0.0                      # sum (|a| - norm_ref)
        self.acc2 = 0.0
        self.gyro = [0.0, 0.0, 0.0]         # sum w (for ZARU)
        self.yaw = 0.0                      # integrated yaw increment (rad)
        self.dt = 0.0                       # integrated time (s)

    def add(self, gyro, omega, acc_dev):
        self.n += 1
        self.omega += omega
        self.acc += acc_dev
        self.acc2 += acc_dev * acc_dev
        for i in range(3):
            self.gyro[i] += gyro[i]

    def metrics(self):
        mean = self.acc / self.n
        return self.omega / self.n, max(self.acc2 / self.n - mean * mean, 0.0)


def window_metrics(gyro_dps, acc_g, bias, norm_ref):
    """(mean |w - bias|, variance of |a|) of one window given as lists of 3-vectors (used for the start)."""
    w = _Window(0)
    for g, a in zip(gyro_dps, acc_g):
        w.add(g, _norm([g[0] - bias[0], g[1] - bias[1], g[2] - bias[2]]), _norm(a) - norm_ref)
    return w.metrics()


class HeadingEstimator:
    """update(t_ns, raw, flags) -> Estimate; raw = (ax, ay, az, temp, gx, gy, gz) counts.

    on_event(t_ns, kind, detail) receives: start_rejected, start_accepted, motion, stationary (state changes).
    """

    def __init__(self, cfg, on_event=lambda t_ns, kind, detail: None):
        self.cfg, self.on_event = cfg, on_event
        st, sw = cfg["start"], cfg["stationarity"]
        self.window_ns = round(sw["window_s"] * 1e9)
        self.start_ns = round(st["duration_s"] * 1e9)
        self.rate_hz = cfg["imu"]["rate_hz"]
        self.q = cfg["heading"]["q_deg2_per_s"] * DEG * DEG
        self.skip_q = cfg["heading"]["skip_q_deg2_per_s"] * DEG * DEG
        self.max_dt = cfg["heading"]["max_dt_s"]
        self.max_sigma = cfg["heading"]["max_valid_sigma_deg"] * DEG
        self.min_window_samples = 0.8 * sw["window_s"] * self.rate_hz
        self.phase = "start"                # start -> running
        self.start_attempts = 0
        self.rejections = []                # [(t_ns, [reasons])]
        self.start_info = None
        self._start_buffer = []
        self._start_t0 = None
        self.bias = None                    # deg/s, 3-vector
        self.up = None
        self.norm_ref = None
        self.omega_threshold = self.acc_threshold = None
        self.heading = 0.0                  # committed, unwrapped (rad)
        self.var = 0.0                      # sigma^2 (rad^2)
        self.stationary = True
        self.motion_run = self.quiet_run = 0
        self.quiet_time = 0.0
        self.window = None
        self.last_t = None                  # time of the last used sample
        self.counts = {"samples": 0, "skipped_reinit": 0, "windows": 0, "quiet_windows": 0, "frozen_windows": 0,
                       "incomplete_windows": 0, "zaru_updates": 0, "motion_declarations": 0,
                       "skipped_time_s": 0.0}
        self.latest = Estimate(None, 0.0, 0.0, True, 0.0, 0.0, False)

    # ------------------------------------------------------------------ start window
    def _start_sample(self, t_ns, gyro, acc):
        """True if the sample belongs to a start window; False if it is the first sample after an accepted one."""
        if self._start_t0 is None:
            self._start_t0 = t_ns
        if t_ns - self._start_t0 < self.start_ns:
            self._start_buffer.append((t_ns, gyro, acc))
            return True
        self._evaluate_start(t_ns)
        if self.phase == "running":
            self._start_buffer = []
            return False
        self._start_buffer, self._start_t0 = [(t_ns, gyro, acc)], t_ns
        return True

    def _evaluate_start(self, t_ns):
        st, sw = self.cfg["start"], self.cfg["stationarity"]
        self.start_attempts += 1
        samples = self._start_buffer
        reasons = []
        expected = st["duration_s"] * self.rate_hz
        if len(samples) < st["min_sample_fraction"] * expected:
            reasons.append(f"{len(samples)} usable samples, need {st['min_sample_fraction'] * expected:.0f}")
        if len(samples) < 2 * self.min_window_samples:
            self._reject(t_ns, reasons or ["fewer samples than two windows"], {})
            return
        n = len(samples)
        bias = [sum(s[1][i] for s in samples) / n for i in range(3)]
        acc_mean = [sum(s[2][i] for s in samples) / n for i in range(3)]
        acc_norm = _norm(acc_mean)
        up = [v / acc_norm for v in acc_mean]
        norm_ref = sum(_norm(s[2]) for s in samples) / n
        metrics = []
        t0, chunk = samples[0][0], []
        for sample in samples:
            if sample[0] - t0 >= self.window_ns:
                if len(chunk) >= self.min_window_samples:
                    metrics.append(window_metrics([c[1] for c in chunk], [c[2] for c in chunk], bias, norm_ref))
                t0, chunk = sample[0], []
            chunk.append(sample)
        if len(chunk) >= self.min_window_samples:
            metrics.append(window_metrics([c[1] for c in chunk], [c[2] for c in chunk], bias, norm_ref))
        omega = [m[0] for m in metrics]
        acc_var = [m[1] for m in metrics]
        info = {"samples": n, "windows": len(metrics), "bias_dps": [round(b, 5) for b in bias],
                "up": [round(u, 5) for u in up], "acc_norm_g": round(norm_ref, 5),
                "tilt_deg": round(math.degrees(math.acos(min(1.0, abs(up[2])))), 3)}
        if len(metrics) < 2:
            reasons.append(f"{len(metrics)} complete windows, need 2")
        else:
            info.update(max_window_omega_dps=round(max(omega), 5), max_window_acc_var_g2=max(acc_var))
            if max(omega) > st["max_window_omega_dps"]:
                reasons.append(f"window mean |w - bias| {max(omega):.4f} deg/s > {st['max_window_omega_dps']}")
            if max(acc_var) > st["max_window_acc_var_g2"]:
                reasons.append(f"window var |a| {max(acc_var):.3g} g^2 > {st['max_window_acc_var_g2']:.3g}")
        if _norm(bias) > st["max_bias_dps"]:
            reasons.append(f"|bias| {_norm(bias):.3f} deg/s > {st['max_bias_dps']}")
        if not st["min_acc_norm_g"] <= norm_ref <= st["max_acc_norm_g"]:
            reasons.append(f"mean |a| {norm_ref:.4f} g outside [{st['min_acc_norm_g']}, {st['max_acc_norm_g']}]")
        if reasons:
            self._reject(t_ns, reasons, info)
            return
        omega_mean, omega_std = _mean_std(omega)
        acc_mean_var, acc_std_var = _mean_std(acc_var)
        self.omega_threshold = omega_mean + sw["k"] * omega_std
        self.acc_threshold = acc_mean_var + sw["k"] * acc_std_var
        self.bias, self.up, self.norm_ref = bias, up, norm_ref
        info.update(omega_mean_dps=omega_mean, omega_std_dps=omega_std, acc_var_mean_g2=acc_mean_var,
                    acc_var_std_g2=acc_std_var, omega_threshold_dps=self.omega_threshold,
                    acc_var_threshold_g2=self.acc_threshold, attempt=self.start_attempts)
        self.start_info = info
        self.phase = "running"
        self.stationary = True
        self.quiet_run, self.quiet_time = len(metrics), len(metrics) * sw["window_s"]
        self.last_t = samples[-1][0]
        self.on_event(t_ns, "start_accepted", info)

    def _reject(self, t_ns, reasons, info):
        self.rejections.append((t_ns, reasons))
        self.on_event(t_ns, "start_rejected", dict(info, reasons=reasons, attempt=self.start_attempts))

    # ------------------------------------------------------------------ running
    def _close_window(self, t_ns):
        """t_ns: time of the sample that closes the window (time of any state change event)."""
        w, sw = self.window, self.cfg["stationarity"]
        self.counts["windows"] += 1
        if w.n < self.min_window_samples:
            quiet = None                    # incomplete (reinit or gaps): no decision, integrated
            self.counts["incomplete_windows"] += 1
        else:
            omega, acc_var = w.metrics()
            quiet = omega <= self.omega_threshold and acc_var <= self.acc_threshold
        if self.stationary and quiet:
            self.counts["frozen_windows"] += 1          # heading frozen: increment discarded
        else:
            self.heading += w.yaw
            self.var += self.q * w.dt
        if quiet:
            self.counts["quiet_windows"] += 1
            self.quiet_run += 1
            self.quiet_time += sw["window_s"]
            self.motion_run = 0
            if self.stationary and self.quiet_time >= self.cfg["zaru"]["after_still_s"]:
                alpha = self.cfg["zaru"]["alpha"]
                for i in range(3):
                    self.bias[i] += alpha * (w.gyro[i] / w.n - self.bias[i])
                self.counts["zaru_updates"] += 1
            if not self.stationary and self.quiet_run >= sw["still_windows"]:
                self.stationary = True
                self.on_event(t_ns, "stationary", {"heading_deg": round(math.degrees(wrap(self.heading)), 3)})
        else:
            self.quiet_run, self.quiet_time = 0, 0.0
            if quiet is False:
                self.motion_run += 1
                if self.stationary and self.motion_run >= sw["motion_windows"]:
                    self.stationary = False
                    self.counts["motion_declarations"] += 1
                    self.on_event(t_ns, "motion", {"heading_deg": round(math.degrees(wrap(self.heading)), 3)})

    def update(self, t_ns, raw, flags=0):
        self.counts["samples"] += 1
        if flags & imu_driver.FLAG_REINIT:
            self.counts["skipped_reinit"] += 1      # the time is charged to sigma at the next used sample
            return self._estimate(t_ns, None)
        gyro = (raw[4] * GYRO_SCALE, raw[5] * GYRO_SCALE, raw[6] * GYRO_SCALE)
        acc = (raw[0] * ACC_SCALE, raw[1] * ACC_SCALE, raw[2] * ACC_SCALE)
        if self.phase == "start" and self._start_sample(t_ns, gyro, acc):
            return self._estimate(t_ns, None)
        if self.window is not None and t_ns - self.window.t0 >= self.window_ns:
            self._close_window(t_ns)
            self.window = None
        if self.window is None:
            self.window = _Window(t_ns)
        b = self.bias
        dw = (gyro[0] - b[0], gyro[1] - b[1], gyro[2] - b[2])
        rate = (dw[0] * self.up[0] + dw[1] * self.up[1] + dw[2] * self.up[2]) * DEG       # rad/s
        dt = (t_ns - self.last_t) / 1e9
        used = min(dt, self.max_dt)
        if dt > used:
            self.var += self.skip_q * (dt - used)
            self.counts["skipped_time_s"] += dt - used
        self.last_t = t_ns
        w = self.window
        w.add(gyro, _norm(dw), _norm(acc) - self.norm_ref)
        w.yaw += rate * used
        w.dt += used
        return self._estimate(t_ns, rate)

    def _estimate(self, t_ns, rate):
        if self.phase != "running":
            self.latest = Estimate(t_ns, 0.0, 0.0, True, 0.0, 0.0, False)
            return self.latest
        provisional = self.window.yaw if self.window is not None else 0.0
        var = self.var + (self.q * self.window.dt if self.window is not None and not self.stationary else 0.0)
        sigma = math.sqrt(var)
        bias_up = (self.bias[0] * self.up[0] + self.bias[1] * self.up[1] + self.bias[2] * self.up[2]) * DEG
        self.latest = Estimate(t_ns, wrap(self.heading + provisional), 0.0 if rate is None else rate,
                               self.stationary, bias_up, sigma, sigma <= self.max_sigma)
        return self.latest

    def summary(self):
        return {"phase": self.phase, "start_attempts": self.start_attempts,
                "rejections": [{"t_ns": t, "reasons": r} for t, r in self.rejections], "start": self.start_info,
                "counts": dict(self.counts, skipped_time_s=round(self.counts["skipped_time_s"], 3)),
                "bias_dps": None if self.bias is None else [round(b, 6) for b in self.bias],
                "heading_unwrapped_deg": math.degrees(self.heading), "sigma_deg": math.degrees(math.sqrt(self.var))}
