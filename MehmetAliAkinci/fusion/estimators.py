"""The IMU-only and fused estimators. UWB-only is the existing live-map engine (uwb_adapter.py).

IMU-only = imu_odometry (default: tilt algorithm, ZUPT, stop correction "both"), placed in the arena by the
initial pose. After that it never receives UWB data. Its stop-corrected position (cx, cy) is retrospective (a
jump when a stop is confirmed): shown and recorded as such, never fed to the EKF. The experimental strapdown
algorithm publishes the causal x, y instead and keeps cx, cy as a separate diagnostic.

Fused = ekf.PlanarEkf. Its input is the raw IMU sample, levelled with the roll and pitch of the tilt
algorithm's attitude (imu_odometry's quaternion; its yaw part cancels out), so gravity is removed in the
world frame. The IMU-only x, y are never used as a measurement. The ZUPT/bias updates use the same
rest decision as the IMU-only odometry: "IMU quiet" (which is not proof of a physical stop), or with
strapdown a rest confirmed by the operator.
"""
from dataclasses import replace
import math

from . import paths  # noqa: F401
from .ekf import BG, PX, PY, VX, VY, YAW, FilterError, PlanarEkf, wrap_pi
from .frames import G, odometry_to_world
import odometry
from odometry import Sample, TiltOdometry, q_euler, q_rotate


def levelled_input(attitude, sample):
    """(horizontal specific force (fx, fy) m/s^2 in the level heading frame, vertical rate rad/s).

    attitude: a TiltOdometry already updated with ``sample`` (body frame). Its accelerometer offset is removed
    (tilt: the calibration mean, the start is level by definition; strapdown: the measured offset). The vertical
    rate is the body rate minus the calibration mean, projected on the estimated vertical; with strapdown it is
    the rate of the Euler yaw, which differs from that projection while roll or pitch change.
    """
    q = attitude.q
    fw = q_rotate(q, attitude.corrected(sample.ax, sample.ay, sample.az))
    yaw_q = q_euler(q)[2]
    c, s = math.cos(yaw_q), math.sin(yaw_q)
    fx, fy = (c * fw[0] + s * fw[1]) * G, (-s * fw[0] + c * fw[1]) * G
    up = q_rotate((q[0], -q[1], -q[2], -q[3]), (0.0, 0.0, 1.0))
    mean = attitude.calibration.mean
    rate = sum((r - m) * u for r, m, u in zip((sample.gx, sample.gy, sample.gz), (mean.gx, mean.gy, mean.gz), up))
    if attitude.params.algorithm == 'strapdown':
        roll, pitch, _ = q_euler(q)
        if abs(math.cos(pitch)) < 1e-6:
            raise FilterError('heading undefined, body x is vertical: restart required')
        rate = ((sample.gy - mean.gy) * math.sin(roll) + (sample.gz - mean.gz) * math.cos(roll)) / math.cos(pitch)
    return (fx, fy), math.radians(rate)


class ImuOnly:
    def __init__(self, calibration_samples, params, pose0, init_source):
        self.odometry = odometry.create(calibration_samples, params)
        self.pose0, self.init_source = pose0, init_source
        self.state = None
        self.stops_seen = 0

    @property
    def calibration(self):
        return self.odometry.calibration

    def update(self, sample):
        """Returns the new imu_odometry State and the stop-correction events it confirmed."""
        self.state = self.odometry.update(sample)
        events = self.odometry.stop.events[self.stops_seen:]
        self.stops_seen = len(self.odometry.stop.events)
        return self.state, events

    def world(self):
        """{x, y causal, cx, cy stop-corrected, yaw_deg (continuous)} in the arena frame."""
        s = self.state
        x, y, yaw = odometry_to_world(self.pose0, s.x, s.y, s.yaw)
        cx, cy, _ = odometry_to_world(self.pose0, s.cx, s.cy, s.yaw)
        return {'x': x, 'y': y, 'cx': cx, 'cy': cy, 'yaw_deg': yaw, 'still': s.still,
                'speed': math.hypot(s.vx, s.vy), 'roll_deg': s.roll, 'pitch_deg': s.pitch}


class Fused:
    """EKF bookkeeping: inputs, gaps, ZUPT timing, UWB gating, rejections, resets."""

    def __init__(self, config, attitude, pose0, t_s, position_sigma, init_source):
        ekf_p, init = config.ekf, config.init
        x0, y0, yaw0 = pose0
        p0 = [position_sigma ** 2, position_sigma ** 2, 0.01 ** 2, 0.01 ** 2,
              math.radians(init.yaw_sigma_deg) ** 2, math.radians(init.bias_sigma_dps) ** 2]
        self.ekf = PlanarEkf([x0, y0, 0.0, 0.0, math.radians(yaw0), 0.0], p0, ekf_p.accel_noise,
                             math.radians(ekf_p.gyro_noise_dps), math.radians(ekf_p.bias_walk_dps))
        self.config, self.attitude, self.init_source = config, attitude, init_source
        self.t = t_s
        self.last_input = ((0.0, 0.0), 0.0)
        self.last_zupt = self.last_nhc = -math.inf
        self.use_uwb = ekf_p.use_uwb
        self.uwb_enabled_at = t_s
        self.last_accept = None
        self.accepted = self.rejected = 0
        self.rejected_run = []           # consecutive gated fixes (tag x, y)
        self.last_decision = None
        self.resets = 0
        self.failed = None

    # ---- IMU
    def imu(self, sample, imu_dt, still):
        """sample: body frame, the attitude already updated with it; imu_dt: time since the previous IMU
        sample (gap detection). The filter itself advances from its own time (a UWB update may lie between)."""
        events = []
        cfg = self.config
        f, w = levelled_input(self.attitude, sample)
        dt = sample.t - self.t
        if dt > 0:
            if imu_dt is not None and imu_dt > cfg.timing.imu_gap_s:
                self.ekf.coast(dt, cfg.ekf.gap_accel_sigma)
                events.append({'what': 'fused_coast', 'dt_s': round(imu_dt, 6)})
            elif getattr(self.attitude, 'clipped', False):     # strapdown only; tilt replays as recorded
                self.ekf.predict(dt, f, w, cfg.ekf.clipped_accel_sigma)
                events.append({'what': 'imu_clipped', 'dt_s': round(dt, 6), 'sigma_v_mps': round(cfg.ekf.clipped_accel_sigma * dt, 4)})
            else:
                self.ekf.predict(dt, f, w)
            self.t = sample.t
        self.last_input = (f, w)
        ekf_p = cfg.ekf
        if still and sample.t - self.last_zupt >= ekf_p.zupt_period_s:
            if ekf_p.zupt:
                strapdown = cfg.imu.algorithm == 'strapdown'
                before = list(self.ekf.x)
                cross = [[self.ekf.P[i][j] for j in (VX, VY)] for i in (PX, PY)]
                accepted = self.ekf.update_zero_velocity(ekf_p.zupt_sigma_mps,
                                                         ekf_p.zupt_gate_chi2 if strapdown else None)
                if strapdown:
                    events.append({'what': 'zupt', 'accepted': accepted, 'source': self.attitude.rest_source,
                                   'position_velocity_covariance': cross,
                                   'dx_m': self.ekf.x[PX] - before[PX], 'dy_m': self.ekf.x[PY] - before[PY],
                                   **self.ekf.last_update})
                    if not accepted:
                        # The vehicle stands still, so the filter's velocity and covariance are wrong.
                        self.failed = 'confirmed rest inconsistent with filter: restart required'
                        return events
            if ekf_p.zaru:
                self.ekf.update_rate_bias(w, math.radians(ekf_p.zaru_sigma_dps))
            self.last_zupt = sample.t
        elif not still and ekf_p.nhc and sample.t - self.last_nhc >= ekf_p.zupt_period_s:
            self._nhc(ekf_p.nhc_sigma_mps)
            self.last_nhc = sample.t
        return events

    def _nhc(self, sigma):
        x = self.ekf.x
        c, s = math.cos(x[YAW]), math.sin(x[YAW])
        lateral = -s * x[VX] + c * x[VY]
        H = [[0.0] * 6]
        H[0][VX], H[0][VY], H[0][YAW] = -s, c, -(c * x[VX] + s * x[VY])
        self.ekf._update(H, [-lateral], [sigma ** 2])

    # ---- UWB
    def uwb_sigma(self, record):
        ekf_p = self.config.ekf
        sigma = ekf_p.uwb_range_sigma_m * (max(record.get('hdop') or 1.0, 1.0) if ekf_p.uwb_use_hdop else 1.0)
        sigma = max(sigma, ekf_p.uwb_sigma_min_m)
        if record['fix_status'] == 'DEGRADED':
            sigma *= ekf_p.uwb_degraded_factor
        return sigma

    def uwb(self, t_s, record, fix, late, imu_age_s):
        """One UWB fix record (and its metre values). Returns the decision dict (accepted or a reason)."""
        ekf_p, timing = self.config.ekf, self.config.timing
        decision = {'what': 'uwb_update', 'fix_status': record['fix_status'], 'hdop': record.get('hdop'),
                    'residual_rms_m': fix['residual_rms_m'], 'sequence': record['sequence']}
        reason = None
        if late:
            reason = 'late'
        elif not self.use_uwb:
            reason = 'disabled_by_user'
        elif record['fix_status'] == 'NO_FIX':
            reason = 'no_fix'
        elif record['in_bounds'] is False:
            reason = 'out_of_bounds'
        elif record['fix_status'] == 'DEGRADED' and ekf_p.uwb_degraded == 'reject':
            reason = 'degraded'
        elif imu_age_s is None or imu_age_s > timing.imu_stale_s:
            reason = 'imu_stale'
        elif t_s < self.t:
            reason = 'older_than_filter'
        elif t_s < self.uwb_enabled_at:
            reason = 'measured_before_enable'
        if reason:
            return self._decide(decision, 'rejected', reason)
        if t_s > self.t:
            self.ekf.predict(t_s - self.t, *self.last_input)
            self.t = t_s
        sigma = self.uwb_sigma(record)
        z = (fix['x_m'], fix['y_m'])
        offset = self.config.mount.tag_offset_m
        accepted, nis, innovation = self.ekf.update_position(z, sigma, offset, ekf_p.uwb_gate_chi2)
        decision.update(sigma_m=round(sigma, 4), nis=round(nis, 3),
                        innovation_m=[round(innovation[0], 4), round(innovation[1], 4)])
        if accepted:
            self.accepted += 1
            self.last_accept = t_s
            self.rejected_run = []
            return self._decide(decision, 'accepted', None)
        self.rejected += 1
        self.rejected_run.append(z)
        n = ekf_p.uwb_reset_after
        if len(self.rejected_run) >= n:
            recent = self.rejected_run[-n:]
            mx, my = sum(p[0] for p in recent) / n, sum(p[1] for p in recent) / n
            if max(math.hypot(p[0] - mx, p[1] - my) for p in recent) <= ekf_p.uwb_reset_spread_m:
                # The filter has drifted away from consistent UWB data: restart the position there.
                yaw = self.ekf.x[YAW]
                lx, ly = offset
                c, s = math.cos(yaw), math.sin(yaw)
                self.ekf.reset_position(z[0] - (c * lx - s * ly), z[1] - (s * lx + c * ly), sigma)
                self.resets += 1
                self.rejected_run = []
                self.last_accept = t_s
                decision['position_reset'] = True
        return self._decide(decision, 'rejected', 'gate')

    def _decide(self, decision, result, reason):
        decision.update(result=result, reason=reason)
        self.last_decision = decision
        return decision

    def set_use_uwb(self, enabled, t_s):
        if enabled and not self.use_uwb:
            self.uwb_enabled_at = t_s        # nothing measured while it was off is applied afterwards
            self.rejected_run = []
        self.use_uwb = enabled

    # ---- output
    def state(self, now_s, imu_age_s):
        """(status for pose_message, state name, text)."""
        timing, ekf_p = self.config.timing, self.config.ekf
        if self.failed:
            return 'NO_FIX', 'failed', self.failed
        if imu_age_s is None or imu_age_s > timing.imu_stale_s:
            return 'NO_FIX', 'stale', 'no IMU data'
        if not self.use_uwb:
            return 'DEGRADED', 'uwb_off', 'UWB correction switched off: IMU only'
        if self.last_accept is None or now_s - self.last_accept > ekf_p.uwb_timeout_s:
            since = None if self.last_accept is None else now_s - self.last_accept
            return 'DEGRADED', 'no_uwb', ('no UWB accepted yet' if since is None
                                          else f'no UWB accepted for {since:.1f} s')
        if self.config.imu.algorithm == 'strapdown':
            return 'DEGRADED', 'conditional_attitude', 'UWB aided; attitude / accel calibration uncertainty not modelled'
        return 'FIX', 'running', ''

    def values(self):
        x, P = self.ekf.x, self.ekf.P
        return {'x': x[PX], 'y': x[PY], 'vx': x[VX], 'vy': x[VY], 'yaw_deg': math.degrees(x[YAW]),
                'bias_dps': math.degrees(x[BG]), 'std_x': math.sqrt(P[PX][PX]), 'std_y': math.sqrt(P[PY][PY]),
                'cov_xy': P[PX][PY], 'std_yaw_deg': math.degrees(math.sqrt(P[YAW][YAW])),
                'std_v': math.sqrt(max(P[VX][VX], P[VY][VY])), 'std_bias_dps': math.degrees(math.sqrt(P[BG][BG]))}

    def tag(self):
        return self.ekf.tag_prediction(self.config.mount.tag_offset_m)


def attitude_for(imu_only, calibration_samples, params):
    """The tilt attitude used to level the EKF input: the IMU-only odometry itself when it runs the tilt
    algorithm (same deterministic computation), otherwise a separate tilt instance."""
    if isinstance(imu_only.odometry, TiltOdometry):
        return imu_only.odometry, False
    return TiltOdometry(calibration_samples, replace(params, algorithm='tilt')), True


__all__ = ['ImuOnly', 'Fused', 'FilterError', 'Sample', 'attitude_for', 'levelled_input', 'wrap_pi']
