"""Wheel commands: manual, timed programme, waypoint following. Commands pass one ramp; emergency stop bypasses it."""
import math

from . import settings as S
from .settings import wrap_deg

NAV_SOURCES = ('encoder', 'fused', 'truth')   # 'truth' is a control test mode: never a localization result
MANUAL_TIMEOUT_S = 0.6                        # wall seconds without a key or button repeat -> stop


class WheelOdometry:
    """Dead reckoning for the waypoint DRIVER only, from delivered encoder samples. Not a localization estimate."""

    def __init__(self, x, y, yaw_deg):
        self.x, self.y, self.yaw, self.last = x, y, math.radians(yaw_deg), {}

    def update(self, delivered):
        g = S.robot_cached()['geometry']
        d = {}
        for side in ('left', 'right'):
            v = delivered[side]
            d[side] = 0.0 if v is None or side not in self.last else (v - self.last[side]) * g['wheel_radius_m']
            if v is not None:
                self.last[side] = v
        turn = (d['right'] - d['left']) / g['track_width_m']
        mid = self.yaw + turn / 2
        self.x += (d['left'] + d['right']) / 2 * math.cos(mid)
        self.y += (d['left'] + d['right']) / 2 * math.sin(mid)
        self.yaw += turn

    def pose(self):
        return self.x, self.y, math.degrees(self.yaw)


class Drive:
    def __init__(self):
        c = S.robot_cached()
        self.limits, g = c['drive'], c['geometry']
        self.radius, self.track = g['wheel_radius_m'], g['track_width_m']
        self.wheel_max = c['physics']['motor_max_speed_rad_s']
        self.reset()

    def reset(self):
        self.mode, self.v, self.w, self.estop = 'idle', 0.0, 0.0, False
        self.manual, self.manual_wall = (0.0, 0.0), -math.inf
        self.program, self.program_t0 = [], None
        self.waypoints, self.index, self.nav_source, self.cruise = [], 0, 'encoder', 0.25
        self.reached = []

    def command_manual(self, v, w, wall):
        v, w = float(v), float(w)
        if not (math.isfinite(v) and math.isfinite(w)):
            raise ValueError('hız sonlu olmalı')
        self.mode, self.manual, self.manual_wall = 'manual', (v, w), wall

    def start_program(self, segments, t):
        """segments [(duration s, v, w)]. With the symmetric ramp, distance = sum(v*T) and angle = sum(w*T)."""
        self.mode, self.program, self.program_t0 = 'program', list(segments), t

    def start_waypoints(self, points, source, speed=0.25):
        if source not in NAV_SOURCES:
            raise ValueError(f'waypoint kaynağı {", ".join(NAV_SOURCES)} olmalı')
        self.mode, self.waypoints, self.index, self.nav_source = 'waypoints', [tuple(p) for p in points], 0, source
        self.cruise, self.reached = min(float(speed), self.limits['max_linear_m_s']), []

    def stop(self):
        self.mode = 'idle'

    def emergency(self, on):
        self.estop = bool(on)
        if on:
            self.mode, self.v, self.w = 'idle', 0.0, 0.0

    @property
    def moving_command(self):
        return self.mode != 'idle' or self.v or self.w

    def program_length(self):
        return sum(s[0] for s in self.program)

    def _target(self, t, wall, nav_pose):
        if self.mode == 'manual':
            return self.manual if wall - self.manual_wall < MANUAL_TIMEOUT_S else (0.0, 0.0)
        if self.mode == 'program':
            left = t - self.program_t0
            for duration, v, w in self.program:
                if left < duration - 1e-9:
                    return v, w
                left -= duration
            self.mode = 'idle'
        if self.mode == 'waypoints':
            if self.index >= len(self.waypoints):
                self.mode = 'idle'
                return 0.0, 0.0
            if nav_pose is None or nav_pose[2] is None:
                return 0.0, 0.0                       # the chosen source has no pose: wait, never fall back silently
            x, y, yaw = nav_pose
            gx, gy = self.waypoints[self.index]
            distance = math.hypot(gx - x, gy - y)
            if distance < 0.10:
                self.reached.append({'index': self.index, 't': round(t, 3)})
                self.index += 1
                return 0.0, 0.0
            error = math.radians(wrap_deg(math.degrees(math.atan2(gy - y, gx - x)) - yaw))
            w = max(-1.2, min(1.2, 2.5 * error))
            return (0.0 if abs(error) > 0.35 else min(self.cruise, 0.9 * distance + 0.05) * math.cos(error)), w
        return 0.0, 0.0

    def step(self, t, dt, wall, nav_pose=None):
        """Wheel speeds (left, right) in rad/s."""
        if self.estop:
            self.v = self.w = 0.0
            return 0.0, 0.0
        v, w = self._target(t, wall, nav_pose)
        lim = self.limits
        v, w = max(-lim['max_linear_m_s'], min(lim['max_linear_m_s'], v)), max(-lim['max_angular_rad_s'], min(lim['max_angular_rad_s'], w))
        dv, dw = lim['linear_accel_m_s2'] * dt, lim['angular_accel_rad_s2'] * dt
        self.v += max(-dv, min(dv, v - self.v))
        self.w += max(-dw, min(dw, w - self.w))
        clip = lambda x: max(-self.wheel_max, min(self.wheel_max, x))
        return clip((self.v - self.w * self.track / 2) / self.radius), clip((self.v + self.w * self.track / 2) / self.radius)
