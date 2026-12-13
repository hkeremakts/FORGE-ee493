"""Figures, CSV tables and report.md of the stage S3 evaluation (matplotlib, Agg).

Colours: the validated reference palette of the S1/S2 figures (analysis.aided_evaluation.figures), fixed per entity:
NHC + ZUPT + ZARU = blue, S2 ZUPT + ZARU = orange, S1 baseline = aqua, adaptive / secondary = violet. Palette checked
with the dataviz validator (light surface): all checks pass; orange and aqua are below 3:1 contrast, so every figure
has a legend and every number is in summary.json and the CSV tables (table view). One y-axis per panel; large
ranges on logarithmic axes.
"""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from analysis.aided_evaluation.figures import DPI, _legend_outside, _log_ticks  # noqa: E402
from analysis.navigation_evaluation.figures import style  # noqa: E402

BLUE, ORANGE, AQUA, VIOLET = "#257de0", "#f47230", "#00b894", "#6a4ce2"
MODE_STYLE = {"nhc_zupt_zaru": (BLUE, "NHC + ZUPT + ZARU (S3)"), "combined": (ORANGE, "ZUPT + ZARU (S2)"),
              "baseline": (AQUA, "baseline (S1, no update)")}


def _save(fig, folder, name, written):
    fig.savefig(Path(folder) / name, dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    written.append(name)


def figures(series, folder):
    style()
    written = []
    if "nees" in series:
        fig, ax = plt.subplots(figsize=(7.5, 3.2))
        for (case, (t, nees)), color in zip(series["nees"].items(), (ORANGE, BLUE)):
            ax.plot(t, np.maximum(nees, 1e-6), color=color, lw=2, label=case.replace("_", " "))
        ax.axhline(11.345, color="#888888", lw=1, ls="--", label="chi-square 3 dof, 99 %")
        ax.set_yscale("log")
        _log_ticks(ax.yaxis)
        ax.set_xlabel("navigation time (s)")
        ax.set_ylabel("velocity NEES (3 dof)")
        ax.set_title("S3.1 NEES spike: bias step after alignment vs bias present during alignment")
        _legend_outside(ax)
        _save(fig, folder, "nees_diagnosis.png", written)
    sc = series.get("scenarios", {})
    keys = [k for k in ("C2", "V2") if (k, "nhc_zupt_zaru") in sc]
    if keys:
        fig, axes = plt.subplots(len(keys), 1, figsize=(7.5, 2.8 * len(keys)), squeeze=False)
        for ax, key in zip(axes[:, 0], keys):
            for mode in ("baseline", "combined", "nhc_zupt_zaru"):
                if (key, mode) in sc:
                    t, lat, _ = sc[(key, mode)]
                    color, label = MODE_STYLE[mode]
                    ax.plot(t, np.abs(lat), color=color, lw=2, label=label)
            ax.set_yscale("log")
            _log_ticks(ax.yaxis)
            ax.set_ylabel("|lateral v error| (m/s)")
            ax.set_title(f"scenario {key}")
            _legend_outside(ax)
        axes[-1, 0].set_xlabel("navigation time (s)")
        _save(fig, folder, "scenario_lateral_velocity_error.png", written)
    mc = series.get("mc", {})
    if ("nhc_zupt_zaru", "oracle_detector") in mc:
        fig, axes = plt.subplots(2, 1, figsize=(7.5, 5.0))
        for ax, block in zip(axes, ("velocity", "full")):
            dof = 3 if block == "velocity" else 15
            for (name, var), color in ((("nhc_zupt_zaru", "oracle_detector"), BLUE),
                                       (("nhc_zupt_zaru", "runtime_detector"), ORANGE),
                                       (("nhc_zupt_zaru_adaptive", "oracle_detector"), VIOLET)):
                if (name, var) in mc:
                    s = mc[(name, var)]
                    ax.plot(s["t"], s[f"nees_{block}"] / dof, color=color, lw=2,
                            label=f"{name.replace('_', ' ')}, {var.replace('_', ' ')}")
            ax.axhline(1.0, color="#888888", lw=1, ls="--", label="consistent (ANEES / dof = 1)")
            ax.set_yscale("log")
            _log_ticks(ax.yaxis)
            ax.set_ylabel(f"ANEES / dof ({block})")
            _legend_outside(ax)
        axes[-1].set_xlabel("navigation time (s)")
        axes[0].set_title("Monte Carlo consistency (S2 seeds)")
        _save(fig, folder, "monte_carlo_anees.png", written)
    return written


def _rows_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def _f(x, d=3):
    if x is None:
        return "-"
    if isinstance(x, float):
        return f"{x:.{d}g}" if abs(x) < 1e-3 and x != 0 else f"{x:.{d}f}"
    return str(x)


def write(summary, out, figs):
    out = Path(out)
    P = summary["parts"]
    L = ["# Stage S3 evaluation: NHC-aided error-state INS", "",
         f"Generated {summary['created_utc']} by `python -m algorithms.nhc_ins evaluate` "
         f"(parts run now: {', '.join(summary['parts_run_now'])}). Configuration "
         f"`{summary['config']['source']}` (sha256 {str(summary['config']['sha256'])[:10]}...), mode "
         f"`{summary['config']['mode']}`. Every number is in `summary.json`; tables in the CSV files.", "",
         "Evidence classes: **simulation** (synthetic truth, the filter's own noise model), **measured** (real "
         "recordings, no motion ground truth), **PC only** (benchmark). No result here validates dynamic accuracy on "
         "the robot or Raspberry Pi performance.", ""]
    if "nees_diagnosis" in P:
        d = P["nees_diagnosis"]
        L += ["## 1. Early velocity-NEES spike (simulation)", "",
              "| case | max velocity NEES | at (s) | NEES at 2 s | mean 0-5 s |", "|---|---|---|---|---|"]
        for k, v in d.items():
            if isinstance(v, dict):
                L.append(f"| {k} | {_f(v['velocity_nees_max'], 1)} | {_f(v['t_of_max_s'], 1)} | "
                         f"{_f(v['velocity_nees_at_2s'], 1)} | {_f(v['velocity_nees_mean_0_5s'], 2)} |")
        L += ["", f"**Cause.** {d['cause']}", "", f"**Fix.** {d['fix']}", ""]
    if "tuning" in P:
        t = P["tuning"]
        L += ["## 2. NHC covariance and validity thresholds (simulation, development seeds)", "", t["design"], "",
              "| candidate | gmean RMSE ratio vs S2 | worst ratio | gmean lateral-v ratio | gated |",
              "|---|---|---|---|---|"]
        for stage in ("stage0_zupt_policy", "stage0b_guard_release", "stage1_covariance", "stage2_validity",
                      "stage3_holdoff"):
            for k, v in t.get(stage, {}).items():
                L.append(f"| {k} | {_f(v['gmean_horizontal_rmse_ratio'])} | {_f(v['worst_horizontal_rmse_ratio'])} "
                         f"| {_f(v['gmean_lateral_velocity_rmse_ratio'])} | {v['nhc_gated']} |")
        L += ["", f"Chosen: `{json.dumps(t['chosen'])}`; YAML: `{json.dumps(t['config_in_yaml'])}`; match: "
              f"**{t['yaml_matches_choice']}**.", "", f"Limitation: {t['limitation']}", ""]
        rel = {k: v.get("real_development_max_final_speed_m_s") for k, v in t.get("stage0b_guard_release", {}).items()}
        if rel:
            L += ["Stage 0b, real development rotation recordings, max final speed at rest (m/s): " +
                  ", ".join(f"{k} {_f(v)}" for k, v in rel.items()) + ".", ""]
        _rows_csv(out / "tuning.csv", ["stage", "candidate", "gmean_ratio", "worst_ratio", "gmean_lateral_ratio",
                                       "gated", "real_dev_max_final_speed_m_s"],
                  [[s, k, v["gmean_horizontal_rmse_ratio"], v["worst_horizontal_rmse_ratio"],
                    v["gmean_lateral_velocity_rmse_ratio"], v["nhc_gated"],
                    v.get("real_development_max_final_speed_m_s", "")]
                   for s in ("stage0_zupt_policy", "stage0b_guard_release", "stage1_covariance", "stage2_validity",
                      "stage3_holdoff") for k, v in t.get(s, {}).items()])
    if "detector" in P:
        d = P["detector"]
        L += ["## 3. Stationary-detector refinements (simulation)", "", d["decision_rule"] + ".", "",
              "| seeds | variant | mean F1 | gmean RMSE ratio vs S2 | worst ratio | false stationary (s) | "
              "drift-rest exits |", "|---|---|---|---|---|---|---|"]
        for seeds in ("development", "evaluation"):
            for k, v in d[seeds]["summary"].items():
                L.append(f"| {seeds} | {k} | {_f(v['mean_f1'])} | {_f(v['gmean_horizontal_rmse_ratio_vs_s2'])} | "
                         f"{_f(v['worst_horizontal_rmse_ratio_vs_s2'])} | {_f(v['false_stationary_s_total'], 1)} | "
                         f"{v['drift_rest_exits']} |")
        L += ["", f"Adopt refined detector for the NHC configuration: **{d['adopt_refined']}**. NHC configuration "
              f"detector: `{json.dumps(d['nhc_config_detector'])}`. {d['s2_configuration_unchanged']}.", ""]
        rows = [[seeds, sc, k, v["f1"], v["recall"], v["false_stationary_s"], v["exits"],
                 v["final_horizontal_error_m"], v["horizontal_rmse_m"]]
                for seeds in ("development", "evaluation") for sc, per in d[seeds]["per_scenario"].items()
                for k, v in per.items()]
        _rows_csv(out / "detector_refinements.csv", ["seeds", "scenario", "variant", "f1", "recall",
                                                     "false_stationary_s", "exits", "final_horizontal_error_m",
                                                     "horizontal_rmse_m"], rows)
    if "recovery" in P:
        r = P["recovery"]
        L += ["## 4. Divergence recovery and constant-velocity ambiguity (simulation)", "",
              "| scenario | variant | final horizontal (m) | forward v RMSE (m/s) | false stationary (s) | "
              "recoveries | speed-guard skips |", "|---|---|---|---|---|---|---|"]
        for sc, per in r["per_scenario"].items():
            for k, v in per.items():
                L.append(f"| {sc} | {k} | {_f(v['final_horizontal_error_m'])} | {_f(v['forward_velocity_rmse_m_s'])} "
                         f"| {_f(v['false_stationary_s'], 1)} | {v['zupt_recoveries']} | "
                         f"{v.get('zupt_speed_guard_skips', 0)} |")
        L += ["", r["interpretation"], "", "Decision: " + r["decision"] + ".", ""]
    if "scenarios" in P:
        s = P["scenarios"]
        L += ["## 5. Vehicle scenarios and ablations (simulation, evaluation seeds)", ""]
        for key, sc in s["per_scenario"].items():
            L.append(f"- **{key} {sc['name']}** ({sc['category']}): {sc['description']} Expected: "
                     f"{sc['expectation']}")
        L += ["", "| scenario | run | horizontal RMSE (m) | final horizontal (m) | lateral v RMSE (m/s) | vertical v "
              "RMSE (m/s) | NHC accepted / gated | final yaw err (deg) |", "|---|---|---|---|---|---|---|---|"]
        rows = []
        for key, sc in s["per_scenario"].items():
            for k, v in sc["runs"].items():
                L.append(f"| {key} | {k} | {_f(v['horizontal_rmse_m'])} | {_f(v['final_horizontal_error_m'])} | "
                         f"{_f(v['lateral_velocity_rmse_m_s'])} | {_f(v['vertical_velocity_rmse_m_s'])} | "
                         f"{v['nhc_accepted']} / {v['nhc_gated']} | {_f(v['final_yaw_error_deg'], 2)} |")
                rows.append([key, k, v["horizontal_rmse_m"], v["final_horizontal_error_m"],
                             v["lateral_velocity_rmse_m_s"], v["vertical_velocity_rmse_m_s"],
                             v["forward_velocity_rmse_m_s"], v["nhc_accepted"], v["nhc_gated"],
                             json.dumps(v["nhc_skipped"]), v["final_yaw_error_deg"], v["psd_violations"]])
        _rows_csv(out / "scenarios.csv", ["scenario", "run", "horizontal_rmse_m", "final_horizontal_error_m",
                                          "lateral_velocity_rmse_m_s", "vertical_velocity_rmse_m_s",
                                          "forward_velocity_rmse_m_s", "nhc_accepted", "nhc_gated", "nhc_skipped",
                                          "final_yaw_error_deg", "psd_violations"], rows)
        L += ["", f"Covariance PSD violations over every run: **{s['psd_violations_total']}**.", ""]
    if "monte_carlo" in P:
        m = P["monte_carlo"]
        L += [f"## 6. Monte Carlo consistency (simulation, {m['runs']} runs, S2 seeds {m['seed_base']})", "",
              "ANEES / dof per block (1 = consistent).", "",
              "| configuration | detector | position | velocity | attitude | gyro bias | accel bias | full | "
              "velocity 1-5 s | NHC NIS mean (dof) |", "|---|---|---|---|---|---|---|---|---|---|"]
        for name, variants in m["results"].items():
            for var, r in variants.items():
                b = r["blocks"]
                nis = r.get("nhc_nis") or {}
                L.append(f"| {name} | {var} | " + " | ".join(_f(b[k]["anees_over_dof"]) for k in (
                    "position", "velocity", "attitude", "gyro_bias", "accel_bias", "full")) +
                    f" | {_f(r['early_window_1_5s_anees_over_dof']['velocity'])} | "
                    f"{_f(nis.get('mean'))} ({nis.get('dof', '-')}) |")
        if m.get("s2_reference_from_summary"):
            for var, r in m["s2_reference_from_summary"].items():
                b = r["blocks"]
                L.append(f"| S2 combined (stored) | {var} | " + " | ".join(_f(b[k]) for k in (
                    "position", "velocity", "attitude", "gyro_bias", "accel_bias", "full")) + " | - | - |")
        L += ["", m["note"], ""]
    if "observability" in P:
        o = P["observability"]
        L += ["## 7. Observability (theory, numerical)", "", o["method"], "",
              "| case | rank | fully unobservable | fully observable |", "|---|---|---|---|"]
        for k, v in o["cases"].items():
            L.append(f"| {k} | {v['rank']} | {', '.join(v['fully_unobservable']) or '-'} | "
                     f"{', '.join(v['fully_observable']) or '-'} |")
        L += ["", "Expectation: " + o["expectation"], ""]
    if "real_data" in P:
        r = P["real_data"]
        L += ["## 8. Real recordings (measured; no motion ground truth)", ""]
        if "IMUSTATICV1" in r:
            L += ["| IMUSTATICV1 (regression) | final horizontal (m) | final vertical (m) | 3-D RMSE (m) |",
                  "|---|---|---|---|"]
            for k, v in r["IMUSTATICV1"].items():
                L.append(f"| {k} | {_f(v['final_horizontal_drift_m'], 4)} | {_f(v['final_vertical_drift_m'], 4)} | "
                         f"{_f(v['position_rmse_3d_m'], 4)} |")
        if "s2_preservation" in r:
            L += ["", f"S2 numerical preservation (combined through the S3 pipeline vs the stored S2 summary): "
                  f"**{'identical' if r['s2_preservation']['identical'] else 'DIFFERENT'}**."]
        if "raw_integrity" in r:
            L += [f"Raw input unchanged by the replays: **{r['raw_integrity']['unchanged']}**."]
        rows = [x for x in r.get("rotation_recordings", []) if x.get("vertical_rotation_error_deg") is not None]
        if rows:
            L += ["", "| rotation recording | role | mode | rotation error (deg) | final horizontal (m) | "
                  "final vertical (m) |", "|---|---|---|---|---|---|"]
            for x in rows:
                L.append(f"| {x['tag']} | {x['partition_role']} | {x['mode']} | "
                         f"{_f(x['vertical_rotation_error_deg'], 2)} | {_f(x['final_horizontal_m'])} | "
                         f"{_f(x['final_vertical_m'])} |")
        L += ["", r["note"], ""]
    if "long" in P:
        L += ["## 9. Long recording (optional)", "", "```json", json.dumps(P["long"], indent=1)[:2000], "```", ""]
    if "benchmark" in P and P["benchmark"].get("pipelines"):
        b = P["benchmark"]
        L += ["## 10. Benchmark (PC only)", "", f"{b['platform'].get('processor', '')} "
              f"{b['platform'].get('python', '')}; {b['input']['samples']} samples of {b['input']['recording']}.", "",
              "| pipeline | mean (us) | p99 (us) | max (us) | CPU at 100 Hz |", "|---|---|---|---|---|"]
        for k, v in b["pipelines"].items():
            n = v["navigation"]
            L.append(f"| {k} | {n['mean_us']:.1f} | {n['p99_us']:.1f} | {n['max_us']:.1f} | "
                     f"{100 * n['cpu_fraction_at_100hz_from_mean']:.1f} % |")
        L += ["", b["note"], ""]
    if figs:
        L += ["## Figures", ""] + [f"![{f}](figures/{f})" for f in figs] + [""]
    path = out / "report.md"
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    return path
