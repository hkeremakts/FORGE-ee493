"""S4.2 evaluation (SYNTHETIC ONLY): detectors (learned IMUNet / heuristic fallback / truth oracle) and S1-S4
navigation on identical raw synthetic streams, consistency, CPU latency, model loading, replay and simulated live.

Inputs: the pilot model (weights + model card in the cache folder, outside Git), the held-out TEST trajectories of
trajectories.py (never used for training or early stopping) and the named S2/S3 scenarios (other seeds and missions,
never used for any S4.2 choice). Every method gets the same raw stream (synthetic_motion.raw_stream, profile B, same
GYRO_OFFSET) and runs through its complete runtime path (raw -> ImuCalibrator -> estimator).

Methods: S1 = the S2 navigator in mode `baseline` (strapdown INS, no aiding); S2 = ZUPT/ZARU ESKF `combined`;
S3 = NHC-aided ESKF, default configuration (nhc_zupt_zaru, candidate) with the scenario lever arm; S4 = RINS-W IEKF with
the default configuration (configs/ins/rins_w.yaml 0.2.0: pseudo-measurement std 1, 1, 1 m/s, tuned on the validation
trajectories only by dev_tuning.py) and the heuristic fallback, the learned
pilot IMUNet, or the truth oracle (upper bound, labelled).

Error frame: as analysis.aided_evaluation.metrics.TruthComparison (truth rotated so the start yaw is 0; position
relative to the first navigation epoch). RINS-W starts 2 s later (N_init alignment), with its own start yaw: its
estimate is rotated by -yaw_start; all methods are scored on the common epochs (from the RINS-W start), and the truth
is checked to be at rest during the 2 s alignment window. Position NEES (3 dof) every 10 samples from each filter's
own position covariance (RINS-W: standard_covariance, the upstream dump convention).

Acceptance rule for the learned detector (fixed before the evaluation was run, LOG maa-2026-12-13-rins-w-s4-2):
(a) held-out test trajectories, threshold 0.98: F1 >= heuristic F1 + 0.02 AND false-stop seconds <= heuristic;
(b) named scenarios, RINS-W horizontal RMSE: geometric mean learned <= heuristic AND no scenario worse than the
heuristic by more than 50 % and 0.10 m. Both must hold for the learned model to be called an improvement; the
heuristic fallback stays the runtime default either way until robot data exist (synthetic-only training).
"""
from dataclasses import replace
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import statistics
import time

import numpy as np
import torch

from analysis import synthetic_motion as sm
from analysis.aided_evaluation import scenarios as S2
from analysis.aided_evaluation.metrics import TruthComparison, quat_matrix
from analysis.aided_evaluation.synthetic_eval import _update_stats, calibrated_stream, gyro_residual_offset, navigate
from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
from analysis.rins_w_evaluation import detector_eval as DE
from analysis.rins_w_evaluation import trajectories as T

FORMAT = "raptor-imu-s4-2-evaluation/1"
S2_KEYS = ("03", "05", "06", "07", "08", "09a", "09b", "10", "11a", "11b", "16", "17a", "17b", "17c")
S3_KEYS = ("c1_square", "c2_curves")
NEES_EVERY = 10
S4_METHODS = ("S4_heuristic", "S4_learned", "S4_oracle")


def _profile():
    from calibration import profiles
    return profiles.load_profile("validated_default")


class _Oracle:
    """Truth labels as the zero-velocity probability. EVALUATION UPPER BOUND ONLY, never a runtime detector."""
    source, trained = "oracle_truth_labels_EVALUATION_ONLY", False

    def __init__(self, run, labels):
        self.idx = {t: i for i, t in enumerate(run.t_ns)}
        self.labels = labels

    def probability(self, s):
        return 1.0 if self.labels[self.idx[s.t_sensor_ns]] else 0.0

    def invalidate(self, s=None):
        pass

    def reset(self):
        pass

    def metadata(self):
        return {"source": self.source}


class _Out:
    __slots__ = ("step", "t_sensor_ns", "elapsed_s", "q", "p", "v", "bg_ins", "ba_ins")

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


def _rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def _mat_to_quat(R):
    from algorithms.baseline_ins import quaternion as quat
    return tuple(quat.from_matrix(R.tolist()))


def run_rins_w(run, detector, lever=(0.0, 0.0, 0.0), cfg=None):
    """RINS-W on the raw stream -> (adapted outputs in the yaw-0 start frame, P_pp list (k, 3x3), zupt per output,
    pipeline, per-sample processing ns)."""
    from algorithms.rins_w import RinsWPipeline, load_config
    prof = _profile()
    cfg = cfg or load_config(lever_arm_m=tuple(lever))
    pipe = RinsWPipeline(prof, config=cfg, period_ns=run.period_ns, detector=detector)
    raw_outs, Pp, lat = [], [], []
    for raw in sm.raw_stream(run, prof, GYRO_OFFSET):
        a = time.perf_counter_ns()
        o = pipe.process(raw)
        lat.append(time.perf_counter_ns() - a)
        if o is None:
            continue
        raw_outs.append(o)
        k = int(round(o.t_sensor_ns / run.period_ns))
        if k % NEES_EVERY == 0:
            Pp.append((k, pipe.kf.standard_covariance()[6:9, 6:9].numpy().copy()))
    pipe.finish()
    R0 = quat_matrix(raw_outs[0].q)
    A = _rz(-math.atan2(R0[1, 0], R0[0, 0]))
    outs = [_Out(step="propagated", t_sensor_ns=o.t_sensor_ns, elapsed_s=o.elapsed_s,
                 q=_mat_to_quat(A @ quat_matrix(o.q)), p=(A @ np.array(o.p)).tolist(), v=(A @ np.array(o.v)).tolist(),
                 bg_ins=tuple(o.b_omega), ba_ins=tuple(o.b_acc)) for o in raw_outs]
    Pp = [(k, A @ P @ A.T) for k, P in Pp]
    return outs, Pp, [o.zupt for o in raw_outs], pipe, lat


def run_eskf(run, method, lever=(0.0, 0.0, 0.0)):
    """S1 / S2 / S3 -> (outputs, P_pp list, pipeline, updates)."""
    from algorithms.nhc_ins import NhcNavigationPipeline, load_config as nhc_config
    from algorithms.zupt_zaru_ins import load_config as aided_config
    snaps = []

    def keep(o, pipe):
        if o.step in ("initial", "propagated"):
            k = int(round(o.t_sensor_ns / run.period_ns))
            if k % NEES_EVERY == 0 and pipe.navigator.covariance is not None:
                snaps.append((k, np.array(pipe.navigator.covariance.P)[0:3, 0:3].copy()))
    if method == "S3":
        cfg = nhc_config()
        if any(lever):
            cfg = cfg.with_nhc(lever_arm_m=tuple(lever))
        outs, pipe, updates = navigate(run, cfg, keep=keep, pipeline_cls=NhcNavigationPipeline)
    else:
        cfg = aided_config().with_mode("baseline" if method == "S1" else "combined")
        outs, pipe, updates = navigate(run, cfg, keep=keep)
    return outs, snaps, pipe, updates


def nav_metrics(run, outs, Pp, pipe, t0_ns, labels):
    """Errors on the common epochs (t >= t0_ns), position NEES, final errors."""
    outs = [o for o in outs if o.t_sensor_ns >= t0_ns and o.step in ("initial", "propagated", "propagated_gap")]
    cmp = TruthComparison(run, outs, gyro_residual_offset(pipe))
    d = cmp.dx
    horiz = np.hypot(d[:, 0], d[:, 1])
    sp = np.linalg.norm(d[:, 3:6], axis=1)
    kidx = {int(k): i for i, k in enumerate(cmp.k)}
    nees = []
    for k, P in Pp:
        i = kidx.get(int(k))
        if i is None or k * run.period_ns < t0_ns:
            continue
        try:
            nees.append(float(d[i, 0:3] @ np.linalg.solve(P, d[i, 0:3])))
        except np.linalg.LinAlgError:
            continue
    return {"horizontal_rmse_m": float(np.sqrt(np.mean(horiz ** 2))), "final_horizontal_error_m": float(horiz[-1]),
            "max_horizontal_error_m": float(horiz.max()), "position_rmse_3d_m": float(np.sqrt(np.mean(
                np.sum(d[:, 0:3] ** 2, axis=1)))), "velocity_rmse_m_s": float(np.sqrt(np.mean(sp ** 2))),
            "final_yaw_error_deg": float(math.degrees(d[-1, 8])),
            "final_tilt_error_deg": float(math.degrees(math.hypot(d[-1, 6], d[-1, 7]))),
            "position_nees_mean": float(np.mean(nees)) if nees else None,
            "position_nees_median": float(np.median(nees)) if nees else None,
            "position_nees_frac_above_chi2_99": float(np.mean(np.array(nees) > 11.345)) if nees else None,
            "epochs": int(len(cmp.t))}


def _alignment_at_rest(run, t0_ns, labels):
    """True when the truth label is 'stationary' for the whole alignment window (vibration at rest counts as rest)."""
    k0, k1 = run.nav_start_index, int(round(t0_ns / run.period_ns))
    return bool(all(labels[k0:k1 + 1]))


def evaluate_scenario(key, run, labels, lever, net_detector_factory, progress=print):
    res = {"key": key, "duration_s": float(run.tau[-1]), "lever_m": list(lever)}
    samples = calibrated_stream(run)
    det_m, det_b = DE.compare_on_trajectory(net_detector_factory.net, run, labels, samples)
    res["detector"] = {k: {kk: DE.safe(vv) for kk, vv in v.items() if kk != "missed_interval_durations_s"}
                       for k, v in det_m.items()}
    res["detector_false_stops"] = det_b
    nav = {}
    s4 = {}
    for name in S4_METHODS:
        det = {"S4_heuristic": None, "S4_learned": net_detector_factory(),
               "S4_oracle": _Oracle(run, labels)}[name]
        outs, Pp, zupts, pipe, lat = run_rins_w(run, det, lever)
        s4[name] = (outs, Pp, zupts, pipe)
        moving = [not labels[int(round(o.t_sensor_ns / run.period_ns))] for o in outs]
        nav[name] = {"zupt_steps": int(sum(zupts)),
                     "zupt_while_truly_moving": int(sum(z and m for z, m in zip(zupts, moving))),
                     "detector_source": pipe.detector.source}
    t0_ns = s4["S4_heuristic"][0][0].t_sensor_ns
    res["alignment_window_at_rest"] = _alignment_at_rest(run, t0_ns, labels)
    for name in S4_METHODS:
        outs, Pp, _, pipe = s4[name]
        nav[name].update(nav_metrics(run, outs, Pp, pipe, t0_ns, labels))
    for m in ("S1", "S2", "S3"):
        outs, Pp, pipe, updates = run_eskf(run, m, lever)
        nav[m] = nav_metrics(run, outs, Pp, pipe, t0_ns, labels)
        if m != "S1":
            z = [u for u in updates if u.name == "zupt"]
            nav[m]["zupt_steps"] = sum(bool(u.accepted) for u in z)
            nav[m]["zupt_while_truly_moving"] = sum(
                bool(u.accepted) and not labels[int(round(u.t_ns / run.period_ns))] for u in z)
    res["navigation"] = nav
    progress(f"{key}: " + ", ".join(f"{m} {nav[m]['horizontal_rmse_m']:.3f}" for m in ("S1", "S2", "S3", *S4_METHODS)))
    return res


class _DetectorFactory:
    def __init__(self, weights, card):
        from algorithms.rins_w.detector import load_trained_detector
        self.weights, self.card = weights, card
        self.det = load_trained_detector(weights, card)
        self.net = self.det.net

    def __call__(self):
        from algorithms.rins_w.detector import load_trained_detector
        return load_trained_detector(self.weights, self.card)


def heldout_detectors(factory, progress=print):
    """Learned / heuristic / oracle on the held-out TEST trajectories (pooled), with the false-stop breakdown."""
    per = {k: [] for k in ("imunet_learned", "heuristic_fallback", "oracle")}
    brk = {k: [] for k in per}
    for i in range(T.DEFAULT_COUNTS["test"]):
        tr = T.build("test", i)
        m, b = DE.compare_on_trajectory(factory.net, tr["run"], tr["full_labels"], tr["samples"], tr["reference"])
        for k in per:
            per[k].append(m[k])
            brk[k].append(b[k])
    progress("held-out test trajectories scored")
    return {k: {"pooled": DE.pooled(per[k]), "false_stops": DE.sum_breakdowns(brk[k])} for k in per}


def causality_and_streaming(factory, n=1500):
    """The loaded model run causally sample by sample equals the batch evaluation, and outputs up to k do not change
    when later samples change."""
    tr = T.build("test", 0)
    ready = [s for s in tr["samples"] if s.valid and s.ready][:n]
    det = factory()
    stream = np.array([det.probability(s) for s in ready])
    us = torch.tensor([tuple(s.gyro_rad_s) + tuple(s.accel_m_s2) for s in ready], dtype=torch.float32)
    batch = det.batch(us).numpy()
    cut = n // 2
    us2 = us.clone()
    us2[cut:, 3:] += 1.0
    batch2 = det.batch(us2).numpy()
    return {"samples": n, "max_abs_stream_minus_batch": float(np.max(np.abs(stream - batch))),
            "future_change_max_effect_before_cut": float(np.max(np.abs(batch[:cut] - batch2[:cut]))),
            "future_change_effect_after_cut": float(np.max(np.abs(batch[cut:] - batch2[cut:])))}


def latency(factory, seconds_realtime=20.0):
    """PC CPU timing (NOT the Pi): streaming detector alone, and the full learned pipeline offline and paced at 100 Hz
    (simulated live)."""
    from algorithms.rins_w import RinsWPipeline, load_config
    from algorithms.rins_w.cli import simulated_live
    from analysis.nhc_evaluation import scenarios as NS
    torch.set_num_threads(1)               # the Pi live runner is single-threaded per sample; be conservative
    sc = NS.c1_square()
    prof = _profile()
    det = factory()
    samples = [s for s in calibrated_stream(sc.run) if s.ready][:3000]
    lat = []
    for s in samples:
        a = time.perf_counter_ns()
        det.probability(s)
        lat.append(time.perf_counter_ns() - a)
    out = {"cpu": _cpu_name(), "torch_threads": 1, "detector_only_ms": _stats(lat[600:])}
    for name, d in (("pipeline_learned", factory()), ("pipeline_heuristic", None)):
        pipe = RinsWPipeline(prof, config=load_config(), period_ns=sc.run.period_ns, detector=d)
        outs, lat_p, over = simulated_live(pipe, sm.raw_stream(sc.run, prof, GYRO_OFFSET), sc.run.period_ns,
                                           realtime=False)
        out[name + "_offline_ms"] = _stats(lat_p[3200:])        # after calibration + alignment
    pipe = RinsWPipeline(prof, config=load_config(), period_ns=sc.run.period_ns, detector=factory())
    outs, lat_p, over = simulated_live(pipe, sm.raw_stream(sc.run, prof, GYRO_OFFSET), sc.run.period_ns,
                                       duration_s=S2.PREFIX_S + seconds_realtime, realtime=False)
    t = time.monotonic()
    pipe2 = RinsWPipeline(prof, config=load_config(), period_ns=sc.run.period_ns, detector=factory())
    raws = sm.raw_stream(sc.run, prof, GYRO_OFFSET)
    # paced: only the last `seconds_realtime` s in real time (the 30 s calibration prefix is fed offline first)
    k0 = int(S2.PREFIX_S * 100)
    for r in raws[:k0]:
        pipe2.process(r)
    outs2, lat2, over2 = simulated_live(pipe2, raws[k0:], sc.run.period_ns, duration_s=seconds_realtime, realtime=True)
    out["simulated_live_paced"] = {"seconds": seconds_realtime, "outputs": len(outs2), "overruns": over2,
                                   "wall_s": round(time.monotonic() - t, 2), "per_sample_ms": _stats(lat2)}
    torch.set_num_threads(4)
    return out


def replay_check(weights, card):
    """Recorder-format stationary recording -> cli.replay with the learned model configured (model loading through
    the configuration path, not a hand-built detector)."""
    import tempfile
    from tests import calibration_fixtures as cf
    from tests.test_calibration_runtime import B_BIAS, B_SCALE
    from algorithms.baseline_ins.navigator import load_default_mounting
    from algorithms.rins_w import load_config
    from algorithms.rins_w.cli import replay
    from algorithms.rins_w.config import DetectorSettings
    cfg = load_config(detector=DetectorSettings(kind="imunet", weights=str(weights), model_card=str(card)))
    with tempfile.TemporaryDirectory() as tmp:
        folder = cf.write_recording(tmp, "RINSWS42", cf.stationary(4500), accel_bias=B_BIAS, accel_scale=B_SCALE,
                                    gyro_bias=(0.002, -0.001, 0.0005), accel_noise=0.01, gyro_noise=0.0008,
                                    read_only=False)
        rows, pipe = replay(folder, _profile(), load_default_mounting(), cfg, Path(tmp) / "out")
        md = json.loads((Path(tmp) / "out" / "metadata.json").read_text(encoding="utf-8"))
    c = pipe.counts
    return {"recording": "generated stationary, 45 s, recorder format (tests.calibration_fixtures)",
            "outputs": len(rows), "steps": c["steps"], "zupt_steps": c["zupt_steps"],
            "zupt_fraction": round(c["zupt_steps"] / max(1, c["steps"]), 4),
            "final_horizontal_m": round(math.hypot(rows[-1][4], rows[-1][5]), 4) if rows else None,
            "detector_source_in_metadata": md["detector"]["source"],
            "detector_is_trained_model": md["detector_is_trained_model"],
            "rows_zupt_source": sorted({r[28] for r in rows})}


def _stats(ns):
    ms = np.array(ns, dtype=float) / 1e6
    return {"n": int(len(ms)), "mean": round(float(ms.mean()), 4), "p50": round(float(np.percentile(ms, 50)), 4),
            "p99": round(float(np.percentile(ms, 99)), 4), "max": round(float(ms.max()), 4)}


def _cpu_name():
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return "unknown"


def _gmean(xs):
    xs = [x for x in xs if x and x > 0]
    return math.exp(statistics.mean(math.log(x) for x in xs)) if xs else None


def acceptance(held, scen):
    lh, hh = held["imunet_learned"]["pooled"], held["heuristic_fallback"]["pooled"]
    lf, hf = held["imunet_learned"]["false_stops"], held["heuristic_fallback"]["false_stops"]
    a = lh["f1"] >= hh["f1"] + 0.02 and lf["false_stop_s"] <= hf["false_stop_s"]
    L = [s["navigation"]["S4_learned"]["horizontal_rmse_m"] for s in scen]
    H = [s["navigation"]["S4_heuristic"]["horizontal_rmse_m"] for s in scen]
    worse = [s["key"] for s, l, h in zip(scen, L, H) if l > 1.5 * h and l - h > 0.10]
    gl, gh = _gmean(L), _gmean(H)
    b = gl <= gh and not worse
    return {"a_heldout_f1_and_false_stops": a, "learned_f1": lh["f1"], "heuristic_f1": hh["f1"],
            "learned_false_stop_s": lf["false_stop_s"], "heuristic_false_stop_s": hf["false_stop_s"],
            "b_navigation": b, "gmean_horizontal_rmse_learned_m": gl, "gmean_horizontal_rmse_heuristic_m": gh,
            "scenarios_much_worse_with_learned": worse, "learned_is_improvement": bool(a and b),
            "runtime_default": "heuristic_fallback (unchanged: synthetic-only training, weights not in Git)"}


def run(cache, out_dir, only=None, progress=print):
    from analysis.nhc_evaluation import scenarios as NS
    cache, out_dir = Path(cache), Path(out_dir)
    weights, card = cache / "raptor_imunet_s42.pt", cache / "model_card.json"
    factory = _DetectorFactory(weights, card)
    torch.set_num_threads(4)
    t_start = time.time()
    result = {"format": FORMAT, "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "evidence": "SYNTHETIC ONLY (generated trajectories and scenarios); no robot data; PC CPU timing, not "
                          "the Raspberry Pi; no physical validation",
              "model_card": json.loads(card.read_text(encoding="utf-8"))}
    result["model_loading"] = {"weights_sha256_matches_card": factory.det.provenance["weights_sha256"]
                               == result["model_card"]["weights_sha256"], "source": factory.det.source,
                               "trained": factory.det.trained}
    result["causality"] = causality_and_streaming(factory)
    progress(f"causality {result['causality']}")
    result["heldout_test_detectors"] = heldout_detectors(factory, progress)
    scen = []
    for key in S2_KEYS:
        if only and key not in only:
            continue
        sc = [s for s in S2.build_all(only=[key]) if s.number == key][0]
        scen.append(evaluate_scenario(key, sc.run, sc.labels, (0.0, 0.0, 0.0), factory, progress))
    for key in S3_KEYS:
        if only and key not in only:
            continue
        sc = getattr(NS, key)()
        scen.append(evaluate_scenario(key, sc.run, sc.labels, sc.lever, factory, progress))
    result["scenarios"] = scen
    result["acceptance"] = acceptance(result["heldout_test_detectors"], scen) if scen else None
    result["replay"] = replay_check(weights, card)
    progress(f"replay {result['replay']}")
    result["latency"] = latency(factory)
    progress(f"latency {result['latency']}")
    result["elapsed_s"] = round(time.time() - t_start, 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(json.dumps(result, indent=1, default=_json), encoding="utf-8")
    from analysis.rins_w_evaluation import report
    (out_dir / "report.md").write_text(report.render(result), encoding="utf-8")
    return 0


def _json(x):
    if isinstance(x, (np.floating, np.integer)):
        return x.item()
    if isinstance(x, np.bool_):
        return bool(x)
    raise TypeError(type(x))
