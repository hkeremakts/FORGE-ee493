"""report.md of the S2 evaluation, generated from summary.json content (no number is typed by hand)."""


def _f(x, nd=3):
    if x is None:
        return "-"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, int):
        return str(x)
    try:
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    if v != v:
        return "-"
    if v != 0 and (abs(v) >= 1e5 or abs(v) < 10 ** -nd):
        return f"{v:.{nd}g}"
    return f"{v:.{nd}f}"


def _table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(_f(c) if not isinstance(c, str) else c for c in r) + " |" for r in rows]
    return "\n".join(out)


def write_report(path, s):
    L = []
    a = L.append
    a("# Stage S2 - ZUPT/ZARU error-state INS: evaluation report")
    a("")
    a(f"Generated {s['created_utc']} by `python -m algorithms.zupt_zaru_ins evaluate` (analysis/aided_evaluation). "
      f"Configuration `{s['config']['config_id']}` {s['config']['config_version']} (status "
      f"`{s['config']['status']}`), calibration profile `{s['profile']}`, partition version "
      f"{s['partition']['version']}. Checksums: analysis_manifest.json.")
    a("")
    a("Evidence classes: " + "; ".join(f"**{k}**: {v}" for k, v in s["evidence_classes"].items()) + ".")
    a("")
    a("No result here is a dynamic position accuracy: the recordings are static or hand rotations without position "
      "truth. Synthetic results are simulation. The benchmark is a PC measurement, not a Raspberry Pi one.")
    st = s.get("static") or {}
    if st:
        a("")
        a("## IMUSTATICV1 (regression dataset, at rest; truth p = 0, v = 0)")
        a("")
        a("IMUSTATICV1 was already used during S1 and is not unseen validation. 30 s startup window, then "
          f"{_f(st['baseline']['duration_s'], 2)} s evaluated. All modes read the identical calibrated stream.")
        a("")
        rows = []
        for m, d in st.items():
            u = (d.get("updates") or {}).get("updates", {})
            resets = (d.get("aiding_counts") or {}).get("hard_resets", 0)
            zupt = (f"{(u.get('zupt') or {}).get('accepted', 0)}/{(u.get('zupt') or {}).get('attempted', 0)}"
                    if not resets else f"{resets} hard resets (no Kalman update)")
            rows.append([m, d["final_horizontal_drift_m"], d["final_vertical_drift_m"], d["position_rmse_3d_m"],
                         d["final_speed_m_s"], d["yaw_relative_final_deg"], d["orientation_change_final_deg"],
                         d["detector"]["stationary_fraction"], zupt,
                         (u.get("zupt") or {}).get("mean_nis"),
                         f"{(u.get('zaru') or {}).get('accepted', 0)}/{(u.get('zaru') or {}).get('attempted', 0)}",
                         (u.get("zaru") or {}).get("mean_nis")])
        a(_table(["mode", "final horiz. (m)", "final vert. (m)", "RMSE 3D (m)", "final speed (m/s)", "yaw (deg)",
                  "3D att. change (deg)", "stationary frac.", "ZUPT acc./att.", "ZUPT mean NIS", "ZARU acc./att.",
                  "ZARU mean NIS"], rows))
        a("")
        a("Horizontal position error at the checkpoints (m):")
        a("")
        cps = [c["t_s"] for c in st["baseline"]["checkpoints"]]
        rows = [[m] + [c["horizontal_m"] for c in d["checkpoints"]] for m, d in st.items()]
        a(_table(["mode"] + [f"{t:.0f} s" if t < cps[-1] else f"{t:.2f} s (end)" for t in cps], rows))
        a("")
        a("Improvement against the baseline (percent; 100 = error removed, negative = worse):")
        a("")
        keys = list(st["combined"]["improvement_vs_baseline_pct"])
        rows = [[m] + [d["improvement_vs_baseline_pct"][k] for k in keys] for m, d in st.items() if m != "baseline"]
        a(_table(["mode"] + keys, rows))
        rep = st["baseline"].get("s1_reproduction", {})
        a("")
        a(f"Baseline mode against the published S1 profile-B result: identical within 1e-9 relative = "
          f"**{_f(rep.get('identical_within_1e-9_relative'))}** (final position difference "
          f"{_f((rep.get('final_position_m') or {}).get('max_abs_difference'))} m).")
        c = st["combined"]
        a("")
        a(f"Combined mode final bias estimates: gyro {', '.join(_f(x, 5) for x in c['final_bias_estimates']['gyro_deg_s'])}"
          f" deg/s; accelerometer {', '.join(_f(x, 4) for x in c['final_bias_estimates']['accel_m_s2'])} m/s^2. "
          f"Final velocity {', '.join(_f(x, 4) for x in c['velocity_final_check']['final_velocity_m_s'])} m/s, "
          f"|v|/sigma {', '.join(_f(x, 2) for x in c['velocity_final_check']['normalized'] or [])}.")
        vc = c["velocity_final_check"]
        if vc.get("last_stationary_s") is not None:
            a(f"The detector left STATIONARY at {_f(vc['last_stationary_s'], 2)} s, before the end of the recording "
              f"(a disturbance in the last samples, see the detector table); the velocity at the last stationary "
              f"sample was {', '.join(_f(x, 4) for x in vc['velocity_at_last_stationary_sample_m_s'])} m/s.")
    det = s.get("detector_real") or []
    if det:
        a("")
        a("## Detector on the evaluation partition (measured recordings)")
        a("")
        a("Rest recordings: protocol label 'at rest' (recall = stationary fraction). Rotation recordings: the only "
          "reference is |w| > 5 deg/s from the same gyro (NOT independent truth), so no confusion matrix is claimed; "
          "the count of stationary samples while |w| > 5 deg/s must be 0.")
        a("")
        rows = [[r["tag"], r["group"], r.get("ready_samples", "-"),
                 ("startup rejected: " + r["startup_rejected"].replace(";", ", ")) if r.get("startup_rejected")
                 else _f(r.get("stationary_fraction")), r.get("entries", "-"),
                 r.get("exits", "-"), r.get("stationary_while_reference_moving", "-"), r.get("exit_reasons") or "-"]
                for r in det if r.get("available")]
        a(_table(["tag", "group", "ready samples", "stationary fraction", "entries", "exits",
                  "stationary while |w|>5 deg/s", "exit reasons"], rows))
    rot = s.get("rotation_recordings") or []
    if rot:
        a("")
        a("## Rotation recordings (baseline vs combined)")
        a("")
        nav = [r for r in rot if r.get("vertical_rotation_deg") is not None]
        tags = sorted({r["tag"] for r in rot if r.get("available")})
        failed = sorted({r["tag"] for r in rot if r.get("available") and not r.get("initialized")})
        a(f"{len(tags)} recordings, {len(failed)} fail the startup window (no navigation): {', '.join(failed)}.")
        a("")
        rows = [[r["tag"], r["partition_role"], r["mode"], r["reference_deg"], r["vertical_rotation_error_deg"],
                 r["final_horizontal_m"], r["final_speed_m_s"], r["stationary_fraction"],
                 f"{r['zupt_accepted']}/{r['zupt_accepted'] + r['zupt_rejected']}", r["zupt_recoveries"]] for r in nav]
        a(_table(["tag", "partition", "mode", "ref (deg)", "rot. error (deg)", "final horiz. (m)", "final speed",
                  "stationary frac.", "ZUPT acc./att.", "recoveries"], rows))
    syn = s.get("synthetic") or []
    if syn:
        a("")
        a("## Synthetic scenarios (simulation)")
        a("")
        rows = []
        for r in syn:
            d = r["detector"]["combined"]
            rows.append([f"{r['number']} {r['name']}", d["TP"], d["TN"], d["FP"], d["FN"], d.get("precision"),
                         d.get("recall"), d.get("f1"), d["false_stationary_duration_s"],
                         d["entry_latency"]["mean_s"], d["exit_latency"]["mean_s"]])
        a("Runtime detector (combined tests) against the labels:")
        a("")
        a(_table(["scenario", "TP", "TN", "FP", "FN", "precision", "recall", "F1", "false stat. (s)",
                  "entry lat. (s)", "exit lat. (s)"], rows))
        a("")
        a("Final horizontal position error (m) per mode (oracle = offline upper bound, ablations labelled):")
        a("")
        modes = ["baseline", "zupt", "zaru", "combined", "oracle_combined"]
        rows = [[f"{r['number']} {r['name']}"] + [r["navigation"].get(m, {}).get("final_horizontal_error_m")
                                                  for m in modes] for r in syn]
        a(_table(["scenario"] + modes, rows))
        a("")
        a("Findings (automatic checks; see synthetic_findings.csv):")
        a("")
        for r in syn:
            for f in r["findings"]:
                a(f"- {r['number']} {r['name']}: {f['kind']} - {f['detail']}")
    cons = s.get("consistency")
    if cons:
        mc = cons["monte_carlo"]["variants"]
        a("")
        a("## Consistency (simulation)")
        a("")
        a(cons["monte_carlo"]["design"])
        a("")
        rows = []
        for v, d in mc.items():
            for b, x in d["blocks"].items():
                rows.append([v, b, x["dof"], x["anees"], x["anees_over_dof"], f"{_f(x['bounds_99'][0])}-"
                             f"{_f(x['bounds_99'][1])}", x["fraction_of_epochs_inside"], x["fraction_above"]])
        a(_table(["detector", "block", "dof", "ANEES", "ANEES/dof", "99 % bounds", "epochs inside", "epochs above"],
                 rows))
        a("")
        for v, d in mc.items():
            for k in ("zupt_nis", "zaru_nis"):
                if k in d:
                    a(f"- {v} {k}: mean {_f(d[k]['mean'])}, median {_f(d[k]['median'])} (consistent: mean 3, median "
                      f"2.37), fraction above chi2(3) 99 %: {_f(d[k]['fraction_above_chi2_99'])}")
        rt = mc.get("runtime_detector") or {}
        if rt.get("per_run"):
            miss = rt["runs_with_most_stops_missed"]
            a("")
            a(f"Runtime detector, per run (the mean NEES above is an average over runs, so a few runs can dominate "
              f"it): {miss['count']} of {rt['runs']} runs detected fewer than half of the stops (runs "
              f"{', '.join(str(r) for r in miss['runs']) or '-'}); the largest final error / sigma among the other runs "
              f"is {_f(miss['max_final_error_over_sigma_others'], 2)}. The drawn vertical accelerometer bias is listed "
              "because the detector's norm test compares |f| with g: a vertical bias above its threshold "
              "(accel_norm_deviation) hides every stop.")
            a("")
            rows = [[d["run"], d["drawn_accel_bias_vertical_m_s2"], d["stops_detected_fraction"],
                     d["false_stationary_s"], f"{d['zupt_accepted']}/{d['zupt_gated']}/{d['zupt_recovered']}",
                     d["final_horizontal_error_m"], d["final_sigma_horizontal_m"], d["final_error_over_sigma"]]
                    for d in rt["per_run"]]
            a(_table(["run", "drawn ba_z (m/s^2)", "stops detected", "false stat. (s)", "ZUPT acc./gated/recovered",
                      "final horiz. err. (m)", "sigma horiz. (m)", "err/sigma"], rows))
        a("")
        a("Update-rate ablation (oracle detector):")
        a("")
        rows = [[sc, n, v["zupt_updates"], v["final_horizontal_error_m"], v["mean_velocity_nees"], v["mean_zupt_nis"],
                 v["final_sigma_v_m_s"]] for sc, d in cons["rate_ablation"]["results"].items() for n, v in d.items()]
        a(_table(["scenario", "variant", "ZUPTs", "final horiz. (m)", "mean vel. NEES", "mean ZUPT NIS",
                  "final sigma v (m/s)"], rows))
        a("")
        a("Unobservable states during 300 s at rest (scenario 01, runtime detector):")
        a("")
        rows = [[m, ", ".join(_f(x) for x in d["sigma_horizontal_position_m"]), ", ".join(_f(x) for x in d["sigma_yaw_deg"]),
                 ", ".join(_f(x, 4) for x in d["sigma_gyro_bias_z_deg_s"]), d["horizontal_position_sigma_nondecreasing_1s"],
                 d["actual_final_horizontal_error_m"], d["actual_final_yaw_error_deg"]]
                for m, d in cons["unobservable_states"].items()]
        times = ", ".join(_f(t, 0) for t in next(iter(cons["unobservable_states"].values()))["times_s"])
        a(_table([f"mode (at t = {times} s)", "sigma horiz. (m)", "sigma yaw (deg)", "sigma bg_z (deg/s)",
                  "sigma_p non-decreasing", "final horiz. error (m)", "final yaw error (deg)"], rows))
    obs = s.get("observability")
    if obs:
        a("")
        a("## Observability (numerical)")
        a("")
        a(_table(["case", "rank", "expected", "theory spans the null space"],
                 [[k, v["rank"], v["expected"], v["theory_spans_null_space"]] for k, v in obs.items()]))
    sens = s.get("sensitivity") or []
    if sens:
        a("")
        a("## Detector sensitivity (one design value at a time)")
        a("")
        rows = [[r["setting"], r["synthetic_f1"], r["synthetic_false_stationary_s"],
                 r["synthetic_mean_exit_latency_s"], r["real_rest_mean_stationary_fraction"],
                 r["real_rest_min_stationary_fraction"], r["real_motion_stationary_while_rate_above_5deg_s"],
                 r.get("nav_05_final_horizontal_error_m"), r.get("nav_16_final_horizontal_error_m"),
                 r.get("nav_17b_final_horizontal_error_m")] for r in sens]
        a(_table(["setting", "F1 (syn.)", "false stat. (s)", "exit lat. (s)", "rest frac. mean", "rest frac. min",
                  "stat. while |w|>5", "nav 05 (m)", "nav 16 (m)", "nav 17b (m)"], rows))
    th = s.get("thresholds")
    if th:
        a("")
        a("## Thresholds: configuration vs re-derivation (development partition)")
        a("")
        a(_table(["statistic", "derived (SI)", "config (SI)", "relative difference"],
                 [[k, v["derived_si"], v["config_si"], v["config_minus_derived_rel"]]
                  for k, v in th["config_comparison"].items()]))
    b = s.get("benchmark")
    if b:
        a("")
        a("## Benchmark (this PC only)")
        a("")
        rows = [[f"component {k}", v["samples"], v["mean_us"], v["median_us"], v["p95_us"], v["p99_us"], v["max_us"]]
                for k, v in b["components"].items() if v]
        rows += [[f"pipeline {k}", v["timing"]["navigation_samples"]["samples"],
                  v["timing"]["navigation_samples"]["mean_us"], v["timing"]["navigation_samples"]["median_us"],
                  v["timing"]["navigation_samples"]["p95_us"], v["timing"]["navigation_samples"]["p99_us"],
                  v["timing"]["navigation_samples"]["max_us"]] for k, v in b["pipelines"].items()
                 if v["timing"]["navigation_samples"]]
        a(_table(["part", "calls", "mean (us)", "median", "p95", "p99", "max"], rows))
        a("")
        a("Peak Python allocation (tracemalloc): " + ", ".join(
            f"{k} {_f(v['memory']['tracemalloc_peak_kib'], 1)} KiB" for k, v in b["pipelines"].items()) + ". "
          + b["note"])
    lr = s.get("long_recording") or {}
    a("")
    a("## Long recording (ALLAN 5 h)")
    a("")
    if "combined" in lr:
        d = lr["combined"]
        det_l = d["detector"]
        a(f"{lr['role']}. Combined mode, {_f(d['duration_s'] / 3600, 2)} h: final horizontal "
          f"{_f(d['final_horizontal_drift_m'])} m, vertical {_f(d['final_vertical_drift_m'])} m, yaw "
          f"{_f(d['yaw_relative_final_deg'])} deg, stationary fraction {_f(det_l['stationary_fraction'])} "
          f"({det_l['entries']} entries, first at {_f(det_l['first_stationary_s'], 2)} s). Updates: "
          + ", ".join(f"{k} {v}" for k, v in sorted((d.get("update_results") or {}).items())) + ". "
          + ("Sampling: " + d["metrics_sampling"] + "." if d.get("metrics_sampling") else ""))
        a("")
        rows = [[c["t_s"], c["horizontal_m"], c["vertical_m"], c["yaw_relative_deg"], c.get("sigma_yaw_deg"),
                 c["orientation_change_deg"]] for c in d["checkpoints"]]
        a(_table(["t (s)", "horiz. (m)", "vert. (m)", "yaw (deg)", "sigma yaw (deg)", "3D att. change (deg)"], rows))
    else:
        a(str(lr.get("not_run", "not available")))
    a("")
    a("## Figures")
    a("")
    for f in s.get("figures", []):
        a(f"- figures/{f}")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
