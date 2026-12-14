"""S6 acceptance criteria, fixed BEFORE any S6 development run or tuning (LOG maa-2026-12-14-s6-hybrid).

Applied to the VALIDATION partition only: fresh seeds VALIDATION_SEED_BASE + 0..VALIDATION_COUNT-1 of the existing
vehicle-trajectory family (analysis/ai_imu_evaluation/dataset.make_trajectory), disjoint from the S4/S5 training
seeds (2026121700+), the S2/S3 named scenarios and the earlier unified held-out seeds (2027011900-2027011911).
R1 = S3 NHC-only, R2 = S3 NHC+ZUPT+ZARU, both with their committed configurations. All numbers are synthetic.

Decision rule: S6 is recommended as the IMU core for fusion only if every criterion passes. Otherwise S3 stays the
recommended estimator and S6 remains an experimental option. No re-tuning after the validation run.
"""

CRITERIA = (
    ("AC1_false_stops", "total false ZUPT updates of S6 <= 0.5 x those of R2, and S6 has no more trajectories with "
                        "a false ZUPT than R2"),
    ("AC2_vs_combined", "geometric mean of the paired horizontal ATE ratios S6/R2 <= 1.00"),
    ("AC3_vs_nhc", "geometric mean of the paired ATE ratios S6/R1 <= 1.10 and median ATE S6 <= 1.10 x median R1"),
    ("AC4_worst_case", "every trajectory: ATE S6 <= 1.5 x max(ATE R1, ATE R2) + 0.05 m"),
    ("AC5_heading", "median heading RMSE S6 <= 1.25 x median R2 + 0.005 deg"),
    ("AC6_consistency", "median position NEES/dof S6 <= 3.0, and trajectories with NEES/dof > 10 <= max(those of R1, "
                        "10 % of the trajectories)"),
    ("AC7_static_drift", "median horizontal drift rate over true rest intervals >= 3 s: S6 <= 1.25 x R2 + 0.001 m/s"),
    ("AC8_slip", "slip-tagged trajectories: median ATE S6 <= 1.10 x median R1"),
    ("AC9_latency", "PC serial latency per sample: mean S6 <= 1.5 x mean R2 and p99 S6 <= 1000 us (10 % of the "
                    "10 ms budget at 100 Hz; PC only, no Pi claim)"),
    ("AC10_faults", "named fault scenarios (12 saturation, 13 timestamp gaps / invalid sample): S6 finishes, all "
                    "outputs finite, ATE S6 <= 1.5 x ATE R2 + 0.05 m"),
)

VALIDATION_SEED_BASE = 2027031900
VALIDATION_COUNT = 24
DEVELOPMENT_SEED_BASE = 2027021900
DEVELOPMENT_COUNT = 12


def _gm(x):
    import numpy as np
    x = np.asarray(x, dtype=float)
    return float(np.exp(np.mean(np.log(x))))


def evaluate(rows, latency, faults, s6="S6_deterministic", r1="S3_nhc", r2="S3_nhc_zupt_zaru"):
    """{criterion: {"pass": bool, "detail": ...}} from validation rows (one per trajectory x method)."""
    import numpy as np
    by = {}
    for r in rows:
        by.setdefault(r["case"], {})[r["method"]] = r
    cases = sorted(c for c, m in by.items() if all(k in m for k in (s6, r1, r2)))
    A = {m: np.array([by[c][m]["ate_horizontal_m"] for c in cases]) for m in (s6, r1, r2)}
    out = {}
    fz = {m: [by[c][m]["false_zupt_updates"] for c in cases] for m in (s6, r2)}
    out["AC1_false_stops"] = {"pass": sum(fz[s6]) <= 0.5 * sum(fz[r2]) and
                              sum(x > 0 for x in fz[s6]) <= sum(x > 0 for x in fz[r2]),
                              "detail": {"S6_total": sum(fz[s6]), "R2_total": sum(fz[r2]),
                                         "S6_trajectories": sum(x > 0 for x in fz[s6]),
                                         "R2_trajectories": sum(x > 0 for x in fz[r2])}}
    g2 = _gm(A[s6] / A[r2])
    out["AC2_vs_combined"] = {"pass": g2 <= 1.0, "detail": {"geometric_mean_ratio": g2,
                                                            "wins": int(np.sum(A[s6] < A[r2])), "n": len(cases)}}
    g1 = _gm(A[s6] / A[r1])
    m6, m1 = float(np.median(A[s6])), float(np.median(A[r1]))
    out["AC3_vs_nhc"] = {"pass": g1 <= 1.10 and m6 <= 1.10 * m1,
                         "detail": {"geometric_mean_ratio": g1, "median_S6": m6, "median_R1": m1,
                                    "wins": int(np.sum(A[s6] < A[r1])), "n": len(cases)}}
    lim = 1.5 * np.maximum(A[r1], A[r2]) + 0.05
    bad = [c for c, a, l in zip(cases, A[s6], lim) if a > l]
    out["AC4_worst_case"] = {"pass": not bad, "detail": {"violations": bad,
                                                         "max_ratio_to_worse_baseline":
                                                             float(np.max(A[s6] / np.maximum(A[r1], A[r2])))}}
    h = {m: float(np.median([by[c][m]["heading_rmse_deg"] for c in cases])) for m in (s6, r2)}
    out["AC5_heading"] = {"pass": h[s6] <= 1.25 * h[r2] + 0.005, "detail": h}
    nees = {m: [by[c][m]["nees_position_per_dof"] for c in cases if by[c][m]["nees_position_per_dof"] is not None]
            for m in (s6, r1)}
    big = {m: sum(x > 10 for x in nees[m]) for m in nees}
    med = float(np.median(nees[s6])) if nees[s6] else float("inf")
    out["AC6_consistency"] = {"pass": med <= 3.0 and big[s6] <= max(big[r1], 0.1 * len(cases)),
                              "detail": {"median_S6": med, "over_10": big}}
    sd = {}
    for m in (s6, r2):
        v = [x for c in cases for x in (by[c][m].get("static_drift_rates_m_s") or [])]
        sd[m] = float(np.median(v)) if v else None
    out["AC7_static_drift"] = {"pass": sd[s6] is not None and sd[s6] <= 1.25 * sd[r2] + 0.001,
                               "detail": {"median_m_s": sd,
                                          "intervals": sum(len(by[c][s6].get("static_drift_rates_m_s") or [])
                                                           for c in cases)}}
    slip = [c for c in cases if "slip" in (by[c][s6].get("tags") or [])]
    if slip:
        ms = float(np.median([by[c][s6]["ate_horizontal_m"] for c in slip]))
        m1s = float(np.median([by[c][r1]["ate_horizontal_m"] for c in slip]))
        out["AC8_slip"] = {"pass": ms <= 1.10 * m1s, "detail": {"n": len(slip), "median_S6": ms, "median_R1": m1s}}
    else:
        out["AC8_slip"] = {"pass": False, "detail": "no slip-tagged validation trajectory"}
    lat = {r["method"]: r for r in latency}
    out["AC9_latency"] = {"pass": lat[s6]["mean_us"] <= 1.5 * lat[r2]["mean_us"] and lat[s6]["p99_us"] <= 1000.0,
                          "detail": {m: {"mean_us": lat[m]["mean_us"], "p99_us": lat[m]["p99_us"]} for m in (s6, r2)}}
    ok, det = True, {}
    for case, methods in faults.items():
        a6, a2 = methods[s6], methods[r2]
        good = a6.get("finished", False) and a6.get("finite", False) and \
            a6["ate_horizontal_m"] <= 1.5 * a2["ate_horizontal_m"] + 0.05
        ok &= bool(good)
        det[case] = {"S6": a6.get("ate_horizontal_m"), "R2": a2.get("ate_horizontal_m"), "pass": bool(good)}
    out["AC10_faults"] = {"pass": ok and bool(faults), "detail": det}
    return out
