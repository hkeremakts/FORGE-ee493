"""All parameters of acquisition, timing and output, with units. A full copy goes into every session.

Override on the command line with ``--set section.name=value`` (for example ``--set timing.reorder_hold_s=0.2``)
or with ``--params file.json`` holding the same nested structure. Invalid values are refused.
"""
from dataclasses import asdict, dataclass, field, fields, replace
import json
import math


@dataclass(frozen=True)
class TimingParams:
    reorder_hold_s: float = 0.15     # s, events are held this long for time ordering (reorder.py)
    tick_s: float = 0.05             # s, live: no input this long -> tick (releases held events)
    imu_period_s: float = 0.01       # s, IMU read period (100 Hz, as imu_odometry)
    imu_latency_s: float = 0.0       # s, subtracted from the IMU read time. 0: not measured, not corrected
    uwb_latency_s: float = 0.0       # s, subtracted from the UWB receive time. 0: not measured, not corrected
    imu_gap_s: float = 0.05          # s, a larger IMU dt is a gap (counted; the EKF does not integrate over it)
    imu_stale_s: float = 0.5         # s, no IMU sample this long -> IMU stale
    uwb_stale_s: float = 1.0         # s, no UWB packet this long -> UWB stale (as the live map)

    def check(self):
        for f in fields(self):
            value = getattr(self, f.name)
            if not (isinstance(value, (int, float)) and math.isfinite(value) and value >= 0):
                raise ValueError(f'timing.{f.name} must be a finite number >= 0, got {value!r}')
        for name in ('tick_s', 'imu_period_s', 'imu_gap_s', 'imu_stale_s', 'uwb_stale_s'):
            if getattr(self, name) <= 0:
                raise ValueError(f'timing.{name} must be positive')
        if max(self.imu_latency_s, self.uwb_latency_s) >= self.reorder_hold_s:
            raise ValueError('a latency correction must be smaller than timing.reorder_hold_s; '
                             'longer delays are not supported by this version (they would all arrive late)')


@dataclass(frozen=True)
class OutputParams:
    publish_period_s: float = 0.05   # s of data time between IMU/fused messages to the browser
    record_period_s: float = 0.05    # s of data time between IMU/fused estimates in outputs.jsonl
    queue_size: int = 2000           # input events waiting for the estimator thread (20 s of IMU)

    def check(self):
        if not (self.publish_period_s > 0 and self.record_period_s > 0):
            raise ValueError('output periods must be positive')
        if type(self.queue_size) is not int or self.queue_size < 100:
            raise ValueError('output.queue_size must be an integer >= 100')


SECTIONS = {'timing': TimingParams, 'output': OutputParams}


@dataclass(frozen=True)
class FusionConfig:
    timing: TimingParams = field(default_factory=TimingParams)
    output: OutputParams = field(default_factory=OutputParams)

    def check(self):
        for name in SECTIONS:
            getattr(self, name).check()
        return self

    def as_dict(self):
        return asdict(self)


def _convert(old, text):
    """A --set value in the type of the default."""
    if isinstance(old, bool):
        if str(text).lower() in ('1', 'true', 'yes', 'on'):
            return True
        if str(text).lower() in ('0', 'false', 'no', 'off'):
            return False
        raise ValueError(f'{text!r} is not true/false')
    if isinstance(old, int) and not isinstance(old, bool):
        return int(text)
    if isinstance(old, float):
        return float(text)
    if isinstance(old, tuple):
        values = json.loads(text) if isinstance(text, str) else text
        return tuple(values)
    return None if text in (None, '', 'none', 'null') and old is None else str(text)


def from_dict(document, base=None):
    """Apply a nested {section: {name: value}} document to base (default: all defaults)."""
    config = base or FusionConfig()
    if not document:
        return config.check()
    if not isinstance(document, dict):
        raise ValueError('parameters must be an object of sections')
    sections = {}
    for section, values in document.items():
        if section not in SECTIONS:
            raise ValueError(f'unknown parameter section {section!r}; known: {", ".join(SECTIONS)}')
        if not isinstance(values, dict):
            raise ValueError(f'{section} must be an object')
        current = getattr(config, section)
        known = {f.name for f in fields(current)}
        changes = {}
        for name, value in values.items():
            if name not in known:
                raise ValueError(f'unknown parameter {section}.{name}')
            changes[name] = _convert(getattr(current, name), value)
        sections[section] = replace(current, **changes)
    return replace(config, **sections).check()


def apply_overrides(config, assignments):
    """--set section.name=value, several allowed."""
    document = {}
    for assignment in assignments or ():
        key, sep, value = assignment.partition('=')
        section, dot, name = key.strip().partition('.')
        if not sep or not dot:
            raise ValueError(f'--set needs section.name=value, got {assignment!r}')
        document.setdefault(section, {})[name] = value.strip()
    return from_dict(document, config)


def load(path=None, assignments=()):
    config = FusionConfig()
    if path:
        with open(path, encoding='utf-8') as handle:
            config = from_dict(json.load(handle), config)
    return apply_overrides(config, assignments)
