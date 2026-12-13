"""Processing-time benchmark of the S2 pipeline and its parts (PC result; says nothing about the Raspberry Pi).

Per-sample time of: calibration alone (ImuCalibrator.process), the full pipeline in each mode (calibration + strapdown
+ covariance [+ detector + updates]), and the detector, ZUPT and ZARU updates in isolation (timed around the
navigator's own methods). Timing pass without tracing; peak Python allocation in a separate tracemalloc pass. Same
statistics as the S1 benchmark (analysis.navigation_evaluation.benchmark). Target: < 10 ms per sample at 100 Hz.
"""
import gc
import time
import tracemalloc

from analysis.navigation_evaluation.benchmark import _stats, load_samples, max_rss_kib, platform_info

TARGET_US = 10_000.0


def _time_calls(fn_holder, name):
    """Wraps fn_holder.name to record its duration; returns the list of ns durations."""
    durations = []
    orig = getattr(fn_holder, name)
    clock = time.perf_counter_ns

    def wrapped(*a, **k):
        t0 = clock()
        r = orig(*a, **k)
        durations.append(clock() - t0)
        return r
    setattr(fn_holder, name, wrapped)
    return durations


def run(folder, samples=60000, memory_samples=6000, profile=None, progress=print):
    from algorithms.baseline_ins import load_default_mounting
    from algorithms.zupt_zaru_ins import AidedNavigationPipeline, load_config
    from calibration import profiles
    from calibration.replay import make_calibrator
    profile = profile or profiles.load_profile("validated_default")
    metadata, raws = load_samples(folder, samples)
    mounting = load_default_mounting()
    result = {"format": "raptor-imu-s2-benchmark/1", "platform": platform_info(), "target_us_per_sample": TARGET_US,
              "input": {"recording": folder.name, "samples": len(raws), "profile": profile.profile_id},
              "measured": "single thread, no I/O, per sample; components timed inside the full pipeline",
              "components": {}, "pipelines": {}}
    # calibration alone
    cal = make_calibrator(profile, metadata, mounting)
    gc.collect()
    clock = time.perf_counter_ns
    d = []
    for raw in raws:
        t0 = clock()
        cal.process(raw)
        d.append(clock() - t0)
    result["components"]["calibration"] = _stats(d)
    progress(f"  benchmark calibration: {len(raws)} samples")
    for mode in ("baseline", "zupt", "zaru", "combined"):
        cfg = load_config(mode=mode)

        def make():
            return AidedNavigationPipeline.for_recording(metadata, profile, mounting, cfg)
        pipe = make()
        nav = pipe.navigator
        parts = {}
        if mode == "combined":
            parts["detector"] = _time_calls(nav.detector, "update")
            parts["zupt_update"] = _time_calls(nav, "_zupt")
            parts["zaru_update"] = _time_calls(nav, "_zaru")
            # the covariance object is created at the first navigation epoch: time the class method
            from algorithms.baseline_ins.covariance import ErrorStateCovariance
            restore = ErrorStateCovariance.propagate
            parts["covariance_propagation"] = _time_calls(ErrorStateCovariance, "propagate")
        startup, navd = [], []
        gc.collect()
        t_wall = time.perf_counter()
        for raw in raws:
            t0 = clock()
            out = pipe.process(raw)
            (startup if out is None else navd).append(clock() - t0)
        wall = time.perf_counter() - t_wall
        if mode == "combined":
            ErrorStateCovariance.propagate = restore
        st = _stats(navd)
        rec = {"timing": {"startup_window_samples": _stats(startup), "navigation_samples": st}, "wall_time_s": wall,
               "throughput_samples_per_s": len(raws) / wall if wall > 0 else None,
               "navigation_status": pipe.status,
               "meets_10ms_target_p99_on_this_pc": bool(st and st["p99_us"] < TARGET_US)}
        gc.collect()
        tracemalloc.start()
        p2 = make()
        for raw in raws[:memory_samples]:
            p2.process(raw)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        rec["memory"] = {"tracemalloc_peak_kib": peak / 1024, "samples": min(memory_samples, len(raws))}
        result["pipelines"][mode] = rec
        for k, v in parts.items():
            result["components"][k] = _stats(v)
        progress(f"  benchmark pipeline {mode}: mean {st['mean_us']:.0f} us, p99 {st['p99_us']:.0f} us"
                 if st else f"  benchmark pipeline {mode}: no navigation samples")
    result["max_rss_kib_process"] = max_rss_kib()
    result["note"] = ("PC measurement only. The Raspberry Pi has not been measured (no hardware access in this "
                      "stage): run `python -m algorithms.zupt_zaru_ins benchmark` on the Pi before any claim.")
    return result
