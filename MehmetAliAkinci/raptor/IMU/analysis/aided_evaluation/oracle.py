"""ORACLE stationary detector: ground-truth labels of a synthetic scenario (OFFLINE UPPER BOUND ONLY).

Structurally separate from the runtime: it lives in analysis/, is never importable from algorithms/, and the runtime
CLI cannot select it. It is injected into AidedNavigationPipeline(detector=...) only by the synthetic evaluation, to
separate detector errors from filter errors. Its results are labelled "oracle" everywhere.
"""
import math

from algorithms.zupt_zaru_ins.detector import MOVING, STATIONARY, DetectorFlag, DetectorOutput


class OracleDetector:
    is_oracle = True

    def __init__(self, labels_by_t_ns):
        self.labels = dict(labels_by_t_ns)
        self.counts = {"samples": 0, "stationary_samples": 0, "unknown_time": 0}
        self.reset_all()

    def reset_all(self):
        self.state = MOVING
        self.t_entry = None

    def update(self, sample):
        t = sample.t_sensor_ns
        lab = self.labels.get(t)
        if lab is None:
            self.counts["unknown_time"] += 1
        stat = bool(lab)
        transition = None
        if stat and self.state != STATIONARY:
            transition, self.t_entry = "enter", t
        elif not stat and self.state == STATIONARY:
            transition = "exit"
        self.state = STATIONARY if stat else MOVING
        self.counts["samples"] += 1
        self.counts["stationary_samples"] += stat
        return DetectorOutput(t, self.state, transition, 0.0 if stat else math.inf, None, 0,
                              "" if stat else "oracle_label_moving", 0,
                              (t - self.t_entry) / 1e9 if stat else 0.0, 0.0)

    def invalidate(self, t_ns, reason):
        transition = "exit" if self.state == STATIONARY else None
        self.state = MOVING
        return DetectorOutput(t_ns, MOVING, transition, math.nan, None, 0, f"invalid_sample:{reason}",
                              DetectorFlag.INVALID_RESET, 0.0, 0.0)

    def metadata(self):
        return {"detector": "ORACLE (ground-truth labels; offline upper bound, never a runtime option)",
                "counts": dict(self.counts)}
