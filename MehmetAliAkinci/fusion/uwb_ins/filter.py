"""One error-state filter for IMU + UWB: the selected IMU-stage ESKF, with UWB entering as measurement updates.

State and conventions are those of the IMU stages (raptor/IMU/algorithms/hybrid_ins/interface.py): nominal p, v
(navigation frame N, z up), attitude q (body B -> N), biases; 15-state error dx = [dp dv dth dbg dba], dth a GLOBAL
small rotation (C_true = (I + [dth x]) C_est). Here N IS the arena frame: at the first navigation epoch the nominal
position and yaw are set to the start pose and the error covariance gets the start uncertainty (set_start).

Measurements (all through HybridNavigator.apply_measurement: Joseph update, chi-square gate, injection, reset):
  range    z = calibrated range of one anchor; h = |p_tag(t) - a|, p_tag(t) = p + v*dt + C l_tag (dt = measurement
           time minus state time, |dt| <= max_time_offset_s); H_p = u^T, H_v = u^T dt, H_th = -u^T [C l_tag x].
  position z = UWB solver fix (x, y) of the tag; h = p_tag(t)_xy; same Jacobian rows. Used INSTEAD of ranges.
  floor    z = start height of the IMU (planar arena floor), only with UWB updates.
  external any future camera / VIO measurement (Measurement over the 15 error states), same time rule.
No IMU-derived quantity is ever used as a measurement (the IMU enters only through propagation and the IMU stage's
own ZUPT/ZARU/NHC pseudo-measurements); a UWB packet is used once, either as ranges or as one fix, never both.
"""
import math
from collections import deque

import numpy as np

from . import inertial

CHI2_999 = (10.83, 13.82, 16.27, 18.47, 20.52, 22.46, 24.32, 26.12)   # chi-square p = 0.999, 1..8 dof


def skew(a):
    return np.array([[0.0, -a[2], a[1]], [a[2], 0.0, -a[0]], [-a[1], a[0], 0.0]])


def rot_z(angle):
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def wrap_pi(a):
    return (a + math.pi) % (2.0 * math.pi) - math.pi


class AnchorHealth:
    """Innovation bookkeeping of one anchor (NLOS, outliers, moved or mis-surveyed anchor): the outcome of its last
    2 x exclude_after tests (1 = rejected) and, while excluded, its run of consistent probes."""
    __slots__ = ('anchor_id', 'history', 'consistent', 'excluded', 'excluded_since', 'used', 'gated', 'last_nis')

    def __init__(self, anchor_id, window):
        self.anchor_id = anchor_id
        self.history = deque(maxlen=window)
        self.consistent = self.used = self.gated = 0
        self.excluded, self.excluded_since, self.last_nis = False, None, None


class UwbInsFilter:
    def __init__(self, config, arena, profile, period_ns, mounting=None):
        self.cfg, self.arena = config, arena
        algorithm = config.inertial.algorithm
        self.pipe, self.updatable = inertial.make(algorithm, profile, period_ns, config.inertial.nhc_lever_arm_m,
                                                  mounting, adaptive=config.inertial.adaptive)
        if config.mode == 'fused' and not self.updatable:
            raise ValueError(f'{algorithm} has no error-state measurement interface: use it with mode=imu_only, or '
                             f'select one of {", ".join(inertial.ESKF)} for fusion')
        self.nav = self.pipe.navigator if self.updatable else None
        if algorithm == 'S3_stop_recovery':
            self.nav.limit_slow_nhc_yaw = True
        if config.inertial.limit_nhc_xy:
            self.nav.nhc_xy_limit_m = .20
        if config.inertial.limit_stop_xy:
            self.nav.limit_stop_xy = True
        if config.inertial.protect_nhc_tilt:
            self.nav.protect_nhc_tilt = True
        if config.inertial.limit_accel_bias:
            self.nav.limit_accel_bias = True
        self.l_tag = np.array(config.geometry.tag_lever_arm_m, dtype=float)
        self.start = None              # (x, y, yaw_rad, position sigma m, yaw sigma rad)
        self.frame = None              # S4/S5: (x0, y0, yaw0, p_nav0) for the rigid N0 -> arena transform
        self.started = False
        self.z_floor = None
        self.t_ns = None               # time of the newest navigation output
        self.last_out = None
        self.anchors = {}
        self.nis_window = deque(maxlen=config.health.nis_window)
        self.counts = {'uwb_packets': 0, 'uwb_updates': 0, 'ranges_used': 0, 'ranges_gated': 0,
                       'ranges_excluded': 0, 'position_updates': 0, 'position_gated': 0, 'late': 0,
                       'no_state': 0, 'resets': 0, 'all_rejected_run': 0, 'suspect_run': 0, 'bias_floor': 0, 'external_updates': 0,
                       'numerical_rejects': 0}
        self.last_update_t_ns = None
        self._suspect = False
        self._snapshot = self._snapshot_xy = None

    # --- start -------------------------------------------------------------------------------------------------------

    def set_start(self, start):
        """Start pose of the TAG in the arena frame, (x, y, yaw_rad, position_sigma_m, yaw_sigma_rad), or a callable
        returning it; applied at the first navigation epoch (after the S0/S1 startup window at rest)."""
        if self.started:
            raise RuntimeError('the start pose must be given before the first navigation epoch')
        self.start = start

    def _apply_start(self):
        start = self.start() if callable(self.start) else self.start
        x, y, yaw, sp, sy = (float(v) for v in start)
        if not all(math.isfinite(v) for v in (x, y, yaw, sp, sy)) or sp <= 0 or sy <= 0:
            raise ValueError(f'invalid start pose {start!r}')
        if sy > math.radians(self.cfg.init.max_yaw_sigma_deg):
            raise ValueError(f'initial heading sigma above {self.cfg.init.max_yaw_sigma_deg} deg is not supported')
        self.start = (x, y, yaw, sp, sy)
        z = self.arena.tag_z - float(self.l_tag[2])
        from algorithms.baseline_ins import quaternion as quat
        if self.nav is None:
            o = self.last_out
            C0 = rot_z(wrap_pi(yaw - quat.to_euler(o.q)[2])) @ np.asarray(quat.to_matrix(o.q))
            imu0 = np.array([x, y, self.arena.tag_z]) - C0 @ self.l_tag
            self.frame = (wrap_pi(yaw - quat.to_euler(o.q)[2]), np.asarray(o.p, dtype=float), imu0)
            return
        s, cov = self.nav.state, self.nav.covariance
        dyaw = wrap_pi(yaw - quat.to_euler(s.q)[2])
        Rz = rot_z(dyaw)
        s.q = quat.normalize(quat.multiply(quat.from_euler(0.0, 0.0, dyaw), s.q))
        # the start (x, y) is the TAG antenna position (what UWB measures; mark it on the floor): p = p_tag - C l
        p = np.array([x, y, self.arena.tag_z]) - np.asarray(quat.to_matrix(s.q)) @ self.l_tag
        z = float(p[2])
        s.p, s.v = (float(p[0]), float(p[1]), z), tuple(float(c) for c in Rz @ np.asarray(s.v))
        T = np.eye(15)
        for k in (0, 3, 6):
            T[k:k + 3, k:k + 3] = Rz
        P = T @ cov.P @ T.T
        P[0:3, :] = 0.0
        P[:, 0:3] = 0.0
        P[0, 0] = P[1, 1] = sp ** 2
        P[2, 2] = self.cfg.init.height_sigma_m ** 2
        P[8, :] = P[:, 8] = 0.0
        P[8, 8] = sy ** 2
        cov.P = 0.5 * (P + P.T)
        self.nav._after_external()
        self.z_floor = z

    def imu(self, raw):
        """Feed one RawImuSample. Returns the inertial output (or None during the startup window)."""
        out = self.pipe.process(raw)
        if out is None:
            return None
        self.last_out = out
        if getattr(out, 'step', 'propagated') in inertial.INTEGRATED:
            if not self.started:
                if self.start is None:
                    raise RuntimeError('no start pose: call set_start before the navigation starts')
                self.started = True
                self._apply_start()
            self.t_ns = out.t_sensor_ns
        return out

    # --- state access ------------------------------------------------------------------------------------------------

    def _nominal(self):
        s = self.nav.state
        from algorithms.baseline_ins import quaternion as quat
        return np.array(s.p), np.array(s.v), np.asarray(quat.to_matrix(s.q))

    def startup_failure(self):
        """Reasons of a rejected S0/S1 startup window (the robot moved during it), else None. The IMU stages do
        not retry: the estimator must be restarted with the robot at rest (the start pose may have changed)."""
        nav = getattr(self.pipe, 'navigator', None)
        init = getattr(nav, 'initializer', None)
        result = getattr(init, 'result', None)
        if result is not None and not result.succeeded:
            return list(getattr(result, 'reasons', None) or ['failed'])
        return None

    def motion_diagnostics(self):
        """Read-only telemetry; updates are per IMU sample, totals survive GUI decimation."""
        o, nav = self.last_out, self.nav
        if o is None or nav is None:
            return None
        from algorithms.zupt_zaru_ins.detector import STAT_NAMES, DetectorFlag
        finite = lambda x: float(x) if x is not None and math.isfinite(x) else None
        det = nav.detector.last_output
        gd = nav.gyro_detector.last_output if nav.gyro_detector is not None else det
        def update(name, gate):
            enabled = getattr(nav.aided, name + '_enabled')
            res = getattr(o, name, None)
            reason = ('disabled_by_mode' if not enabled else
                      res.reason if res is not None else
                      'detector_unavailable' if gate is None else
                      (gate.reason or 'detector_moving') if not gate.stationary else 'waiting_update_period')
            return dict(enabled=enabled, accepted=bool(res is not None and res.accepted),
                        reason=reason, nis=None if res is None else finite(res.nis))
        return dict(contract='raptor.motion/1', t_sensor_ns=o.t_sensor_ns, step=o.step,
                    velocity_mps=[float(v) for v in nav.state.v],
                    speed_mps=float(np.linalg.norm(nav.state.v)),
                    stationary=None if det is None else det.stationary,
                    stationary_s=None if det is None else det.stationary_duration_s,
                    detector_reason='unavailable' if det is None else det.reason,
                    detector_flags=[] if det is None else DetectorFlag.describe(det.flags),
                    detector_score=None if det is None else finite(det.score),
                    detector_stats_si={} if det is None or det.stats is None else
                        {k: finite(v) for k, v in zip(STAT_NAMES, det.stats)},
                    detector_entry_si=dict(nav.detector.cfg.entry),
                    gyro_quiet=None if gd is None else gd.stationary,
                    zupt=update('zupt', det), zaru=update('zaru', gd),
                    counts=dict(nav.aid_counts), calibration_profile=self.cfg.inertial.profile,
                    norm_reference_m_s2=nav.detector.g_ref,
                    adaptive=nav.adaptive_diag() if hasattr(nav, 'adaptive_diag') else None)

    def pose(self):
        """Arena-frame estimate: dict with x, y (IMU point), tag x, y, yaw, 1-sigma values (None before the start)."""
        if not self.started or self.last_out is None:
            return None
        from algorithms.baseline_ins import quaternion as quat
        if self.nav is None:   # S4 / S5: rigid transform of their own navigation frame N0 into the arena
            dyaw, p0, imu0 = self.frame
            o = self.last_out
            imu = imu0 + rot_z(dyaw) @ (np.asarray(o.p, dtype=float) - p0)
            C = rot_z(dyaw) @ np.asarray(quat.to_matrix(o.q))
            yaw = wrap_pi(dyaw + quat.to_euler(o.q)[2])
            tag = imu + C @ self.l_tag
            return {'x': float(imu[0]), 'y': float(imu[1]), 'tag_x': float(tag[0]), 'tag_y': float(tag[1]),
                    'yaw': yaw, 'v': None, 'sigma_x': None, 'sigma_y': None, 'sigma_h': None, 'sigma_yaw': None,
                    'P_xy': None}
        p, v, C = self._nominal()
        tag = p + C @ self.l_tag
        P = self.nav.covariance.P
        Pxy = P[0:2, 0:2]
        return {'x': float(p[0]), 'y': float(p[1]), 'tag_x': float(tag[0]), 'tag_y': float(tag[1]),
                'yaw': wrap_pi(quat.to_euler(self.nav.state.q)[2]), 'v': [float(v[0]), float(v[1])],
                'sigma_x': math.sqrt(max(P[0, 0], 0.0)), 'sigma_y': math.sqrt(max(P[1, 1], 0.0)),
                'sigma_h': math.sqrt(max(np.trace(Pxy), 0.0)), 'sigma_yaw': math.sqrt(max(P[8, 8], 0.0)),
                'P_xy': Pxy.tolist()}

    # --- measurement plumbing ----------------------------------------------------------------------------------------

    def _usable(self, t_ns):
        """Time offset (s) of a measurement at t_ns from the current state, or a reason why it cannot be used."""
        if self.nav is None or self.cfg.mode != 'fused':
            return None, 'no_updates_in_this_mode'
        if not self.started or self.t_ns is None:
            self.counts['no_state'] += 1
            return None, 'not_started'
        dt = (t_ns - self.t_ns) * 1e-9
        if abs(dt) > self.cfg.uwb.max_time_offset_s:
            self.counts['late'] += 1
            return None, f'time_offset_{dt:+.3f}s'
        return dt, None

    def _bias_floor(self):
        """Raise the horizontal position covariance to at least uwb.bias_floor_m^2 along each eigen-direction (a
        positive semi-definite addition: the filter only becomes less confident). Correlated (constant per-anchor)
        range errors are not white; without this floor many updates at rest shrink P below the bias they cannot
        remove, and the gate then rejects correct ranges (overconfidence; measured as NEES in the evaluation)."""
        f2 = self.cfg.uwb.bias_floor_m ** 2
        if f2 <= 0.0:
            return
        P = self.nav.covariance.P
        w, V = np.linalg.eigh(P[0:2, 0:2])
        add = np.clip(f2 - w, 0.0, None)
        if np.any(add > 0.0):
            P = P.copy()
            P[0:2, 0:2] += (V * add) @ V.T
            self.nav.covariance.P = P
            self.counts['bias_floor'] += 1

    def _tag_rows(self, dt):
        """Predicted tag position at the measurement time and its 3 x 15 Jacobian."""
        p, v, C = self._nominal()
        lever = C @ self.l_tag
        tag = p + v * dt + lever
        J = np.zeros((3, 15))
        J[:, 0:3] = np.eye(3)
        J[:, 3:6] = np.eye(3) * dt
        J[:, 6:9] = -skew(lever)
        return tag, J

    def _apply(self, name, z, h, H, R, gate):
        from algorithms.zupt_zaru_ins.eskf import Measurement
        res = self.nav.apply_measurement(Measurement(name, z, h, H, R), gate)
        if res.reason and res.reason.startswith('numerical'):
            self.counts['numerical_rejects'] += 1
        return res

    def _floor(self):
        sigma = self.cfg.geometry.floor_sigma_m
        if sigma and self.z_floor is not None:
            H = np.zeros((1, 15))
            H[0, 2] = 1.0
            self._apply('floor', [self.z_floor], [self.nav.state.p[2]], H, np.array([[sigma ** 2]]), None)

    # --- UWB ---------------------------------------------------------------------------------------------------------

    def _health(self, anchor_id):
        return self.anchors.setdefault(anchor_id, AnchorHealth(anchor_id, 2 * self.cfg.uwb.exclude_after))

    def _judge(self, hl, rejected, t_ns):
        """Record one test outcome. An anchor is excluded only while at least 3 others stay in use: with 4 anchors a
        second inconsistent anchor means the STATE is suspect (it was pulled by an unidentified bad anchor), so a
        re-initialisation is requested instead (self._suspect)."""
        hl.history.append(1 if rejected else 0)
        if rejected:
            hl.gated += 1
            if not hl.excluded and sum(hl.history) >= self.cfg.uwb.exclude_after:
                blamed = self._blamed()
                if blamed is not None and blamed != hl.anchor_id:
                    # the state-independent solver fix of this packet blames another anchor: the filter state was
                    # pulled by that anchor, so excluding this one would lock the error in
                    self._suspect = True
                elif sum(not a.excluded for a in self.anchors.values()) - 1 >= 3:
                    hl.excluded, hl.excluded_since, hl.consistent = True, t_ns, 0
                else:
                    self._suspect = True

    def _blamed(self):
        """Anchor with the largest STANDARDISED solver residual of the current packet (Baarda w-test on the solver's
        own least-squares geometry: w_i = |e_i| / sqrt(Q_ii), Q = I - H (H^T H)^-1 H^T at the fix), or None without
        a usable fix with 4+ anchors, or -1 if the blame is not identifiable (another anchor's residual direction is
        correlated above 0.9). Raw residuals understate errors of high-leverage anchors (elongated arenas)."""
        snap = self._snapshot
        if not snap or len(snap) < 4 or self._snapshot_xy is None:
            return None
        ids = [k for k in sorted(snap) if k in self.arena.anchors]
        x, y = self._snapshot_xy
        H = []
        for k in ids:
            a = self.arena.anchors[k]
            d = np.array([x - a.x, y - a.y, self.arena.tag_z - a.z])
            H.append(d[:2] / max(np.linalg.norm(d), 1e-6))
        H = np.array(H)
        try:
            Q = np.eye(len(ids)) - H @ np.linalg.inv(H.T @ H) @ H.T
        except np.linalg.LinAlgError:
            return None
        q = np.diag(Q)
        if np.any(q < 1e-6):
            return None
        w = np.abs([snap[k] for k in ids]) / np.sqrt(q)
        j = int(np.argmax(w))
        rho = np.abs(Q[j]) / np.sqrt(q[j] * q)
        rho[j] = 0.0
        if rho.max() > 0.9:
            return -1   # not identifiable: another anchor's error looks the same (e.g. diagonal pair, tag mid-arena)
        return ids[j]

    def uwb_ranges(self, t_ns, ranges, fix=None):
        """Per-anchor update. ranges: {anchor_id: metres} of the ranges the UWB pipeline accepted as valid (status
        OK, positive, plausible, calibrated as configured). fix: the UWB-only record of the same packet ({'x','y',
        'status', 'residuals' {anchor: m}} in metres): its per-anchor solver residuals decide WHICH anchor may be
        excluded (state-independent); its position is used only to re-initialise. Returns a summary.

        Outlier handling, in order: (1) per-range gate on the prior (gross outliers, NLOS jumps); (2) joint test of
        the remaining ranges, and while it fails the range with the largest standardised innovation (Baarda w-test)
        is removed - a single biased anchor is identified even when its own gate passes; (3) an anchor rejected in
        exclude_after of its last 2 x exclude_after tests is excluded until readmit_after consecutive consistent
        probes (it keeps being tested, never used) - but only if the solver residuals of the same packet also blame
        it and 3 anchors stay in use; otherwise the state itself is suspect and is re-initialised (_reinit)."""
        self.counts['uwb_packets'] += 1
        dt, why = self._usable(t_ns)
        if why:
            return {'applied': False, 'reason': why}
        u = self.cfg.uwb
        self._bias_floor()
        tag, J = self._tag_rows(dt)
        P = self.nav.covariance.P
        cand, report = [], {}
        self._suspect = False
        self._snapshot = {int(k): v for k, v in ((fix or {}).get('residuals') or {}).items()}
        self._snapshot_xy = (fix['x'], fix['y']) if fix and fix.get('x') is not None else None
        for anchor_id, r in sorted(ranges.items()):
            anchor = self.arena.anchors.get(anchor_id)
            if anchor is None or not anchor.enabled:
                continue
            d = tag - np.array([anchor.x, anchor.y, anchor.z])
            rhat = float(np.linalg.norm(d))
            if rhat < 1e-6:
                continue
            H = (d / rhat) @ J
            nis = (r - rhat) ** 2 / (float(H @ P @ H) + u.range_sigma_m ** 2)
            hl = self._health(anchor_id)
            hl.last_nis = nis
            ok = nis <= u.gate_nis_range
            if hl.excluded:
                hl.consistent = hl.consistent + 1 if ok else 0
                if hl.consistent >= u.readmit_after:
                    hl.excluded, hl.excluded_since, hl.consistent = False, None, 0
                    hl.history.clear()
                self.counts['ranges_excluded'] += 1
                report[anchor_id] = 'excluded'
                continue
            self.nis_window.append(nis)
            if not ok:
                self._judge(hl, True, t_ns)
                self.counts['ranges_gated'] += 1
                report[anchor_id] = f'gated nis={nis:.1f}'
                continue
            cand.append((anchor_id, r, rhat, H))
        R1 = u.range_sigma_m ** 2
        while cand:
            H = np.vstack([c[3] for c in cand])
            res = np.array([c[1] - c[2] for c in cand])
            S = H @ P @ H.T + R1 * np.eye(len(cand))
            Sinv = np.linalg.inv(S)
            if float(res @ Sinv @ res) <= CHI2_999[min(len(cand), 8) - 1]:
                break
            w = np.abs(Sinv @ res) / np.sqrt(np.diag(Sinv))
            j = int(np.argmax(w))
            anchor_id = cand[j][0]
            self._judge(self.anchors[anchor_id], True, t_ns)
            self.counts['ranges_gated'] += 1
            report[anchor_id] = f'w-test {w[j]:.1f}'
            del cand[j]
        if self._suspect:
            self.counts['suspect_run'] += 1
            if self.counts['suspect_run'] >= self.cfg.uwb.reset_after and fix and fix.get('status') == 'FIX':
                return self._reinit(t_ns, fix, dict(report, reason='anchors_inconsistent'))
        else:
            self.counts['suspect_run'] = 0
        if not cand:
            return self._all_rejected(t_ns, fix, report)
        k = len(cand)
        upd = self._apply('uwb_range', [c[1] for c in cand], [c[2] for c in cand], np.vstack([c[3] for c in cand]),
                          np.eye(k) * R1, CHI2_999[min(k, 8) - 1])
        if not upd.accepted:
            for c in cand:
                report[c[0]] = f'joint: {upd.reason}'
            return self._all_rejected(t_ns, fix, report)
        self.counts['all_rejected_run'] = 0
        for c in cand:
            hl = self.anchors[c[0]]
            self._judge(hl, False, t_ns)
            hl.used += 1
            report[c[0]] = 'used'
        self.counts['uwb_updates'] += 1
        self.counts['ranges_used'] += k
        self.last_update_t_ns = t_ns
        self._floor()
        return {'applied': True, 'used': k, 'nis': upd.nis, 'anchors': report}

    def uwb_position(self, t_ns, fix):
        """Position-level update from the UWB solver fix: {'x','y' (tag, m), 'status' FIX/DEGRADED, 'hdop'}."""
        self.counts['uwb_packets'] += 1
        dt, why = self._usable(t_ns)
        if why:
            return {'applied': False, 'reason': why}
        if fix is None or fix.get('status') not in ('FIX', 'DEGRADED'):
            return {'applied': False, 'reason': 'no_fix'}
        u = self.cfg.uwb
        self._bias_floor()
        tag, J = self._tag_rows(dt)
        sigma = max(u.range_sigma_m * (fix.get('hdop') or 1.0), u.position_sigma_min_m)
        if fix['status'] == 'DEGRADED':
            sigma *= u.degraded_factor
        res = self._apply('uwb_position', [fix['x'], fix['y']], tag[0:2], J[0:2], np.eye(2) * sigma ** 2,
                          u.gate_nis_position)
        if res.nis is not None and math.isfinite(res.nis):
            self.nis_window.append(res.nis / 2.0)   # per-dof scale, comparable with the scalar range NIS
        if not res.accepted:
            self.counts['position_gated'] += 1
            return self._all_rejected(t_ns, fix, {'fix': f'gated: {res.reason}'})
        self.counts['all_rejected_run'] = 0
        self.counts['position_updates'] += 1
        self.counts['uwb_updates'] += 1
        self.last_update_t_ns = t_ns
        self._floor()
        return {'applied': True, 'nis': res.nis}

    def _all_rejected(self, t_ns, fix, report):
        """Every UWB measurement of a packet rejected. After uwb.reset_after such packets in a row, while the UWB
        solver itself reports a FIX, the filter is assumed lost (diverged during a long outage, kidnapped, or
        overconfident) and is re-initialised."""
        self.counts['all_rejected_run'] += 1
        out = {'applied': False, 'reason': 'all_rejected', 'anchors': report}
        if self.counts['all_rejected_run'] < self.cfg.uwb.reset_after or not fix or fix.get('status') != 'FIX':
            return out
        return self._reinit(t_ns, fix, report)

    def _reinit(self, t_ns, fix, report):
        """Horizontal position re-initialisation: position sigma uwb.reset_sigma_m, velocity 1 m/s, correlations of
        both cut, anchor health restarted; then the solver fix of this packet (if FIX) as one position update. The
        heading and biases keep their state (they are not what an inconsistent position indicates)."""
        sr = self.cfg.uwb.reset_sigma_m
        P = self.nav.covariance.P.copy()
        for block in (slice(0, 2), slice(3, 5)):
            P[block, :] = 0.0
            P[:, block] = 0.0
        P[0, 0] = P[1, 1] = sr ** 2
        P[3, 3] = P[4, 4] = 1.0          # m/s: velocity unknown after a loss
        self.nav.covariance.P = P
        if fix and fix.get('status') == 'FIX' and fix.get('x') is not None:
            tag, J = self._tag_rows(0.0)
            self._apply('uwb_reset', [fix['x'], fix['y']], tag[0:2], J[0:2],
                        np.eye(2) * max(self.cfg.uwb.position_sigma_min_m, self.cfg.uwb.range_sigma_m) ** 2, None)
            self.last_update_t_ns = t_ns
        for hl in self.anchors.values():
            hl.excluded, hl.excluded_since, hl.consistent = False, None, 0
            hl.history.clear()
        self.counts['resets'] += 1
        self.counts['all_rejected_run'] = self.counts['suspect_run'] = 0
        self.nis_window.clear()
        return {'applied': False, 'reason': report.get('reason', 'all_rejected'), 'anchors': report, 'reset': True}

    def external(self, t_ns, measurement, gate=None):
        """Future camera / VIO update: an algorithms.zupt_zaru_ins.eskf.Measurement whose h and H are evaluated by
        the caller on this filter's state (state(), covariance()) at t_ns, within uwb.max_time_offset_s. The caller
        guarantees the measurement is independent of the IMU and UWB data already used (e.g. a VIO that does not
        itself fuse this IMU, or relative-pose increments, never absolute IMU-propagated poses)."""
        dt, why = self._usable(t_ns)
        if why:
            return None
        res = self.nav.apply_measurement(measurement, gate)
        self.counts['external_updates'] += int(res.accepted)
        return res

    def state(self):
        return self.nav.state if self.nav is not None else None

    def covariance(self):
        return None if self.nav is None else self.nav.covariance.P

    def arena_changed(self, arena):
        """New anchor survey: anchor health restarts; the state keeps its covariance (the frame is unchanged)."""
        self.arena = arena
        self.anchors.clear()
        self.nis_window.clear()

    # --- health ------------------------------------------------------------------------------------------------------

    def consistency(self):
        """Mean of the scalar innovation NIS window and its two-sided 95 % band (chi-square / dof, normal approx)."""
        n = len(self.nis_window)
        if n < 10:
            return None
        mean = sum(self.nis_window) / n
        half = 1.96 * math.sqrt(2.0 / n)
        return {'mean_nis': mean, 'n': n, 'low': max(0.0, 1.0 - half), 'high': 1.0 + half,
                'state': 'optimistic' if mean > 1.0 + half else 'pessimistic' if mean < 1.0 - half else 'consistent'}

    def anchor_report(self, t_ns):
        out = {}
        for anchor_id, hl in sorted(self.anchors.items()):
            state = 'ok'
            if hl.excluded:
                long = (t_ns - hl.excluded_since) * 1e-9 >= self.cfg.uwb.suspect_after_s
                state = 'suspect_position_or_nlos' if long else 'excluded'
            out[anchor_id] = {'state': state, 'used': hl.used, 'gated': hl.gated,
                              'last_nis': None if hl.last_nis is None else round(hl.last_nis, 2)}
        return out
