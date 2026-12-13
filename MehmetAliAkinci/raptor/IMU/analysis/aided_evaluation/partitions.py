"""Development / evaluation partition of stage S2 (configs/ins/zupt_zaru_partitions.yaml) and its integrity checks."""
from pathlib import Path

IMU_ROOT = Path(__file__).resolve().parents[2]
PARTITIONS = IMU_ROOT / "configs" / "ins" / "zupt_zaru_partitions.yaml"
DEFAULT_PARTITIONS = PARTITIONS
FORMAT = "raptor-imu-s2-partitions/1"


class PartitionError(ValueError):
    pass


class Partitions:
    def __init__(self, path=PARTITIONS):
        import yaml
        self.path = Path(path)
        self.data = yaml.safe_load(self.path.read_text(encoding="utf-8"))
        if self.data.get("format") != FORMAT:
            raise PartitionError(f"{path}: format must be {FORMAT}")
        dev, ev = self.data["development"], self.data["evaluation"]
        self.dev_stationary = list(dev["stationary"]["tags"])
        self.dev_motion = list(dev["motion"]["tags"])
        self.eval = {k: list(v["tags"]) for k, v in ev.items()}
        self.excluded = dict(self.data.get("excluded") or {})
        self.version = self.data.get("partition_version")
        self.check()

    @property
    def development(self):
        return self.dev_stationary + self.dev_motion

    @property
    def eval_regression(self):
        return self.eval.get("regression", [])

    @property
    def eval_stationary(self):
        return self.eval.get("stationary", [])

    @property
    def eval_motion(self):
        return self.eval.get("motion", [])

    @property
    def eval_diagnostic(self):
        return self.eval.get("diagnostic", [])

    @property
    def evaluation(self):
        return [t for tags in self.eval.values() for t in tags]

    def check(self):
        """No tag in two partitions, no duplicates, no excluded tag in use."""
        dev, ev = self.development, self.evaluation
        for name, tags in (("development", dev), ("evaluation", ev)):
            if len(set(tags)) != len(tags):
                raise PartitionError(f"duplicate tags in {name}")
        both = set(dev) & set(ev)
        if both:
            raise PartitionError(f"tags in development AND evaluation: {sorted(both)}")
        used = set(dev) | set(ev)
        bad = used & set(self.excluded)
        if bad:
            raise PartitionError(f"excluded tags in use: {sorted(bad)}")
        return True

    def require_development(self, tag):
        """Threshold derivation may only read development recordings."""
        if tag not in self.development:
            raise PartitionError(f"{tag} is not a development recording; thresholds may not be derived from it")
        return tag

    def role(self, tag):
        if tag in self.dev_stationary:
            return "development_stationary"
        if tag in self.dev_motion:
            return "development_motion"
        for k, tags in self.eval.items():
            if tag in tags:
                return f"evaluation_{k}"
        return "excluded" if tag in self.excluded else "unregistered"

    def metadata(self):
        from algorithms.baseline_ins.config import file_sha256
        return {"file": "configs/ins/zupt_zaru_partitions.yaml", "version": self.version,
                "sha256": file_sha256(self.path), "development": {"stationary": self.dev_stationary,
                                                                  "motion": self.dev_motion},
                "evaluation": self.eval, "excluded": self.excluded}
