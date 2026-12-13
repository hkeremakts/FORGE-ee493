"""report.md of the baseline INS evaluation, generated from summary.json (no hand-edited numbers)."""
import math


def _f(x, digits=3, unit=""):
    if x is None:
        return "-"
    if isinstance(x, str):
        return x
    if x == 0:
        return f"0{unit}"
    a = abs(x)
    if a >= 1e5 or a < 1e-3:
        return f"{x:.{digits - 1}e}{unit}"
    return f"{x:.{digits}g}{unit}" if a < 10 ** digits else f"{x:.0f}{unit}"


def _v(vec, digits=3):
    return "(" + ", ".join(_f(x, digits) for x in vec) + ")"


def write_report(path, s):
    L = []
    add = L.append
    add("# Baseline strapdown INS (S1) - evaluation report")
    add("")
    add(f"Generated {s['created_utc']} by `python -m algorithms.baseline_ins evaluate` from `summary.json`. "
        "Every number below is computed; nothing is hand-edited.")
    add("")
    add("Evidence classes: synthetic scenarios = **simulation**; IMUSTATICV1 and rotation recordings = **measured "
        "hardware recordings replayed offline on the PC**; benchmark = **measured on this PC only** (the Raspberry Pi "
        "was not measured). The live runner is **implemented but not hardware-validated**.")
    add("")
    add("The INS is unaided: no ZUPT, ZARU, NHC or external correction is applied, and no drift limit is used as an "
        "acceptance criterion. Large drift of a stationary IMU is the expected behaviour of an unaided INS built on a "
        "consumer MEMS sensor; the purpose of these numbers is to quantify it as the reference for later stages.")
    add("")

    syn = s["synthetic"]
    add("## 1. Synthetic scenarios (simulation)")
    add("")
    add(f"{syn['passed']} passed, {syn['failed']} failed, {syn['skipped']} skipped (wall time "
        f"{syn['wall_time_s']:.1f} s). Full pipeline: raw samples inverting profile B plus a raw gyro offset that the "
        "30 s startup window must remove -> ImuCalibrator -> StrapdownNavigator. Tolerances are numerical "
        "tolerances of the integration scheme (see synthetic_suite.py).")
    add("")
    add("| # | scenario | result | max position error (m) | max velocity error (m/s) | max attitude error (deg) |")
    add("|---|---|---|---|---|---|")
    for r in syn["scenarios"]:
        m = r["metrics"]
        e = m.get("max_errors_100hz") or m.get("max_errors") or {}
        res = "PASS" if r["passed"] else ("SKIP" if r["skipped"] else "FAIL")
        add(f"| {r['number']} | {r['name']} | {res} | {_f(e.get('position_m'))} | {_f(e.get('velocity_m_s'))} | "
            f"{_f(e.get('attitude_deg'))} |")
    add("")
    add("Second-order convergence (error ratio 100 Hz / 200 Hz, expected 4):")
    add("")
    for r in syn["scenarios"]:
        ratios = [c for c in r["checks"] if c["name"].startswith("convergence ratio")]
        if ratios:
            add(f"- {r['name']}: " + "; ".join(f"{c['name'].split('ratio ')[1].split(' 100')[0]} {c['value']:.3f}"
                                               for c in ratios))
    for r in syn["scenarios"]:
        if r["name"] == "coning":
            m = r["metrics"]
            add(f"- coning: midpoint {m['midpoint_100hz']['attitude_deg']:.4f} deg, with the two-sample coning term "
                f"{m['midpoint_coning_100hz']['attitude_deg']:.4f} deg max attitude error at 100 Hz.")
        if r["name"] == "measurement_noise" and "mean_nees" in r["metrics"]:
            m = r["metrics"]
            add(f"- noise consistency: mean NEES {m['mean_nees']:.2f} over {m['runs']} Monte Carlo runs (6 dof, 99 % "
                f"interval {m['nees_bounds_99'][0]:.2f}-{m['nees_bounds_99'][1]:.2f}).")
    add("")

    st = s.get("static") or {}
    if st:
        add("## 2. IMUSTATICV1 (measured, sensor at rest, 600 s)")
        add("")
        add("First 30 s: startup window (gyro bias for B/C, leveling for all). Navigation starts at the window-closing "
            "sample and runs about 570 s. Truth: zero position and velocity, constant attitude (absolute attitude "
            "unknown, so attitude metrics are changes; yaw is relative).")
        add("")
        letters = list(st)
        add("| metric | " + " | ".join(f"{k}: {st[k]['profile_id']}" for k in letters) + " |")
        add("|---|" + "---|" * len(letters))

        def row(label, fn):
            add(f"| {label} | " + " | ".join(fn(st[k]) for k in letters) + " |")
        row("navigation status / epochs", lambda m: f"{m['navigation_status']} / {m['epochs']}")
        row("initial roll, pitch (deg)", lambda m: f"{m['initialization']['roll_deg']:.3f}, "
                                                   f"{m['initialization']['pitch_deg']:.3f}")
        row("final position x, y, z (m)", lambda m: _v(m["final_position_m"]))
        row("final 3D drift (m)", lambda m: _f(m["final_drift_3d_m"]))
        row("final horizontal drift (m)", lambda m: _f(m["final_horizontal_drift_m"]))
        row("final vertical drift (m)", lambda m: _f(m["final_vertical_drift_m"]))
        row("position RMSE 3D (m)", lambda m: _f(m["position_rmse_3d_m"]))
        row("position max 3D (m)", lambda m: _f(m["position_max_3d_m"]))
        row("final speed (m/s)", lambda m: _f(m["final_speed_m_s"]))
        row("velocity RMSE (m/s)", lambda m: _f(m["velocity_rmse_m_s"]))
        row("roll change final (deg)", lambda m: _f(m["roll_change_final_deg"]))
        row("pitch change final (deg)", lambda m: _f(m["pitch_change_final_deg"]))
        row("relative yaw final (deg)", lambda m: _f(m["yaw_relative_final_deg"]))
        row("3D orientation change final (deg)", lambda m: _f(m["orientation_change_final_deg"], 4))
        row("gravity residual at first epoch (m/s^2)",
            lambda m: _v(m["gravity_compensation_residual"]["first_epoch_m_s2"], 2))
        row("gravity residual mean, first 10 s (m/s^2)",
            lambda m: _v(m["gravity_compensation_residual"]["mean_first_10s_m_s2"], 2))
        row("predicted final sigma horizontal x, y (m)",
            lambda m: _v(m["final_sigma"]["position_m"][:2]) if "final_sigma" in m else "-")
        row("predicted final sigma roll, pitch, yaw (deg)",
            lambda m: _v(m["final_sigma"]["attitude_deg"]) if "final_sigma" in m else "-")
        row("drift: attitude-term share of horizontal",
            lambda m: f"{100 * m['drift_decomposition']['attitude_term_share_of_horizontal']:.1f} %")
        row("mean residual rate, body (deg/s)",
            lambda m: _v(m["drift_decomposition"]["mean_residual_rate_body_deg_s"], 2))
        add("")
        if "B" in st and "independent_attitude_check" in st["B"]:
            c = st["B"]["independent_attitude_check"]
            add(f"Independent check (profile B): navigator orientation change {c['navigator_final_deg']:.6f} deg, "
                f"independent numpy integration {c['independent_numpy_final_deg']:.6f} deg (max |difference| "
                f"{c['max_abs_difference_deg']:.2e} deg)"
                + (f"; calibration study published {c['calibration_study_published_final_deg']} deg"
                   if "calibration_study_published_final_deg" in c else "") + ".")
            add("")
        if "B" in st:
            add("Checkpoints, profile B:")
            add("")
            add("| t (s) | horizontal (m) | vertical (m) | speed (m/s) | roll chg (deg) | pitch chg (deg) | yaw rel (deg) | "
                "sigma_h (m) | horizontal error / sigma_h |")
            add("|---|---|---|---|---|---|---|---|---|")
            for cp in st["B"]["checkpoints"]:
                add(f"| {cp['t_s']:.1f} | {_f(cp['horizontal_m'])} | {_f(cp['vertical_m'])} | {_f(cp['speed_m_s'])} | "
                    f"{_f(cp['roll_change_deg'])} | {_f(cp['pitch_change_deg'])} | {_f(cp['yaw_relative_deg'])} | "
                    f"{_f(cp.get('sigma_horizontal_m'))} | {_f(cp.get('horizontal_error_over_sigma'))} |")
            add("")
            d = st["B"]["drift_decomposition"]
            add("Drift decomposition, profile B (diagnostic split of the measured run, not a fitted model): final "
                f"position from the attitude-change term {_v(d['final_position_attitude_term_m'])} m, from the "
                f"specific-force term {_v(d['final_position_specific_force_term_m'])} m; constant-bias first-order "
                f"estimate g b t^3/6 from the mean residual rate {_v(d['first_order_constant_bias_prediction_m'])} m; "
                f"initial gravity residual alone a0 t^2/2 {_v(d['initial_residual_only_prediction_m'])} m.")
            add("")

    rot = [r for r in s.get("rotation_recordings") or [] if r.get("available")]
    if rot:
        add("## 3. Rotation recordings (measured, hand rotations, offline replay)")
        add("")
        add("Only recordings whose first 30 s were stationary can be navigated: the others are rejected by the "
            "startup checks (listed with the reason). Rotation = accumulated rotation about the navigation z axis "
            "from the quaternion (valid with the sensor x axis up, where the ZYX yaw is singular), taken 1 s after "
            "the last sample above 5 deg/s (end of the hand rotation); 'after' is the further change until the end "
            "of the recording (slow handling and residual bias). The hand references have an unquantified "
            "execution uncertainty. 'study' is the calibration study's independent projected-rate angle of the same "
            "recording. Positions are pure drift (truth: back at the start within hand placement). Profile B has no "
            "gyro scale correction; profile C (experimental) has one.")
        add("")
        add("| recording | role | ref (deg) | study (deg) | profile | INS at motion end (deg) | error (deg) | error (%) | "
            "after (deg) | tilt change (deg) | horizontal (m) | status / startup |")
        add("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for r in rot:
            study = r.get("calibration_study_projected_deg")
            study = f"{study:+.2f}" if study is not None else "-"
            if r.get("initialized"):
                add(f"| {r['tag']} | {r['role']} | {r['reference_deg']:+.0f} | {study} | {r['profile_letter']} | "
                    f"{r['vertical_rotation_deg']:+.3f} | {r['vertical_rotation_error_deg']:+.3f} | "
                    f"{r['vertical_rotation_error_pct']:+.3f} | {r['rotation_after_motion_deg']:+.3f} | "
                    f"{r['tilt_change_final_deg']:.3f} | {_f(r['final_horizontal_m'])} | {r['status']} |")
            else:
                add(f"| {r['tag']} | {r['role']} | {r['reference_deg']:+.0f} | {study} | {r['profile_letter']} | - | - | "
                    f"- | - | - | - | startup rejected: {r['startup_reasons']} |")
        init = [r for r in rot if r.get("initialized")]
        if init:
            for letter in sorted({r["profile_letter"] for r in init}, key="BAC".index):
                e = [abs(r["vertical_rotation_error_pct"]) for r in init if r["profile_letter"] == letter]
                # The study's projected-rate angle has no gyro scale correction: comparable with profile B only.
                d = sorted(((abs(r["vertical_rotation_deg"] - r["calibration_study_projected_deg"]), r["tag"])
                            for r in init if letter == "B" and r["profile_letter"] == letter
                            and r.get("calibration_study_projected_deg") is not None), reverse=True)
                add("")
                add(f"Profile {letter}: {len(e)} recordings navigated; mean |error| vs hand reference "
                    f"{sum(e) / len(e):.2f} %, max {max(e):.2f} %"
                    + (f"; |INS - calibration study| median {sorted(x for x, _ in d)[len(d) // 2]:.3f} deg, max "
                       f"{d[0][0]:.3f} deg ({d[0][1]}; the study integrates over its own motion window, the INS "
                       f"rotation is about the navigation vertical)" if d else "")
                    + ".")
        add("")

    b = s.get("benchmark")
    if b:
        p = b["platform"]
        add("## 4. Processing time (measured on this PC only)")
        add("")
        add(f"Platform: {p['system']} {p['release']}, {p['machine']}, Python {p['python']}, numpy {p['numpy']} "
            f"(class: {p['class']}). Input: first {b['input']['samples']} samples of {b['input']['recording']}, "
            f"profile {b['input']['profile']}. {b['measured']}. **These numbers do not describe the Raspberry Pi.**")
        add("")
        add("| mode | samples | mean (us) | median (us) | p95 (us) | p99 (us) | max (us) | rate from mean (Hz) | "
            "peak Python memory (KiB) |")
        add("|---|---|---|---|---|---|---|---|---|")
        for mode, m in b["modes"].items():
            if "timing" not in m:
                add(f"| {mode} | skipped: {m.get('skipped')} | | | | | | | |")
                continue
            t = m["timing"]["navigation_samples"]
            add(f"| {mode} | {t['samples']} | {t['mean_us']:.1f} | {t['median_us']:.1f} | {t['p95_us']:.1f} | "
                f"{t['p99_us']:.1f} | {t['max_us']:.1f} | {t['achievable_rate_hz_from_mean']:.0f} | "
                f"{m['memory']['tracemalloc_peak_kib']:.1f} |")
        add("")
    long = s.get("long_recording") or {}
    add("## 5. Long recording")
    add("")
    if long.get("not_run"):
        add(f"The 5 h ALLAN recording was not replayed: {long['not_run']}.")
    elif long.get("available") is False:
        add("The 5 h ALLAN recording is not on this computer.")
    else:
        add(f"ALLAN, profile B, navigation only: final horizontal drift {_f(long['final_horizontal_drift_m'])} m, "
            f"orientation change {long['orientation_change_final_deg']:.3f} deg over {long['duration_s']:.0f} s.")
    add("")
    add("## 6. Figures")
    add("")
    for f in s.get("figures") or []:
        add(f"- `figures/{f}`")
    add("")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(L) + "\n")
