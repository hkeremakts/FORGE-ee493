"""report.md of the S5 evaluation, written from summary.json (no recomputation)."""
import json
from pathlib import Path

LABEL = {"S1_strapdown": "S1 strapdown", "S2_zupt_zaru": "S2 ZUPT+ZARU", "S3_nhc": "S3 NHC only",
         "S3_nhc_zupt_zaru": "S3 NHC+ZUPT+ZARU", "S5_fixed": "S5 fixed cov.", "S5_learned": "S5 learned cov."}


def _f(x, d=3):
    if x is None:
        return "-"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, (int, float)):
        return f"{x:.{d}f}" if abs(x) < 1e4 else f"{x:.3g}"
    return str(x)


def _stat(agg, key, which="median", d=3):
    v = agg.get(key)
    return _f(v.get(which) if v else None, d)


def _table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def write(summary, out):
    out = Path(out)
    L = [f"# Stage S5 (AI-IMU) evaluation\n",
         f"Generated {summary.get('created')} by `python -m algorithms.ai_imu evaluate`"
         f"{' --quick (development check, NOT the S5 result)' if summary.get('quick') else ''}; data: summary.json, "
         f"runs.csv (one row per trajectory and method). Simulation results unless stated otherwise; no moving-robot "
         f"recording and no Raspberry Pi measurement exist.\n"]
    up, model = summary.get("upstream") or {}, summary.get("model") or {}
    L.append(f"Upstream: {up.get('url')} at {str(up.get('checked_out_commit'))[:12]} (pinned "
             f"{str(up.get('pinned_commit'))[:12]}, tree modified: {_f(up.get('tree_modified'))}), {up.get('license')}.")
    if model.get("available"):
        tr = model.get("training") or {}
        L.append(f"Learned model: `{model.get('path')}` ({model.get('model_id')}, weights SHA-256 "
                 f"{str(model.get('weights_sha256'))[:16]}...), dataset {tr.get('dataset_id')}, best epoch "
                 f"{tr.get('best_epoch')} of {tr.get('epochs_run')} ({tr.get('stop')}); validation loss best "
                 f"{_f(tr.get('best_val_loss'), 4)}, untrained {_f(tr.get('epoch0_val_loss'), 4)}, fixed covariance "
                 f"{_f(tr.get('fixed_covariance_val_loss'), 4)}.\n")
    else:
        L.append("Learned model: not available; S5_learned not evaluated.\n")

    syn = summary.get("synthetic")
    if syn:
        agg, methods = syn["aggregate"], [m for m in summary["methods"]]
        L.append(f"## Held-out synthetic trajectories ({len(syn['trajectories'])})\n")
        L.append("Identical raw streams for every method: the 12 TEST trajectories of the synthetic family "
                 "(never used for training or model selection) and the S3 vehicle scenarios C1-C3, V1-V4. ATE = RMSE "
                 "of the position error over all epochs (no re-alignment), RTE = mean relative translation error over "
                 "1/2/4 m path windows, NEES every 1 s (ideal mean/dof = 1; 95 % interval fraction ideal 0.95).\n")
        rows = []
        for m in methods:
            a = agg["all"].get(m) or {}
            rows.append([LABEL[m], a.get("n"), _stat(a, "ate_rmse_horizontal_m"), _stat(a, "ate_rmse_horizontal_m",
                         "mean"), _stat(a, "final_horizontal_m"), _stat(a, "max_horizontal_m"),
                         _stat(a, "rte_mean_pct", d=1), _stat(a, "heading_rmse_deg", d=2),
                         _stat(a, "velocity_rmse_m_s"), _stat(a, "nees_position_mean_per_dof", d=2),
                         _stat(a, "nees_position_inside_95_fraction", d=2), a.get("covariance_failures")])
        L.append(_table(["method", "runs", "ATE horiz. median (m)", "ATE horiz. mean (m)", "final horiz. median (m)",
                         "max horiz. median (m)", "RTE median (%)", "heading RMS median (deg)",
                         "vel. RMS median (m/s)", "NEES pos./dof median", "NEES pos. in 95 %", "cov. failures"], rows))
        L.append("\n### Horizontal ATE by condition (median, m)\n")
        groups = agg.get("groups", {})
        rows = [[g + f" ({(next(iter(groups[g].values())) or {}).get('n')})"] +
                [_stat(groups[g].get(m) or {}, "ate_rmse_horizontal_m") for m in methods] for g in groups]
        L.append(_table(["condition (trajectories)"] + [LABEL[m] for m in methods], rows))
        L.append("\n### Paired comparison (horizontal ATE, same trajectories)\n")
        rows = [[k.replace("_vs_", " vs "), v["trajectories"], v["a_better"], _f(v["median_ratio_a_over_b"]),
                 _f(v["geometric_mean_ratio"])] for k, v in agg.get("paired_ate_horizontal", {}).items()]
        L.append(_table(["pair (a vs b)", "trajectories", "a better", "median ratio a/b", "geometric mean a/b"], rows))
        L.append("\n### Per trajectory (horizontal ATE, m)\n")
        by = {}
        for r in syn["rows"]:
            by.setdefault(r["trajectory"], {})[r["method"]] = r
        rows = []
        for t, d in sorted(by.items()):
            any_r = next(iter(d.values()))
            rows.append([t, ",".join(any_r["tags"]), _f(any_r["path_length_m"], 1)] +
                        [_f((d.get(m) or {}).get("ate_rmse_horizontal_m")) for m in methods])
        L.append(_table(["trajectory", "tags", "path (m)"] + [LABEL[m] for m in methods], rows))

    cau = summary.get("causality")
    if cau:
        L.append("\n## Causal inference\n")
        L.append(f"{cau['trajectory']}: {cau['perturbation']} (sample index {cau['K_sample']}). Outputs before the "
                 f"perturbation must be bit-identical.\n")
        rows = [[LABEL[m], cau[m]["outputs_before_K"], _f(cau[m]["max_abs_diff_before_K"].get("p"), 3),
                 _f(cau[m]["max_abs_diff_before_K"].get("meas_var"), 3), _f(cau[m]["max_abs_diff_after_K"].get("p"), 3),
                 _f(cau[m]["causal"])] for m in ("S5_fixed", "S5_learned") if m in cau]
        L.append(_table(["method", "outputs before", "max |dp| before (m)", "max |d meas. var.| before",
                         "max |dp| after (m)", "causal"], rows))

    real = summary.get("real_data")
    if real:
        L.append("\n## Real MPU-6500 recordings (no dynamic ground truth)\n")
        L.append(real["note"] + "\n")
        st = real.get("IMUSTATICV1")
        if st:
            rows = [[LABEL[m], _f(v.get("final_horizontal_drift_m")), _f(v.get("final_vertical_drift_m")),
                     _f(v.get("final_speed_m_s")), v.get("status"),
                     _f((v.get("covariance") or {}).get("finite"))] for m, v in st.items()]
            L.append("Static 10 min recording IMUSTATICV1 (truth: at rest):\n")
            L.append(_table(["method", "final horiz. drift (m)", "final vert. drift (m)", "final speed (m/s)",
                             "status", "P finite"], rows))
            L.append(f"\nRaw file unchanged by the replay: {_f(real.get('raw_integrity_unchanged'))}.\n")
        rs = real.get("rotation_summary")
        if rs:
            rows = [[LABEL[m], v["recordings"], _f(v["rotation_error_abs_median_deg"], 2),
                     _f(v["rotation_error_abs_max_deg"], 2), _f(v["final_horizontal_median_m"]),
                     _f(v["final_horizontal_max_m"]), v["non_finite_covariance"]] for m, v in rs.items()]
            L.append("Hand-rotation recordings (reference: the vertical rotation angle only):\n")
            L.append(_table(["method", "recordings", "|rot. error| median (deg)", "|rot. error| max (deg)",
                             "final horiz. median (m)", "final horiz. max (m)", "non-finite P"], rows))

    comp = summary.get("compatibility")
    if comp:
        L.append("\n## Pretrained-model compatibility\n")
        L.append(f"- Source: {comp['pretrained_source']}")
        L.append(f"- Download: {comp['pretrained_download_2026_12_14']}")
        sc = comp.get("structural_check")
        if isinstance(sc, dict):
            L.append(f"- State-dict keys / shapes identical to upstream: {_f(sc['state_dict_keys_identical'])} / "
                     f"{_f(sc['state_dict_shapes_identical'])}; upstream state dict loads into the causal variant.")
            L.append(f"- numpy run-time network vs torch causal network: max relative difference "
                     f"{sc['numpy_runtime_vs_torch_causal_max_rel_diff']:.2e}.")
            L.append(f"- {sc['interpretation']} (max relative difference at that delay "
                     f"{sc['max_rel_diff_at_that_delay']:.2e}).")
        L.append(f"- {comp.get('semantic_compatibility')}")

    b = summary.get("benchmark")
    if b and b.get("pipelines"):
        L.append("\n## Run-time latency (PC)\n")
        pl = b["platform"]
        L.append(f"{pl.get('machine')} / {pl.get('system')} / Python {pl.get('python')}; {b['input']['samples']} "
                 f"samples of {b['input']['recording']}; {b['measured']}. Target {b['target_us_per_sample']} us per "
                 f"sample.\n")
        rows = [[LABEL[m], _f(v["mean_us"], 1), _f(v["median_us"], 1), _f(v["p99_us"], 1), _f(v["max_us"], 1)]
                for m, v in b["pipelines"].items()]
        L.append(_table(["pipeline", "mean (us)", "median (us)", "p99 (us)", "max (us)"], rows))
        rows = [[LABEL[m], k, _f(v["mean_us"], 1), _f(v["p99_us"], 1)] for m, c in b["components"].items()
                for k, v in c.items() if v]
        if rows:
            L.append("")
            L.append(_table(["pipeline", "component", "mean (us)", "p99 (us)"], rows))
        L.append(f"\n{b['note']}")
    t = summary.get("timing_s")
    if t:
        L.append("\nWall time per part (s): " + ", ".join(f"{k} {v:.0f}" for k, v in t.items()) + ".")
    (out / "report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return out / "report.md"


def refresh(out):
    out = Path(out)
    return write(json.loads((out / "summary.json").read_text(encoding="utf-8")), out)
