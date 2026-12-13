"""Markdown report of the S4.2 evaluation (results/rins_w/report.md), from summary.json only."""


def _f(x, d=3):
    if x is None:
        return "-"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, float):
        return f"{x:.{d}f}"
    return str(x)


def render(r):
    card, tr = r["model_card"], r["model_card"]["training"]
    L = ["# RINS-W S4.2: pilot detector training and S1-S4 comparison (SYNTHETIC ONLY)", "",
         f"Generated {r['created_utc']} by `python -m analysis.rins_w_evaluation evaluate` (record "
         f"`{card['training_record_id']}`). **{r['evidence']}.** Numbers below are simulation results; they say "
         "nothing about the robot until robot recordings with ground truth exist.", "",
         "## Training (pilot, CPU, bounded)", "",
         f"- Data: {card['trained_on']}.",
         "- Partitions (complete trajectories, disjoint seeds): " + "; ".join(
             f"{p} {d['trajectories']} trajectories / {d['hours']} h / stationary {d['stationary_fraction']}"
             for p, d in card["data"].items()) + ".",
         f"- Upstream IMUNet ({tr['parameters']} parameters, 6 inputs), VLoss pos_weight {tr['pos_weight']}, "
         f"{tr['epochs_run']} epochs x {tr['steps_per_epoch']} steps, best epoch {tr['best_epoch']} (val loss "
         f"{tr['best_val_loss']}), {tr['stopped']}, {tr['train_time_s']} s, torch {tr['torch']}.",
         f"- Weights sha256 `{card['weights_sha256']}` (not in Git).", "",
         "## Detectors on the held-out TEST trajectories (pooled, threshold 0.98 for the learned model)", "",
         "| detector | precision | recall | F1 | false-stop s | false-stop rate in motion | constant-velocity declared "
         "stationary | slow motion declared stationary | vibrating rest detected | missed stops / stops |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for k, v in r["heldout_test_detectors"].items():
        p, b = v["pooled"], v["false_stops"]
        L.append(f"| {k} | {_f(p['precision'])} | {_f(p['recall'])} | {_f(p['f1'])} | {_f(b['false_stop_s'], 1)} | "
                 f"{_f(p['false_stationary_rate_during_motion'])} | "
                 f"{_f(b['constant_velocity_declared_stationary_fraction'])} | "
                 f"{_f(b['slow_declared_stationary_fraction'])} | {_f(b['vibrating_rest_detected_fraction'])} | "
                 f"{p['missed_stationary_intervals']} / {p['stationary_intervals']} |")
    m = card.get("metrics", {})
    if m:
        L += ["", "Learned model, both thresholds (validation selects the epoch only):", "",
              "| partition | threshold | precision | recall | F1 | false-stop s |", "|---|---|---|---|---|---|"]
        for part, ths in m.items():
            for th, x in ths.items():
                L.append(f"| {part} | {th.split('_')[1]} | {_f(x['precision'])} | {_f(x['recall'])} | {_f(x['f1'])} | "
                         f"{_f(x['false_stationary_duration_s'], 1)} |")
    L += ["", "## Navigation on identical synthetic inputs: horizontal position RMSE (m), common epochs", "",
          "| scenario | S1 | S2 | S3 | S4 heuristic | S4 learned | S4 oracle |", "|---|---|---|---|---|---|---|"]
    meths = ("S1", "S2", "S3", "S4_heuristic", "S4_learned", "S4_oracle")
    for s in r["scenarios"]:
        n = s["navigation"]
        L.append(f"| {s['key']} | " + " | ".join(_f(n[k]["horizontal_rmse_m"]) for k in meths) + " |")
    L += ["", "Final horizontal error (m) / mean position NEES (3 dof, consistent = 3) / ZUPT steps while truly "
          "moving:", "", "| scenario | " + " | ".join(meths) + " |", "|---|" + "---|" * len(meths)]
    for s in r["scenarios"]:
        n = s["navigation"]
        L.append(f"| {s['key']} | " + " | ".join(
            f"{_f(n[k]['final_horizontal_error_m'], 2)} / {_f(n[k]['position_nees_mean'], 1)} / "
            f"{n[k].get('zupt_while_truly_moving', '-')}" for k in meths) + " |")
    L += ["", "Detectors on the named scenarios (F1 / false-stop s):", "",
          "| scenario | heuristic | learned | oracle |", "|---|---|---|---|"]
    for s in r["scenarios"]:
        d, b = s["detector"], s["detector_false_stops"]
        L.append(f"| {s['key']} | " + " | ".join(
            f"{_f(d[k]['f1'], 2)} / {_f(b[k]['false_stop_s'], 1)}" for k in
            ("heuristic_fallback", "imunet_learned", "oracle")) + " |")
    a = r.get("acceptance")
    if a:
        L += ["", "## Acceptance rule (fixed before the evaluation)", "",
              f"- (a) held-out F1 learned {_f(a['learned_f1'])} vs heuristic {_f(a['heuristic_f1'])}; false stops "
              f"{_f(a['learned_false_stop_s'], 1)} s vs {_f(a['heuristic_false_stop_s'], 1)} s -> "
              f"{_f(a['a_heldout_f1_and_false_stops'])}",
              f"- (b) geometric-mean horizontal RMSE learned {_f(a['gmean_horizontal_rmse_learned_m'])} m vs heuristic "
              f"{_f(a['gmean_horizontal_rmse_heuristic_m'])} m; much worse on {a['scenarios_much_worse_with_learned']}"
              f" -> {_f(a['b_navigation'])}",
              f"- Learned model is an improvement: **{_f(a['learned_is_improvement'])}**. Runtime default: "
              f"{a['runtime_default']}."]
    c, rp, lt = r["causality"], r["replay"], r["latency"]
    L += ["", "## Causality, loading, replay, simulated live, CPU latency", "",
          f"- Model loading through the model card: sha256 match {_f(r['model_loading']['weights_sha256_matches_card'])}"
          f", source `{r['model_loading']['source']}`.",
          f"- Streaming vs batch: max |diff| {c['max_abs_stream_minus_batch']:.2e} over {c['samples']} samples; a change "
          f"of later samples changes earlier outputs by {c['future_change_max_effect_before_cut']:.2e} (causal).",
          f"- Replay ({rp['recording']}) with the model configured: {rp['outputs']} outputs, ZUPT fraction "
          f"{rp['zupt_fraction']}, final horizontal {rp['final_horizontal_m']} m, metadata source "
          f"`{rp['detector_source_in_metadata']}`.",
          f"- CPU `{lt['cpu']}`, 1 torch thread (PC, NOT the Pi): detector {lt['detector_only_ms']['mean']} ms mean / "
          f"{lt['detector_only_ms']['p99']} ms p99; pipeline learned {lt['pipeline_learned_offline_ms']['mean']} / "
          f"{lt['pipeline_learned_offline_ms']['p99']} ms; heuristic {lt['pipeline_heuristic_offline_ms']['mean']} / "
          f"{lt['pipeline_heuristic_offline_ms']['p99']} ms; paced 100 Hz for "
          f"{lt['simulated_live_paced']['seconds']} s: {lt['simulated_live_paced']['overruns']} overruns.",
          "", "## Limitations", "",
          "- Synthetic training and testing only (same generator family); real MPU6500 motion, wheel vibration, "
          "mounting and robot dynamics are not represented beyond the measured static noise model.",
          "- Constant-velocity motion is physically indistinguishable from rest in IMU data once the acceleration "
          "onset leaves the 5.1 s receptive field; no detector, learned or not, can resolve it from the IMU alone.",
          "- RINS-W runs with configs/ins/rins_w.yaml 0.2.0 (pseudo-measurement std 1, 1, 1 m/s, chosen on the "
          "synthetic validation trajectories with the heuristic detector, dev_tuning.json); S3 uses its own tuned "
          "values. The S1-S4 table compares the stages as configured, not at matched tuning.",
          "- The pilot network's probabilities stay below the upstream ZUPT threshold 0.98 almost everywhere: it "
          "produced no ZUPT on 14 of 16 named scenarios and on the stationary replay, so its navigation errors there "
          "are those of RINS-W without ZUPT. It is conservative (few false stops), not a usable detector.",
          "- Named scenarios: the detector metrics have no vibration-free reference, so vibrating rest (11a/11b) "
          "counts as motion (the oracle's 'false stops' there).",
          "- Position NEES of RINS-W with the heuristic detector is far above 3 whenever false ZUPTs occur: the "
          "filter covariance is not consistent under wrong pseudo-measurements.",
          "- Timing is a PC CPU, not the Raspberry Pi."]
    return "\n".join(L) + "\n"
