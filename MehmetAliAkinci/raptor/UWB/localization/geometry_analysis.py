"""2x2 linear algebra and geometry diagnostics for planar multilateration (pure Python)."""
import math


def eig_sym2(a, b, c):
    """Eigenvalues (low, high) of the symmetric matrix [[a, b], [b, c]]."""
    mean = (a + c) / 2.0
    radius = math.hypot((a - c) / 2.0, b)
    return mean - radius, mean + radius


def solve_sym2(a, b, c, rhs_x, rhs_y, min_ratio=1e-12):
    """Solve [[a, b], [b, c]] p = rhs. Raises ValueError for a singular/ill-conditioned matrix."""
    low, high = eig_sym2(a, b, c)
    if not high > 0 or low <= min_ratio * high:
        raise ValueError('singular normal matrix')
    det = a * c - b * b
    return (c * rhs_x - b * rhs_y) / det, (a * rhs_y - b * rhs_x) / det


def anchor_geometry(points, min_ratio=1e-3):
    """Planar spread of the anchors used in a fix.

    ``ratio`` is the smallest/largest eigenvalue of the anchors' 2D scatter matrix: 1 for a
    square, 0 for collinear or coincident anchors. The linear solver's normal matrix is
    proportional to this scatter matrix, so the ratio is also its inverse condition number.
    """
    n = len(points)
    if n < 3:
        return {'ok': False, 'ratio': None, 'reason': 'fewer than 3 anchors'}
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    sxx = sum((p[0] - mx) ** 2 for p in points)
    syy = sum((p[1] - my) ** 2 for p in points)
    sxy = sum((p[0] - mx) * (p[1] - my) for p in points)
    low, high = eig_sym2(sxx, sxy, syy)
    if high <= 1e-12:
        return {'ok': False, 'ratio': 0.0, 'reason': 'anchors coincide'}
    ratio = max(low, 0.0) / high
    if ratio < min_ratio:
        return {'ok': False, 'ratio': ratio, 'reason': 'anchors (nearly) collinear'}
    return {'ok': True, 'ratio': ratio, 'reason': None}


def jacobian(anchors, x, y, tag_z):
    """Rows d(predicted range)/d(x, y) and predicted 3D ranges at (x, y)."""
    rows, predicted = [], []
    for ax, ay, az in anchors:
        dx, dy, dz = x - ax, y - ay, tag_z - az
        distance = math.sqrt(dx * dx + dy * dy + dz * dz)
        predicted.append(distance)
        safe = max(distance, 1e-9)
        rows.append((dx / safe, dy / safe))
    return rows, predicted


def hdop(anchors, x, y, tag_z):
    """Horizontal dilution of precision sqrt(trace((J^T J)^-1)); None if singular."""
    rows, _ = jacobian(anchors, x, y, tag_z)
    a = sum(r[0] * r[0] for r in rows)
    b = sum(r[0] * r[1] for r in rows)
    c = sum(r[1] * r[1] for r in rows)
    low, high = eig_sym2(a, b, c)
    if low <= 1e-12:
        return None
    return math.sqrt(1.0 / low + 1.0 / high)
