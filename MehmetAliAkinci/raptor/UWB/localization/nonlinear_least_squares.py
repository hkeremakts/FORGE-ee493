"""Nonlinear least squares on range residuals (damped Newton), pure Python.

Minimizes  sum_i rho(e_i),  e_i = ||(x, y, tag_z) - (x_i, y_i, z_i)|| - r_i  over x, y.
- ``loss='l2'``: rho(e) = e^2 / 2 (plain nonlinear least squares, this module's solver).
- ``loss='huber'``: used by robust_least_squares; residuals beyond ``delta`` contribute
  linearly. Reported weights are the IRLS-equivalent w_i = min(1, delta / |e_i|).
Each step is a Newton step on the exact 2x2 Hessian of the objective, damped
(Levenberg, lambda * I) until the Hessian is positive definite and the cost decreases. The
initial point comes from the linear solver (see localization_engine), so the result is
deterministic for a given input.
"""
import math

from .geometry_analysis import eig_sym2, jacobian, solve_sym2
from .solver_result import SolverResult


def _rho(error, loss, delta):
    if loss == 'l2' or abs(error) <= delta:
        return 0.5 * error * error
    return delta * abs(error) - 0.5 * delta * delta


def _weight(error, loss, delta):
    if loss == 'l2' or abs(error) <= delta:
        return 1.0
    return delta / abs(error)


def _cost(anchors, ranges, tag_z, x, y, loss, delta):
    _, predicted = jacobian(anchors, x, y, tag_z)
    return sum(_rho(p - r, loss, delta) for p, r in zip(predicted, ranges))


def minimize(anchors, ranges, tag_z, initial, loss='l2', delta=0.10, max_iterations=100,
             step_tolerance=1e-7):
    if len(anchors) < 3 or len(anchors) != len(ranges):
        return SolverResult(False, message='needs >= 3 anchors with ranges')
    x, y = initial
    cost = _cost(anchors, ranges, tag_z, x, y, loss, delta)
    damping = 1e-6
    converged = False
    iteration = 0
    for iteration in range(1, max_iterations + 1):
        rows, predicted = jacobian(anchors, x, y, tag_z)
        errors = [p - r for p, r in zip(predicted, ranges)]
        # psi = d rho / d e; curvature = d2 rho / d e2 (Huber: 0 beyond the threshold).
        psi = [e if loss == 'l2' or abs(e) <= delta else math.copysign(delta, e) for e in errors]
        curvature = [1.0 if loss == 'l2' or abs(e) <= delta else 0.0 for e in errors]
        gx = sum(q * j[0] for q, j in zip(psi, rows))
        gy = sum(q * j[1] for q, j in zip(psi, rows))
        # Full Newton Hessian: sum h_i u u^T + psi_i (I - u u^T) / d_i, with d_i the 3D distance
        # and u its horizontal direction. The second term matters when residuals stay large
        # (outliers, 3 anchors); dropping it (Gauss-Newton) converges very slowly there.
        a = b = c = 0.0
        for h, q, (ux, uy), distance in zip(curvature, psi, rows, predicted):
            inverse = q / max(distance, 1e-6)
            a += h * ux * ux + inverse * (1.0 - ux * ux)
            b += h * ux * uy - inverse * ux * uy
            c += h * uy * uy + inverse * (1.0 - uy * uy)
        if math.hypot(gx, gy) < 1e-12:
            converged = True
            break
        accepted = False
        while damping < 1e12:
            low, _ = eig_sym2(a + damping, b, c + damping)
            if low <= 0:  # indefinite Hessian: add damping until positive definite
                damping = max(10 * damping, 1.1 * (damping - low))
                continue
            dx, dy = solve_sym2(a + damping, b, c + damping, -gx, -gy, 0.0)
            candidate = _cost(anchors, ranges, tag_z, x + dx, y + dy, loss, delta)
            if candidate <= cost:
                x, y, cost = x + dx, y + dy, candidate
                damping = max(damping / 10, 1e-12)
                accepted = True
                break
            damping *= 10
        if not accepted:
            # No damped step lowers the cost: stationary point within numerical precision.
            converged = math.hypot(gx, gy) < 1e-6
            break
        if math.hypot(dx, dy) < step_tolerance:
            converged = True
            break
    if not (math.isfinite(x) and math.isfinite(y)):
        return SolverResult(False, message='solver diverged (non-finite estimate)', iterations=iteration)
    _, predicted = jacobian(anchors, x, y, tag_z)
    final_weights = [_weight(p - r, loss, delta) for p, r in zip(predicted, ranges)]
    return SolverResult(True, x, y, converged=converged, iterations=iteration,
                        message='converged' if converged else 'iteration limit reached',
                        weights=final_weights if loss != 'l2' else None)


def solve(anchors, ranges, tag_z=0.0, initial=(0.0, 0.0), max_iterations=100, **_options):
    return minimize(anchors, ranges, tag_z, initial, 'l2', max_iterations=max_iterations)
