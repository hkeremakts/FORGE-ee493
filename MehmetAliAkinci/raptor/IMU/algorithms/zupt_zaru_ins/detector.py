"""Causal rolling-window stationary detector (standard library only; runs on the Raspberry Pi).

Input: the calibrated body-frame stream (CalibratedImuSample: angular rate w in rad/s, specific force f in m/s^2),
NOT the filter's residual-bias-corrected values, so the detector never depends on the estimates of the filter it
gates (no feedback loop between ZARU and the decision that triggers ZARU).

Window: the last W = round(window_s / period) samples INCLUDING the current one, and nothing later (causal). The
statistics come from running sums (O(1) per sample, recomputed exactly every W samples to bound round-off):

    gyro_rms        sqrt(mean ||w||^2)                                       rad/s
    gyro_axis_std   max_i std(w_i)                                           rad/s
    accel_norm_dev  |mean ||f|| - g|                                         m/s^2
    accel_axis_std  max_i std(f_i)                                           m/s^2
    motion_energy   mean( ||f - g u||^2 / sa^2 + ||w||^2 / sg^2 ),  u = mean(f) / ||mean(f)||
                    (the SHOE statistic of Skog et al. 2010 with the mean-direction gravity estimate); about 6 for
                    a stationary IMU with white noise sa, sg per sample and axis

    accel_change    |mean(f) - f_ref| while STATIONARY, f_ref = window mean of f captured at the entry   m/s^2
                    (exit-only test: a smooth horizontal acceleration changes the DIRECTION of f by a/g but
                    its norm only by a^2/(2g), and a slowly varying one barely raises the window variance)

Decision per mode (gyro: the two rate tests; accel: the two specific-force tests + accel_change; combined: all):
    MOVING -> STATIONARY  every enabled statistic <= its entry threshold on a FULL window, continuously for
                          min_stationary_s (entry hysteresis)
    STATIONARY -> MOVING  any enabled statistic > exit threshold = exit_factor x entry threshold, accel_change >
                          its exit threshold, or the CURRENT sample alone exceeds an instantaneous limit (|w|,
                          | ||f|| - g |, |f - f_ref|) for instant_consecutive samples (fast exit: the window mean
                          reacts late to a motion onset)
    A timestamp gap or an unusable sample (saturated, non-finite, invalid timestamp) clears the window: MOVING.

Optional refinements (stage S3.2; both OFF in the S2 configuration, which keeps the S2 numbers unchanged):
    norm_reference = startup   g in accel_norm_dev, motion_energy and the instantaneous norm test is replaced by
                               g_ref = |mean f| of the INS startup window (set_norm_reference, called once by the
                               navigator after a successful initialization). The static part of a scale or vertical
                               bias error, present at startup, then no longer counts as motion. g_ref is fixed for
                               the segment: no feedback from the filter.
    reference adaptation       while STATIONARY, f_ref follows the window mean with a first-order low-pass
                               (time constant reference_tau_s) so slow thermal drift does not split a long stop; the
                               total change from the entry reference is bounded by reference_max_drift_m_s2, so a
                               slow motion cannot be absorbed beyond that bound.

The published score is max(statistic / entry threshold) over the enabled tests: a HEURISTIC ratio (<= 1 means every
test passes). It is not a probability, and no calibration of it against labelled data is claimed.

Fundamental limitation: a body moving at constant velocity without rotation produces the same specific force and
angular rate as a body at rest. No function of the IMU signals alone can tell them apart.
"""
from collections import deque
import math

from algorithms.zupt_zaru_ins.config import STATISTICS

STATIONARY, MOVING = "stationary", "moving"
# gyro_rms, gyro_axis_std, accel_norm_dev, accel_axis_std, motion_energy (entry/exit), accel_change (exit only)
STAT_NAMES = tuple(STATISTICS) + ("accel_change",)


class DetectorFlag:
    WINDOW_FILLING = 1 << 0      # fewer than W samples since the last reset: statistics incomplete
    GAP_RESET = 1 << 1           # a timestamp gap cleared the window at this sample
    INVALID_RESET = 1 << 2       # an unusable sample cleared the window
    INSTANT_EXCEEDED = 1 << 3    # the current sample exceeds an instantaneous limit
    NAMES = {WINDOW_FILLING: "window_filling", GAP_RESET: "gap_reset", INVALID_RESET: "invalid_reset",
             INSTANT_EXCEEDED: "instant_exceeded"}

    @classmethod
    def describe(cls, mask):
        return [name for bit, name in cls.NAMES.items() if mask & bit]


class DetectorOutput:
    __slots__ = ("t_ns", "state", "transition", "score", "stats", "window_n", "reason", "flags",
                 "stationary_duration_s", "candidate_s")

    def __init__(self, t_ns, state, transition, score, stats, window_n, reason, flags, stationary_duration_s,
                 candidate_s):
        self.t_ns = t_ns
        self.state = state
        self.transition = transition                  # None | "enter" | "exit"
        self.score = score                            # heuristic ratio, nan while the window fills
        self.stats = stats                            # tuple in STAT_NAMES order (SI), None while empty
        self.window_n = window_n
        self.reason = reason                          # why not (or no longer) stationary; "" when stationary
        self.flags = flags
        self.stationary_duration_s = stationary_duration_s
        self.candidate_s = candidate_s

    @property
    def stationary(self):
        return self.state == STATIONARY


class StationaryDetector:
    def __init__(self, config, gravity_m_s2, period_ns=10_000_000, noise_model=None):
        self.cfg = config
        self.g = float(gravity_m_s2)
        self.g_ref = self.g                          # norm reference: g, or the startup-window |mean f|
        self.period_ns = int(period_ns)
        self.W = max(2, int(round(config.window_s * 1e9 / self.period_ns)))
        self.min_candidate = int(math.ceil(config.min_stationary_s * 1e9 / self.period_ns - 1e-9))
        sg, sa = config.energy_gyro_sigma_rad_s, config.energy_accel_sigma_m_s2
        if sg is None or sa is None:
            if noise_model is None:
                from calibration.noise import NoiseModel
                noise_model = NoiseModel.load()
            dt = self.period_ns / 1e9
            if sg is None:
                sg = math.sqrt(sum(x * x for x in noise_model.gyro_sample_sigma(dt)) / 3.0)
            if sa is None:
                sa = math.sqrt(sum(x * x for x in noise_model.accel_sample_sigma(dt)) / 3.0)
        self.sigma_g, self.sigma_a = sg, sa
        self.tests = config.tests
        self._entry = tuple(config.entry[n] for n in self.tests)
        self._exit = tuple(config.exit(n) for n in self.tests)
        self._idx = tuple(STAT_NAMES.index(n) for n in self.tests)
        accel_tests = "accel_norm_dev" in self.tests
        self.exit_change = config.exit_accel_change_m_s2 if accel_tests else None
        self.instant_change = config.instant_accel_change_m_s2 if accel_tests else None
        self.counts = {"samples": 0, "stationary_samples": 0, "entries": 0, "exits": 0, "gap_resets": 0,
                       "invalid_resets": 0, "instant_exits": 0}
        self.transitions = deque(maxlen=1000)       # (t_ns, "enter"/"exit", reason) of the most recent transitions
        tau = config.reference_tau_s
        self._alpha = None if tau is None else min(1.0, self.period_ns / 1e9 / tau)
        self._max_drift = config.reference_max_drift_m_s2
        if self._alpha is not None:
            self.counts["reference_drift_limited"] = 0
        self.reset_all()

    # --- state ------------------------------------------------------------------------------------------------------

    def reset_all(self):
        self._clear()
        self.state = MOVING
        self.t_entry_ns = None
        self.f_ref = None
        self.f_ref_entry = None
        self.last_output = None
        self.rest_start_ns = None

    def _clear(self):
        self.buf = deque()
        self.sw = [0.0, 0.0, 0.0]
        self.sw2 = [0.0, 0.0, 0.0]
        self.sf = [0.0, 0.0, 0.0]
        self.sf2 = [0.0, 0.0, 0.0]
        self.sfn = 0.0
        self.candidate = 0
        self.instant_run = 0
        self.since_recompute = 0

    def _recompute(self):
        sw, sw2, sf, sf2, sfn = [0.0] * 3, [0.0] * 3, [0.0] * 3, [0.0] * 3, 0.0
        for w, f, fn in self.buf:
            for i in range(3):
                sw[i] += w[i]
                sw2[i] += w[i] * w[i]
                sf[i] += f[i]
                sf2[i] += f[i] * f[i]
            sfn += fn
        self.sw, self.sw2, self.sf, self.sf2, self.sfn = sw, sw2, sf, sf2, sfn
        self.since_recompute = 0

    def set_norm_reference(self, g_ref):
        """norm_reference = startup: |mean f| of the INS startup window (m/s^2). Ignored for norm_reference = gravity."""
        if self.cfg.norm_reference == "startup":
            g_ref = float(g_ref)
            if not math.isfinite(g_ref) or g_ref <= 0.0:
                raise ValueError(f"invalid startup norm reference {g_ref!r}")
            self.g_ref = g_ref

    def _adapt_reference(self, n):
        """Bounded first-order tracking of f_ref while STATIONARY (see the module docstring)."""
        inv, a = 1.0 / n, self._alpha
        ref = [r + a * (self.sf[i] * inv - r) for i, r in enumerate(self.f_ref)]
        if self._max_drift is not None:
            e = self.f_ref_entry
            d = [ref[i] - e[i] for i in range(3)]
            dn = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
            if dn > self._max_drift:
                k = self._max_drift / dn
                ref = [e[i] + d[i] * k for i in range(3)]
                self.counts["reference_drift_limited"] += 1
        self.f_ref = (ref[0], ref[1], ref[2])

    def _go_moving(self, t_ns, reason, transition_reason):
        transition = None
        if self.state == STATIONARY:
            transition = "exit"
            self.counts["exits"] += 1
            self.transitions.append((t_ns, "exit", transition_reason))
        self.state = MOVING
        self.t_entry_ns = None
        self.f_ref = None
        self.f_ref_entry = None
        return transition

    # --- processing -----------------------------------------------------------------------------------------------

    @property
    def rest_duration_s(self):
        """Seconds since the current rest began, 0 without one. Like stationary_duration_s, except that a timestamp-gap
        reset followed by a window refill and re-entry with no failed motion test does not end the rest (one missed
        sample at 100 Hz otherwise restarts the count). Does not change the classification."""
        out = self.last_output
        if self.rest_start_ns is None or out is None:
            return 0.0
        return (out.t_ns - self.rest_start_ns) / 1e9

    def invalidate(self, t_ns, reason):
        """An unusable sample (saturated, non-finite, bad timestamp, gap too large): the window is cleared."""
        self.counts["samples"] += 1
        self.counts["invalid_resets"] += 1
        self.rest_start_ns = None
        self._clear()
        transition = self._go_moving(t_ns, reason, f"invalid_sample:{reason}")
        out = DetectorOutput(t_ns, MOVING, transition, math.nan, None, 0, f"invalid_sample:{reason}",
                             DetectorFlag.INVALID_RESET | DetectorFlag.WINDOW_FILLING, 0.0, 0.0)
        self.last_output = out
        return out

    def update(self, sample):
        """Classify the current sample from it and the W-1 samples before it. Returns a DetectorOutput."""
        flags = 0
        t_ns = sample.t_sensor_ns
        transition = None
        q = sample.quality
        if self.cfg.reset_on_gap and q.missing_before and self.buf:
            self.counts["gap_resets"] += 1
            self._clear()
            transition = self._go_moving(t_ns, "gap", "timestamp_gap")
            flags |= DetectorFlag.GAP_RESET
        w = sample.gyro_rad_s
        f = sample.accel_m_s2
        fn = math.sqrt(f[0] * f[0] + f[1] * f[1] + f[2] * f[2])
        buf = self.buf
        buf.append((w, f, fn))
        for i in range(3):
            self.sw[i] += w[i]
            self.sw2[i] += w[i] * w[i]
            self.sf[i] += f[i]
            self.sf2[i] += f[i] * f[i]
        self.sfn += fn
        if len(buf) > self.W:
            w0, f0, fn0 = buf.popleft()
            for i in range(3):
                self.sw[i] -= w0[i]
                self.sw2[i] -= w0[i] * w0[i]
                self.sf[i] -= f0[i]
                self.sf2[i] -= f0[i] * f0[i]
            self.sfn -= fn0
        self.since_recompute += 1
        if self.since_recompute >= self.W:
            self._recompute()
        n = len(buf)
        stats = self._statistics(n)
        # Instantaneous exit test on the current sample only
        wn = math.sqrt(w[0] * w[0] + w[1] * w[1] + w[2] * w[2])
        inst = []
        if "gyro_rms" in self.tests and wn > self.cfg.instant_gyro_rad_s:
            inst.append("instant_gyro")
        if "accel_norm_dev" in self.tests and abs(fn - self.g_ref) > self.cfg.instant_accel_norm_dev_m_s2:
            inst.append("instant_accel")
        ref = self.f_ref
        if ref is not None and self.instant_change is not None:
            dfx, dfy, dfz = f[0] - ref[0], f[1] - ref[1], f[2] - ref[2]
            if math.sqrt(dfx * dfx + dfy * dfy + dfz * dfz) > self.instant_change:
                inst.append("instant_accel_change")
        if inst:
            flags |= DetectorFlag.INSTANT_EXCEEDED
            self.instant_run += 1
        else:
            self.instant_run = 0
        values = tuple(stats[i] for i in self._idx)
        score = max(v / e for v, e in zip(values, self._entry))
        full = n >= self.W
        if not full:
            flags |= DetectorFlag.WINDOW_FILLING
        reason = ""
        if self.state == "stationary":
            over = [name for name, v, x in zip(self.tests, values, self._exit) if v > x]
            if self.exit_change is not None and stats[5] > self.exit_change:
                over.append("accel_change")
            if over:
                reason = "exit:" + "+".join(over)
                transition = self._go_moving(t_ns, reason, reason)
                self.candidate = 0
            elif self.instant_run >= self.cfg.instant_consecutive:
                reason = "exit:" + "+".join(inst)
                self.counts["instant_exits"] += 1
                transition = self._go_moving(t_ns, reason, reason)
                self.candidate = 0
        else:
            failing = [name for name, v, e in zip(self.tests, values, self._entry) if v > e]
            if not full:
                reason = "window_filling"
                self.candidate = 0
            elif failing:
                reason = "+".join(failing)
                self.candidate = 0
            elif inst:
                reason = "+".join(inst)
                self.candidate = 0
            else:
                self.candidate += 1
                if self.candidate >= max(1, self.min_candidate):
                    self.state = STATIONARY
                    self.t_entry_ns = t_ns
                    inv = 1.0 / n
                    self.f_ref = (self.sf[0] * inv, self.sf[1] * inv, self.sf[2] * inv)
                    self.f_ref_entry = self.f_ref
                    transition = "enter"
                    self.counts["entries"] += 1
                    self.transitions.append((t_ns, "enter", ""))
                else:
                    reason = "min_duration"
        if (self.state == STATIONARY and transition is None and full and self._alpha is not None):
            self._adapt_reference(n)
        self.counts["samples"] += 1
        stationary = self.state == STATIONARY
        if stationary:
            self.counts["stationary_samples"] += 1
        dur = (t_ns - self.t_entry_ns) / 1e9 if stationary else 0.0
        if stationary:
            if self.rest_start_ns is None:
                self.rest_start_ns = self.t_entry_ns
        elif reason not in ("", "window_filling", "min_duration"):
            self.rest_start_ns = None                 # a motion test failed: the rest has ended
        out = DetectorOutput(t_ns, self.state, transition, score, stats, n, reason, flags, dur,
                             self.candidate * self.period_ns / 1e9)
        self.last_output = out
        return out

    def _statistics(self, n):
        inv = 1.0 / n
        sw, sw2, sf, sf2 = self.sw, self.sw2, self.sf, self.sf2
        sww = sw2[0] + sw2[1] + sw2[2]
        gyro_rms = math.sqrt(max(0.0, sww * inv))
        gstd = max(math.sqrt(max(0.0, sw2[i] * inv - (sw[i] * inv) ** 2)) for i in range(3))
        g = self.g_ref
        accel_dev = abs(self.sfn * inv - g)
        astd = max(math.sqrt(max(0.0, sf2[i] * inv - (sf[i] * inv) ** 2)) for i in range(3))
        mean_norm = math.sqrt((sf[0] * inv) ** 2 + (sf[1] * inv) ** 2 + (sf[2] * inv) ** 2)
        sff = sf2[0] + sf2[1] + sf2[2]
        acc_term = max(0.0, sff * inv - 2.0 * g * mean_norm + g * g)
        energy = acc_term / (self.sigma_a * self.sigma_a) + sww * inv / (self.sigma_g * self.sigma_g)
        ref = self.f_ref
        if ref is None:
            change = math.nan
        else:
            change = math.sqrt((sf[0] * inv - ref[0]) ** 2 + (sf[1] * inv - ref[1]) ** 2 + (sf[2] * inv - ref[2]) ** 2)
        return (gyro_rms, gstd, accel_dev, astd, energy, change)

    def metadata(self):
        return {"detector": "causal rolling-window stationary detector (algorithms.zupt_zaru_ins.detector)",
                "config": self.cfg.as_dict(), "window_samples": self.W,
                "min_candidate_samples": self.min_candidate, "gravity_m_s2": self.g,
                "norm_reference_m_s2": self.g_ref,
                "energy_sigma_gyro_rad_s": self.sigma_g, "energy_sigma_accel_m_s2": self.sigma_a,
                "input": "calibrated body-frame samples (before the residual INS bias corrections)",
                "causality": "current and past samples only", "counts": dict(self.counts),
                "recent_transitions": [{"t_sensor_ns": t, "transition": k, "reason": r} for t, k, r in
                                       list(self.transitions)[-20:]],
                "limitation": "constant-velocity motion without rotation is indistinguishable from rest"}
