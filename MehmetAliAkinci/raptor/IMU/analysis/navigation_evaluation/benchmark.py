"""Processing-time benchmark of the navigation pipeline (standard library only: runs on the Pi and the PC).

Measures pipeline.process() per sample (calibration + navigation [+ covariance]) with time.perf_counter_ns, in a
pass without memory tracing, then the peak Python allocation with tracemalloc in a separate pass (tracing slows the
code, so it never contaminates the timing). Input: the first `samples` raw samples of a recording (default
IMUSTATICV1), so startup-window samples and navigation samples are both included and reported separately.

The result is labelled with the platform it ran on. A PC result says nothing about the Raspberry Pi: the Pi must
be measured on the Pi (python -m algorithms.baseline_ins benchmark on the Pi).
"""
import gc
import math
import platform
import statistics
import sys
import time
import tracemalloc


def _stats(values_ns):
    if not values_ns:
        return None
    s = sorted(values_ns)
    n = len(s)
    mean = sum(s) / n

    def pct(p):
        return s[min(n - 1, max(0, int(math.ceil(p * n)) - 1))] / 1e3
    return {"samples": n, "mean_us": mean / 1e3, "median_us": statistics.median(s) / 1e3, "p95_us": pct(0.95),
            "p99_us": pct(0.99), "max_us": s[-1] / 1e3,
            "achievable_rate_hz_from_mean": 1e9 / mean if mean > 0 else None,
            "achievable_rate_hz_from_p99": 1e6 / pct(0.99) if pct(0.99) > 0 else None,
            "cpu_fraction_at_100hz_from_mean": mean * 100 / 1e9}


def platform_info():
    info = {"system": platform.system(), "release": platform.release(), "machine": platform.machine(),
            "processor": platform.processor() or None, "python": sys.version.split()[0],
            "implementation": platform.python_implementation()}
    try:
        import numpy
        info["numpy"] = numpy.__version__
    except ImportError:
        info["numpy"] = None
    model = None
    try:
        with open("/proc/device-tree/model", "rb") as f:
            model = f.read().rstrip(b"\x00").decode(errors="replace")
    except OSError:
        pass
    info["device_model"] = model
    info["class"] = "raspberry_pi" if model and "Raspberry Pi" in model else "pc"
    return info


def load_samples(folder, samples):
    from calibration import replay as cal_replay
    metadata = cal_replay.load_metadata(folder)
    return metadata, list(cal_replay.iter_raw_samples(folder, metadata, limit=samples))


def time_pipeline(make_pipeline, raws):
    pipe = make_pipeline()
    startup, nav = [], []
    gc.collect()
    clock = time.perf_counter_ns
    for raw in raws:
        t0 = clock()
        out = pipe.process(raw)
        t1 = clock()
        (startup if out is None else nav).append(t1 - t0)
    return pipe, {"startup_window_samples": _stats(startup), "navigation_samples": _stats(nav)}


def peak_memory(make_pipeline, raws):
    gc.collect()
    tracemalloc.start()
    pipe = make_pipeline()
    for raw in raws:
        pipe.process(raw)
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"tracemalloc_peak_kib": peak / 1024, "tracemalloc_current_kib": current / 1024,
            "note": "Python allocations of the pipeline object and its processing (excluding the input list and the "
                    "interpreter/modules); the pipeline keeps no per-sample history, so memory does not grow with "
                    "time"}


def max_rss_kib():
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except (ImportError, AttributeError):
        return None


def run(folder, samples=60000, modes=("navigation_only", "with_covariance"), memory_samples=6000, profile=None,
        progress=print):
    from algorithms.baseline_ins import NavigationPipeline, load_config, load_default_mounting, numpy_available
    from calibration import profiles
    profile = profile or profiles.load_profile("validated_default")
    metadata, raws = load_samples(folder, samples)
    mounting, config = load_default_mounting(), load_config()
    result = {"format": "raptor-imu-ins-benchmark/1", "platform": platform_info(),
              "input": {"recording": folder.name, "samples": len(raws), "profile": profile.profile_id},
              "measured": "pipeline.process(raw) per sample: calibration + navigation (+ covariance), single thread, "
                          "no I/O", "modes": {}}
    for mode in modes:
        cov = mode == "with_covariance"
        if cov and not numpy_available():
            result["modes"][mode] = {"skipped": "numpy not installed"}
            continue

        def make():
            return NavigationPipeline.for_recording(metadata, profile, mounting, config, covariance=cov)
        progress(f"  benchmark {mode}: {len(raws)} samples")
        t0 = time.perf_counter()
        pipe, timing = time_pipeline(make, raws)
        wall = time.perf_counter() - t0
        mem = peak_memory(make, raws[:memory_samples])
        result["modes"][mode] = {"timing": timing, "wall_time_s": wall, "memory": mem,
                                 "navigation_status": pipe.status, "memory_samples": min(memory_samples, len(raws))}
    result["max_rss_kib_process"] = max_rss_kib()
    return result
