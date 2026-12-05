"""Linear least-squares multilateration (baseline and initializer for the iterative solvers).

With horizontal ranges d_i^2 = r_i^2 - (z_i - tag_z)^2, each anchor gives
    x^2 + y^2 - 2 x x_i - 2 y y_i + k_i = d_i^2,   k_i = x_i^2 + y_i^2.
Subtracting the mean equation removes the unknown x^2 + y^2 and treats every anchor alike
(no single reference anchor whose error leaks into every row):
    2 (x_i - x_mean) x + 2 (y_i - y_mean) y = (k_i - k_mean) - (d_i^2 - d2_mean).
The 2x2 normal equations are solved in closed form. The linearization weights squared-range
errors, so it is not the maximum-likelihood estimate under range noise; the nonlinear
solvers refine it.
"""
from .geometry_analysis import solve_sym2
from .solver_result import SolverResult


def solve(anchors, ranges, tag_z=0.0, **_options):
    """anchors: [(x, y, z)] metres; ranges: [r] metres (same order)."""
    n = len(anchors)
    if n < 3 or n != len(ranges):
        return SolverResult(False, message='linear solver needs >= 3 anchors with ranges')
    d2 = [r * r - (a[2] - tag_z) ** 2 for a, r in zip(anchors, ranges)]
    k = [a[0] * a[0] + a[1] * a[1] for a in anchors]
    mx = sum(a[0] for a in anchors) / n
    my = sum(a[1] for a in anchors) / n
    mk = sum(k) / n
    md2 = sum(d2) / n
    rows = [(2 * (a[0] - mx), 2 * (a[1] - my)) for a in anchors]
    rhs = [(ki - mk) - (di - md2) for ki, di in zip(k, d2)]
    a11 = sum(r[0] * r[0] for r in rows)
    a12 = sum(r[0] * r[1] for r in rows)
    a22 = sum(r[1] * r[1] for r in rows)
    b1 = sum(r[0] * v for r, v in zip(rows, rhs))
    b2 = sum(r[1] * v for r, v in zip(rows, rhs))
    try:
        x, y = solve_sym2(a11, a12, a22, b1, b2, 1e-9)
    except ValueError as exc:
        return SolverResult(False, message=f'linear solver: {exc}')
    return SolverResult(True, x, y, converged=True, iterations=0, message='closed form')
