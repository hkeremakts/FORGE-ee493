"""Robust nonlinear least squares: Huber loss, iteratively reweighted (IRLS).

Choice: Huber (convex) instead of a redescending loss (Tukey/Cauchy). With only 3-4 ranges a
redescending loss can lock onto a wrong local minimum; Huber keeps a unique minimum in the
residuals and limits, but does not remove, the influence of one inconsistent range.

Threshold ``delta`` (default 0.10 m, ``solver.huber_threshold``): residuals up to delta are
treated quadratically. 0.10 m is about the P95 absolute error of the open-view T2-A1 captures
(53-111 mm) and well below the human-obstruction excursions (up to +778 mm). It comes from one
tag-anchor pair only.

Weights: every anchor starts with weight 1. No per-anchor uncertainty, RSSI or first-path
power is used because none has been measured (the firmware JSON does not report them).

Limits with four anchors (2 unknowns, 2 redundant ranges): one inconsistent range raises the
residuals and is usually down-weighted, but it cannot always be identified. Near the centre
of a symmetric layout an error on one anchor produces the same residual pattern as an error
on the opposite anchor, so the downweighted anchor may be the wrong one. With three anchors
there is one redundancy: an inconsistency can be detected but not attributed.
"""
from .nonlinear_least_squares import minimize


def solve(anchors, ranges, tag_z=0.0, initial=(0.0, 0.0), huber_threshold=0.10,
          max_iterations=100, **_options):
    return minimize(anchors, ranges, tag_z, initial, 'huber', delta=huber_threshold,
                    max_iterations=max_iterations)
