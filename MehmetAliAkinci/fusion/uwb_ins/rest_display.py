"""Display-only robust tag position, driven by the existing IMU rest decision."""
from collections import deque
from math import dist, isfinite


def median(points):
    """Smoothed Weiszfeld iteration (0.1 mm floor for coincident observations)."""
    def center(weights):
        return tuple(sum(w * p[i] for w, (_, p, _) in zip(weights, points)) / sum(weights)
                     for i in (0, 1))
    xy = center([w for _, _, w in points])
    for _ in range(40):
        candidate = center([w / max(dist(xy, p), .0001) for _, p, w in points])
        if dist(candidate, xy) < .00001:
            return candidate
        xy = candidate
    return xy


class RestDisplay:
    window = 2.0
    minimum = 7

    def __init__(self, timeout):
        self.timeout = timeout
        self.clear()

    def clear(self):
        self.points = deque(maxlen=256)
        self.start = self.lock = self.pending = None
        self.quality = 0.

    def expire(self, t):
        if self.points and t - self.points[-1][0] >= self.timeout:
            self.clear()

    def add(self, t, fix):
        self.expire(t)
        if self.points and t <= self.points[-1][0]:
            return
        if fix['status'] == 'NO_FIX' or 'device_reset' in fix['flags']:
            self.clear()
            return
        xy = (fix['x_m'], fix['y_m'])
        h, r = fix['hdop'], fix['residual_rms_m']
        n = len(fix['anchors_used'])
        if (fix['status'] not in ('FIX', 'DEGRADED') or not fix['in_bounds'] or n < 3
                or not all(isinstance(x, (int, float)) and isfinite(x) for x in (*xy, h, r))
                or h <= 0 or r < 0):
            self.pending = None
            return
        # Heuristic precision proxy, not a calibrated measurement covariance.
        weight = min(n / 4, 1) / (max(1., h)**2 * (1 + (r / .10)**2))
        if fix['status'] == 'DEGRADED':
            weight *= .5
        if not self.points:
            self.start = t
        self.points.append((t, xy, weight))
        while t - self.points[0][0] > self.window + 1e-6:
            self.points.popleft()
        if t - self.start < self.window - 1e-6 or len(self.points) < self.minimum:
            self.pending = None
            return
        center = median(self.points)
        cluster = [w for _, p, w in self.points if dist(p, center) <= .12]
        quality = sum(cluster) / len(self.points)
        if len(cluster) < .7 * len(self.points):
            self.pending = None
            return
        if self.lock is None:
            self.lock, self.quality = center, quality
        elif dist(center, self.lock) <= .15 or quality <= self.quality * 1.1:
            self.pending = None
        elif self.pending is None or dist(center, self.pending[1]) > .05:
            self.pending = (t, center)
        elif t - self.pending[0] >= 2.:
            self.lock, self.quality, self.pending = center, quality, None

    def snapshot(self, t):
        if self.points and t - self.points[-1][0] >= self.timeout:
            return dict(xy=None, samples=0)
        return dict(xy=self.lock, samples=len(self.points))
