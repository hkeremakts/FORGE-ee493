"""Processing-time benchmark of the S3 NHC pipelines (PC result; says nothing about the Raspberry Pi).

Per-sample time of the full pipeline (calibration + strapdown + covariance + detector + updates) in the S2 reference
mode and the NHC modes, and of the NHC epoch in isolation (timed around NhcNavigator._nhc_epoch). Same statistics and
helpers as the S1/S2 benchmarks. Target: < 10 ms per sample at 100 Hz.
"""
import gc
import time
import tracemalloc

from analysis.aided_evaluation.benchmark import TARGET_US, _time_calls
from analysis.navigation_evaluation.benchmark import _stats, load_samples, max_rss_kib, platform_info

RUNS = (("combined", {}), ("nhc", {}), ("nhc_zupt_zaru", {}), ("nhc_zupt_zaru_adaptive", {"adaptive": True}))


def run(folder, samples=60000, memory_samples=6000, profile=None, progress=print):
    from algorithms.baseline_ins import load_default_mounting
    from algorithms.nhc_ins import NhcNavigationPipeline, NhcNavigator, load_config
    from calibration import profiles
    profile = profile or profiles.load_profile("validated_default")
    metadata, raws = load_samples(folder, samples)
    mounting = load_default_mounting()
    base = load_config()
    result = {"format": "raptor-imu-s3-benchmark/1", "platform": platform_info(), "target_us_per_sample": TARGET_US,
              "input": {"recording": folder.name, "samples": len(raws), "profile": profile.profile_id},
              "measured": "single thread, no I/O, per sample; the NHC epoch timed inside the full pipeline",
              "components": {}, "pipelines": {}}
    clock = time.perf_counter_ns
    for name, nhc in RUNS:
        cfg = base.with_mode(name.replace("_adaptive", ""))
        if nhc:
            cfg = cfg.with_nhc(**nhc)
        restore = NhcNavigator._nhc_epoch
        epochs = _time_calls(NhcNavigator, "_nhc_epoch") if cfg.nhc_enabled else None
        try:
            pipe = NhcNavigationPipeline.for_recording(metadata, profile, mounting, cfg)
            startup, navd = [], []
            gc.collect()
            t_wall = time.perf_counter()
            for raw in raws:
                t0 = clock()
                out = pipe.process(raw)
                (startup if out is None else navd).append(clock() - t0)
            wall = time.perf_counter() - t_wall
        finally:
            NhcNavigator._nhc_epoch = restore
        result["pipelines"][name] = {"navigation": _stats(navd), "startup_window": _stats(startup),
                                     "wall_s": wall, "samples_per_s": len(raws) / wall if wall > 0 else None}
        if epochs:
            # the wrapper counts every call; the update itself runs on the due epochs only (1 in 10 samples)
            result["components"][f"nhc_epoch_call[{name}]"] = _stats(epochs)
        progress(f"  benchmark {name}: {result['pipelines'][name]['navigation']['mean_us']:.1f} us/sample mean")
    # memory: separate traced pass (tracing slows the code; never mixed with timing)
    pipe = NhcNavigationPipeline.for_recording(metadata, profile, mounting, base)
    tracemalloc.start()
    for raw in raws[:memory_samples]:
        pipe.process(raw)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    result["memory"] = {"tracemalloc_peak_kib": peak / 1024, "samples": min(memory_samples, len(raws)),
                        "max_rss_kib": max_rss_kib()}
    worst = max(v["navigation"]["p99_us"] for v in result["pipelines"].values() if v["navigation"])
    result["note"] = (f"PC only (this machine). Worst p99 {worst:.0f} us per sample against the 100 Hz budget of "
                      f"{TARGET_US:.0f} us. Not a Raspberry Pi measurement.")
    return result
