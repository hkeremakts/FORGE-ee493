"""The fusion core: IMU estimator + 2D Kalman filter, no threads, no I/O. Same code for live, replay and sim.

Inputs (time t in seconds on one monotonic clock):
    imu_sample(t, raw, flags)   raw MPU6500 counts (ax, ay, az, temp, gx, gy, gz) and driver flags
    imu_event(t, kind, detail)  driver events (register_changed, reconfigured, i2c_error, ...)
    uwb_record(t, record)       a fix record of the existing UWB LocalizationEngine (raptor/UWB)
    tick(t)                     time passes without data (coasting, staleness)
Outputs: lists of map pose messages (livemap/state.py format) for sources 'imu' and 'fused'.
"""
from collections import deque
import math

from . import paths  # noqa: F401
from .config import Config
from .imu_estimator import ImuEstimator, wrap
from .kf2d import Kf2d
from localization.coordinate_system import to_metres
from livemap.state import pose_message

EVENT_TEXT = {
    'register_changed': 'IMU yazmaçları çalışırken değişti (çip resetlenmiş olabilir): {detail}. Yeniden yapılandırılıyor.',
    'reconfigured': 'IMU yeniden yapılandırıldı; sonraki 1 s örnekleri kullanılmıyor.',
    'reconfigure_failed': 'IMU yeniden yapılandırılamadı: {detail}',
    'i2c_error': 'IMU I2C okuma hatası: {detail}',
    'i2c_recovered': 'IMU I2C bağlantısı geri geldi ({detail}).',
    'reopen_failed': 'IMU yeniden açılamadı: {detail}',
    'reopened': 'IMU yeniden açıldı ve ayarlandı.',
    'long_gap': 'IMU örneklerinde uzun boşluk: {detail}',
    'watchdog_read_failed': 'IMU yazmaç denetimi okunamadı: {detail}',
}


class Engine:
    def __init__(self, config=None, origin=None, yaw0_deg=0.0, simulated=False, origin_wait_s=2.0):
        """origin: (x, y) metres for the IMU-only start; None = first UWB fix (or 0, 0 after origin_wait_s)."""
        self.c = config or Config()
        self.imu = ImuEstimator(self.c.imu)
        self.kf = Kf2d(self.c.kf.accel_sigma)
        self.origin, self.yaw0 = origin, math.radians(yaw0_deg)
        self.simulated, self.origin_wait_s = simulated, origin_wait_s
        self.heading = self.yaw0          # fused heading: gyro + correction from the UWB track
        self.heading_correction = 0.0     # total correction applied so far, rad
        self.kf_t = None
        self.last_imu_t = None
        self.calibrated_at = None
        self.last_uwb = None              # (t, x, y, status)
        self.last_accept_t = None
        self.last_uwb_status = None
        self.rejects = 0
        self.last_nis = None
        self.next_publish = None
        self.next_zupt = None
        self.events = deque(maxlen=50)    # (t, text)
        self.counters = {'uwb_fixes': 0, 'uwb_no_fix': 0, 'uwb_accepted': 0, 'uwb_rejected': 0, 'kf_reinit': 0,
                         'zupt_updates': 0, 'zupt_rejected': 0, 'zupt_vetoed': 0, 'imu_events': 0}
        self.imu_link = 'waiting'
        self._track_t = None
        self.uwb_recent = deque()         # (t, x, y) of the last 1.2 s of UWB fixes

    # ------------------------------------------------------------------ helpers
    def warn(self, t, text):
        if not self.events or self.events[-1][1] != text:
            self.events.append((t, text))

    def _drain_imu_warnings(self):
        for t, text in self.imu.warnings:
            self.warn(t, text)
        self.imu.warnings.clear()

    def warnings(self, t, keep_s=30.0):
        """Texts for the page: the current state first, then recent events."""
        out = []
        if self.simulated:
            out.append('SİMÜLE VERİ: sensör yok, gösterilen her şey sentetik.')
        progress = self.imu.calibration_progress()
        if self.imu.phase == 'calibrating':
            out.append('IMU kalibrasyonu: robotu kıpırdatmayın'
                       + ('' if progress is None else f' ({100 * progress:.0f} %)'))
        if self.imu_link == 'down':
            out.append('IMU verisi yok: füzyon yalnız UWB ile (sabit hız modeli) çalışıyor.')
        age = self.uwb_age(t)
        if self.kf.initialised and age is not None and age > self.c.kf.coast_degraded_s:
            if age <= self.c.kf.coast_max_s:
                out.append(f'UWB {age:.1f} s yok: füzyon yalnız IMU ile ilerliyor (kayma artar).')
            else:
                out.append(f'UWB {age:.0f} s yok: füzyon konumu geçersiz (NO_FIX), UWB gelince yeniden başlar.')
        out += [text for when, text in self.events if t - when <= keep_s]
        return out

    def uwb_age(self, t):
        return None if self.last_accept_t is None else t - self.last_accept_t

    def uwb_moving(self, t):
        """True when recent UWB fixes show clear motion (mean of the last 0.5 s vs the 0.5 s before)."""
        limit = self.c.kf.zupt_uwb_veto_m
        if not limit:
            return False
        new = [(x, y) for tt, x, y in self.uwb_recent if t - 0.5 <= tt <= t]
        old = [(x, y) for tt, x, y in self.uwb_recent if t - 1.0 <= tt < t - 0.5]
        if len(new) < 2 or len(old) < 2:
            return False
        mx = lambda pts, i: sum(p[i] for p in pts) / len(pts)
        return math.hypot(mx(new, 0) - mx(old, 0), mx(new, 1) - mx(old, 1)) > limit

    def imu_stale(self, t):
        return self.last_imu_t is None or t - self.last_imu_t > self.c.kf.imu_stale_s

    # ------------------------------------------------------------------ IMU
    def imu_event(self, t, kind, detail=None):
        self.counters['imu_events'] += 1
        if kind in ('link_down',):
            self.imu_link = 'down'
        elif kind in ('link_up',):
            self.imu_link = 'up'
        template = EVENT_TEXT.get(kind)
        if template:
            text = ', '.join(f'{k}={v}' for k, v in (detail or {}).items()) if isinstance(detail, dict) else str(detail)
            self.warn(t, template.format(detail=text[:200]))

    def imu_sample(self, t, raw, flags=0):
        self.imu_link = 'up'
        self.last_imu_t = t
        used = self.imu.sample(t, raw, flags)
        self._drain_imu_warnings()
        est = self.imu
        if est.calibrated and self.calibrated_at is None:
            self.calibrated_at = est.t
            self.warn(t, 'IMU kalibrasyonu bitti: ' + ', '.join(f'{k} {v}' for k, v in est.calibration.items()))
        if est.phase == 'waiting_origin':
            self._place_imu(t)
        if not used or not est.valid_sample:
            return self._publish(t)
        dt = 0.0 if self.kf_t is None else est.t - self.kf_t
        if dt < 0:
            dt = 0.0
        if dt > self.c.imu.max_dt_s:
            # gap: predict with constant velocity, do not integrate a stale acceleration
            self.kf.predict(dt, 0.0, 0.0)
            dt = 0.0
        self.heading = wrap(self.heading + est.yaw_rate * dt)
        c, s = math.cos(self.heading), math.sin(self.heading)
        ax = c * est.a_fwd - s * est.a_left
        ay = s * est.a_fwd + c * est.a_left
        if self.kf.initialised and dt > 0:
            self.kf.predict(dt, ax, ay)
            age = self.uwb_age(est.t)
            if age is not None and age > self.c.kf.coast_degraded_s:
                self.kf.scale_velocity(math.exp(-dt / self.c.kf.coast_velocity_tau_s))
            if est.still and (self.next_zupt is None or est.t >= self.next_zupt):
                self.next_zupt = est.t + 0.1
                if self.uwb_moving(est.t):
                    self.counters['zupt_vetoed'] += 1
                else:
                    ok, _ = self.kf.update_velocity_zero(self.c.kf.zupt_sigma, self.c.kf.zupt_gate_chi2)
                    self.counters['zupt_updates' if ok else 'zupt_rejected'] += 1
            self.kf.clamp_speed(self.c.kf.max_speed)
        self.kf_t = est.t
        return self._publish(t)

    def _place_imu(self, t):
        if self.origin is not None:
            x, y = self.origin
            how = 'verilen başlangıç'
        elif self.last_uwb is not None and t - self.last_uwb[0] <= 1.0:
            x, y = self.last_uwb[1], self.last_uwb[2]
            how = 'son UWB konumu'
        elif self.calibrated_at is not None and t - self.calibrated_at >= self.origin_wait_s:
            x, y = 0.0, 0.0
            how = 'UWB yok, (0, 0)'
        else:
            return
        self.imu.set_origin(x, y, self.yaw0)
        self.warn(t, f'IMU-only başlangıcı: x {x:+.2f} m, y {y:+.2f} m, yön {math.degrees(self.yaw0):.0f}° ({how}).')

    # ------------------------------------------------------------------ UWB
    def uwb_record(self, t, record):
        """A record of LocalizationEngine.process_packet (or None). Returns messages."""
        if record is None:
            return []
        status = record.get('fix_status')
        if status not in ('FIX', 'DEGRADED') or record.get('x') is None:
            self.counters['uwb_no_fix'] += 1
            return self._publish(t, force=True)
        units = record.get('units', 'm')
        x, y = to_metres(record['x'], units), to_metres(record['y'], units)
        residual = record.get('residual_rms')
        residual = None if residual is None else to_metres(residual, units)
        return self.uwb_fix(t, x, y, status, residual)

    def uwb_fix(self, t, x, y, status, residual=None):
        self.counters['uwb_fixes'] += 1
        self.last_uwb = (t, x, y, status)
        self.uwb_recent.append((t, x, y))
        while self.uwb_recent and self.uwb_recent[0][0] < t - 1.2:
            self.uwb_recent.popleft()
        kc = self.c.kf
        sigma = kc.uwb_sigma_fix_m if status == 'FIX' else kc.uwb_sigma_degraded_m
        if residual is not None:
            sigma = max(sigma, residual)
        age = self.uwb_age(t)
        if not self.kf.initialised or (age is not None and age > kc.coast_max_s):
            if self.kf.initialised:
                self.counters['kf_reinit'] += 1
                self.warn(t, 'UWB geri geldi: füzyon UWB konumunda yeniden başlatıldı.')
            self.kf.init(x, y, sigma)
            self.kf_t = t
            self._accepted(t, status)
            return self._publish(t, force=True)
        if self.kf_t is None or t - self.kf_t > 0:
            if self.imu_stale(t) and self.kf_t is not None:
                self.kf.predict(t - self.kf_t, 0.0, 0.0)
                self.kf_t = t
        accepted, nis = self.kf.update_position(x, y, sigma, kc.gate_chi2)
        self.last_nis = nis
        if accepted:
            self.counters['uwb_accepted'] += 1
            self.rejects = 0
            self._accepted(t, status)
            self._track_heading(t)
        else:
            self.counters['uwb_rejected'] += 1
            self.rejects += 1
            if self.rejects >= kc.reinit_after_rejects:
                self.counters['kf_reinit'] += 1
                self.warn(t, f'{self.rejects} UWB konumu üst üste reddedildi: füzyon UWB konumunda yeniden başlatıldı.')
                self.kf.init(x, y, sigma)
                self.kf_t = t
                self.rejects = 0
                self._accepted(t, status)
        return self._publish(t, force=True)

    def _accepted(self, t, status):
        self.last_accept_t = t
        self.last_uwb_status = status

    def _track_heading(self, t):
        """Drive direction from the filter (UWB-driven) vs gyro heading. A wheeled robot moves along its heading."""
        kc = self.c.kf
        if not kc.heading_from_track or not self.imu.calibrated or self.imu_stale(t):
            return
        vx, vy = self.kf.s[2], self.kf.s[3]
        speed = math.hypot(vx, vy)
        if speed < kc.track_min_speed or self.kf.vel_sigma > 0.5 * speed or self.imu.still:
            return
        if abs(self.imu.yaw_rate) > math.radians(kc.track_max_turn_dps):
            return
        diff = wrap(math.atan2(vy, vx) - self.heading)
        if abs(diff) > math.pi / 2:          # driving backwards
            diff = wrap(diff + math.pi)
        dt = 0.0 if self._track_t is None else min(1.0, t - self._track_t)
        self._track_t = t
        step = diff * min(1.0, dt / kc.track_tau_s)
        limit = math.radians(kc.track_max_step_deg)
        step = max(-limit, min(limit, step))
        self.heading = wrap(self.heading + step)
        self.heading_correction += step

    # ------------------------------------------------------------------ output
    def tick(self, t):
        return self._publish(t, force=True)

    def _publish(self, t, force=False):
        period = 1.0 / self.c.imu.publish_hz
        if not force and self.next_publish is not None and t < self.next_publish:
            return []
        self.next_publish = t + period
        return [self.imu_message(t), self.fused_message(t)]

    def imu_message(self, t):
        est = self.imu
        details = {'phase': est.phase, 'still': est.still, 'simulated': self.simulated,
                   'yaw_deg': round(math.degrees(est.yaw), 2), 'yaw_rate_dps': round(math.degrees(est.yaw_rate), 3),
                   'speed': round(math.hypot(est.vx, est.vy), 3), 'total_turn_deg': round(math.degrees(est.total_turn), 1),
                   'counters': dict(est.counters), 'calibration': est.calibration}
        flags = ['simulated'] if self.simulated else []
        if self.last_imu_t is not None and t - self.last_imu_t > 0.5:
            return pose_message('imu', t, 'NO_FIX', reason='imu_stale', flags=flags, details=details)
        if est.phase != 'running':
            reason = 'calibrating' if est.phase == 'calibrating' else 'waiting_for_start_position'
            return pose_message('imu', t, 'NO_FIX', reason=reason, flags=flags, details=details)
        if est.still:
            flags.append('still')
        return pose_message('imu', t, 'DEGRADED', round(est.x, 4), round(est.y, 4), round(est.yaw, 4),
                            reason='dead_reckoning', flags=flags, details=details)

    def fused_message(self, t):
        kf, kc = self.kf, self.c.kf
        age = self.uwb_age(t)
        details = {'pos_sigma': round(kf.pos_sigma, 4), 'vel_sigma': round(kf.vel_sigma, 4),
                   'speed': round(math.hypot(kf.s[2], kf.s[3]), 3), 'nis': None if self.last_nis is None else round(self.last_nis, 2),
                   'uwb_age_s': None if age is None else round(age, 2), 'heading_deg': round(math.degrees(self.heading), 2),
                   'heading_correction_deg': round(math.degrees(self.heading_correction), 2),
                   'imu_still': self.imu.still, 'counters': dict(self.counters), 'simulated': self.simulated}
        flags = ['simulated'] if self.simulated else []
        if self.imu_stale(t):
            flags.append('no_imu')
        if not kf.initialised:
            return pose_message('fused', t, 'NO_FIX', reason='waiting_for_uwb', flags=flags, details=details)
        if age is not None and age > kc.coast_max_s:
            return pose_message('fused', t, 'NO_FIX', reason='uwb_lost', flags=flags, details=details)
        status = 'FIX' if self.last_uwb_status == 'FIX' else 'DEGRADED'
        reason = None
        if age is not None and age > kc.coast_degraded_s:
            status, reason = 'DEGRADED', 'imu_only_coasting'
            flags.append('imu_only')
        heading = None if not self.imu.calibrated else round(self.heading, 4)
        return pose_message('fused', t, status, round(kf.s[0], 4), round(kf.s[1], 4), heading, reason=reason,
                            flags=flags, residual_rms=round(kf.pos_sigma, 4), details=details)

    def summary(self):
        return {'imu': dict(self.imu.counters, phase=self.imu.phase, calibration=self.imu.calibration),
                'fusion': dict(self.counters, heading_correction_deg=round(math.degrees(self.heading_correction), 2))}
