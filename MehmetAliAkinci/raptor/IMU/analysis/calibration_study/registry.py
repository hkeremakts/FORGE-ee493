"""Experiment registry (configs/calibration/experiments.yaml): roles, references, exclusions and the leakage guard.

Every function that estimates a coefficient asks the registry for its inputs with role 'fit'; every validation asks
for role 'validation'. require_role() raises DatasetLeakageError when a recording is used in another role, so a
validation recording cannot silently enter a fit (and vice versa).
"""
from pathlib import Path

import yaml

from calibration.errors import DatasetLeakageError

IMU_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = IMU_ROOT / "configs" / "calibration" / "experiments.yaml"
RAW_ROOT = IMU_ROOT / "datasets" / "raw"
FORMAT = "raptor-imu-calibration-experiments/1"


class Registry:
    def __init__(self, path=REGISTRY_PATH, raw_root=RAW_ROOT):
        self.path = Path(path)
        self.raw_root = Path(raw_root)
        self.data = yaml.safe_load(self.path.read_text(encoding="utf-8"))
        if self.data.get("format") != FORMAT:
            raise ValueError(f"{self.path}: format must be {FORMAT}")
        self.roles = {}         # tag -> (role, group)
        self.references = {}    # tag -> signed reference angle (deg) for gyro recordings
        self.axis_of = {}       # tag -> gyro axis
        self.reasons = {}       # tag -> exclusion / diagnostic reason
        self._build()

    def _set(self, tag, role, group):
        if tag in self.roles and self.roles[tag] != (role, group):
            raise ValueError(f"{tag}: two roles in the registry: {self.roles[tag]} and {(role, group)}")
        self.roles[tag] = (role, group)

    def _build(self):
        acc = self.data["accelerometer"]
        for set_name, item in acc["six_position"]["sets"].items():
            for tag in item["poses"].values():
                self._set(tag, item["role"], f"accel_six_position:{set_name}")
        for tag in acc["tilt"]["validation"]:
            self._set(tag, "validation", "accel_tilt")
        for tag, reason in (acc["tilt"].get("excluded") or {}).items():
            self._set(tag, "excluded", "accel_tilt")
            self.reasons[tag] = reason
        for tag, item in (acc.get("static_validation") or {}).items():
            self._set(tag, item["role"], "accel_static")
        gyro = self.data["gyroscope"]
        for axis, item in gyro["axes"].items():
            for role in ("fit", "validation"):
                for tag, ref in (item.get(role) or {}).items():
                    self._set(tag, role, f"gyro_{axis}")
                    self.references[tag], self.axis_of[tag] = float(ref), axis
            for tag, diag in (item.get("diagnostic") or {}).items():
                self._set(tag, "diagnostic", f"gyro_{axis}")
                self.references[tag], self.axis_of[tag] = float(diag["reference_deg"]), axis
                self.reasons[tag] = diag["reason"]
        for tag, reason in (gyro.get("excluded") or {}).items():
            self._set(tag, "excluded", "gyro")
            self.reasons[tag] = reason
        static = self.data["static_drift"]
        tag = static["experiment"]
        if tag in self.roles:   # IMUSTATICV1 is also the accelerometer static validation: same 'validation' role
            role, _ = self.roles[tag]
            if role != "validation":
                raise ValueError(f"{tag}: static drift recording must not be a fit recording")
        else:
            self._set(tag, "validation", "static_drift")

    # --- queries ---------------------------------------------------------------------------------------------------

    def role(self, tag):
        return self.roles.get(tag, (None, None))[0]

    def require_role(self, tag, role, purpose):
        actual = self.role(tag)
        if actual != role:
            raise DatasetLeakageError(f"{tag} has role {actual!r} in {self.path.name}; it cannot be used for "
                                      f"{purpose} (requires {role!r})")
        return tag

    def accel_sets(self, role):
        return {name: item["poses"] for name, item in self.data["accelerometer"]["six_position"]["sets"].items()
                if item["role"] == role}

    def tilt_validation(self):
        return dict(self.data["accelerometer"]["tilt"]["validation"])

    def gyro(self, axis, role):
        item = self.data["gyroscope"]["axes"][axis]
        if role == "diagnostic":
            return {tag: float(v["reference_deg"]) for tag, v in (item.get("diagnostic") or {}).items()}
        return {tag: float(v) for tag, v in (item.get(role) or {}).items()}

    @property
    def static(self):
        return self.data["static_drift"]

    def folder(self, tag):
        """The single raw folder of a tag, or None if it is not on this computer."""
        matches = [p for p in self.raw_root.glob(f"*/{tag}_*") if p.is_dir() and p.name.split("_")[0] == tag]
        if len(matches) > 1:
            raise ValueError(f"{tag}: {len(matches)} folders match")
        return matches[0] if matches else None

    def inventory(self):
        """One row per registered tag plus every unregistered recording found on disk."""
        rows = []
        for tag, (role, group) in sorted(self.roles.items()):
            folder = self.folder(tag)
            rows.append({"tag": tag, "experiment_id": folder.name if folder else None, "role": role, "group": group,
                         "reference_deg": self.references.get(tag), "reason": self.reasons.get(tag),
                         "present": folder is not None})
        known = set(self.roles)
        for folder in sorted(self.raw_root.glob("*/*")):
            if folder.is_dir() and folder.name.split("_")[0] not in known:
                rows.append({"tag": folder.name.split("_")[0], "experiment_id": folder.name, "role": "not_registered",
                             "group": "other", "reference_deg": None, "reason": None, "present": True})
        return rows
