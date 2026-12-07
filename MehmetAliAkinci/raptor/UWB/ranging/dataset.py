"""Editable run manifest (config/calibration/runs.csv) and per-run sample loading.

One CSV row per capture and tag-anchor pair. Columns:

run_id          unique, stable identifier
file            capture path relative to raptor/UWB (raw .log/.jsonl preferred over .json)
tag_id, anchor_id
reference       reference distance (number) or empty when unknown
units           m | cm | mm for ``reference``
reference_type  measured | nominal | unknown
condition       open_view | human_obstruction | unknown | other text
use             los_calibration (eligible for fitting) | robustness (non-LOS, evaluation only)
                | evaluate_only (condition unconfirmed, evaluation only) | exclude
setup, antenna_height, orientation, notes   free text; write "unknown" when not recorded

Optional columns, used by field manifests (``runs import-field``):

set_id          anchor set; packets of another set are ignored
stage, round    field-plan stage and repeat number, the unit of held-out evaluation
horizontal_cm, anchor_height_cm, tag_height_cm
                tape measurements. The reference is then the slant range computed from them;
                leave ``reference`` empty, so a corrected height needs editing in one place.

Fitting accepts only rows with use=los_calibration, condition=open_view and a measured or
nominal reference. Ground truth from this file is used for fitting and scoring only; it never
enters the live/replay localization path.
"""
import csv
from dataclasses import dataclass
import math
from pathlib import Path

from communication.capture import CaptureStats, read_packets
from communication.protocol import SequenceTracker

from .base import measurements_from_packet
from .geometry import slant_m

WORKSPACE = Path(__file__).resolve().parents[1]
MANIFEST = WORKSPACE / 'config' / 'calibration' / 'runs.csv'
COLUMNS = ['run_id', 'file', 'tag_id', 'anchor_id', 'reference', 'units', 'reference_type',
           'condition', 'use', 'setup', 'antenna_height', 'orientation', 'notes']
FIELD_COLUMNS = ['set_id', 'stage', 'round', 'horizontal_cm', 'anchor_height_cm', 'tag_height_cm']
UNIT_SCALE = {'m': 1.0, 'cm': 0.01, 'mm': 0.001}
REFERENCE_TYPES = ('measured', 'nominal', 'unknown')
USES = ('los_calibration', 'robustness', 'evaluate_only', 'exclude')


@dataclass
class RunSpec:
    run_id: str
    file: str
    tag_id: int
    anchor_id: int
    reference_m: object  # float or None
    reference_type: str
    condition: str
    use: str
    setup: str = 'unknown'
    antenna_height: str = 'unknown'
    orientation: str = 'unknown'
    notes: str = ''
    reference_text: str = ''
    units: str = 'm'
    set_id: object = None  # int or None, like the fields below
    stage: str = ''
    round: object = None
    horizontal_cm: object = None
    anchor_height_cm: object = None
    tag_height_cm: object = None

    @property
    def path(self):
        path = Path(self.file)
        return path if path.is_absolute() else WORKSPACE / path

    @property
    def fit_eligible(self):
        return (self.use == 'los_calibration' and self.condition == 'open_view'
                and self.reference_type in ('measured', 'nominal') and self.reference_m is not None)

    def row(self):
        return dict(run_id=self.run_id, file=self.file, tag_id=self.tag_id, anchor_id=self.anchor_id,
                    reference=self.reference_text, units=self.units, reference_type=self.reference_type,
                    condition=self.condition, use=self.use, setup=self.setup,
                    antenna_height=self.antenna_height, orientation=self.orientation, notes=self.notes,
                    **{key: '' if getattr(self, key) is None else getattr(self, key) for key in FIELD_COLUMNS})


def _optional(row, key, cast):
    text = (row.get(key) or '').strip()
    return cast(text) if text else None


def _spec(row, line):
    try:
        units = (row.get('units') or 'm').strip()
        if units not in UNIT_SCALE:
            raise ValueError(f'units must be one of {sorted(UNIT_SCALE)}')
        reference_text = (row.get('reference') or '').strip()
        reference_m = None
        if reference_text:
            reference_m = float(reference_text) * UNIT_SCALE[units]
            if not math.isfinite(reference_m) or reference_m <= 0:
                raise ValueError('reference must be positive and finite')
        geometry = {key: _optional(row, key, float) for key in FIELD_COLUMNS[3:]}
        if any(value is not None for value in geometry.values()):
            if reference_text or None in geometry.values():
                raise ValueError('give horizontal_cm, anchor_height_cm and tag_height_cm together, '
                                 'and leave reference empty')
            reference_m = slant_m(**geometry)
            if reference_m <= 0:
                raise ValueError('the antennas cannot coincide')
        reference_type = row['reference_type'].strip()
        if reference_type not in REFERENCE_TYPES:
            raise ValueError(f'reference_type must be one of {REFERENCE_TYPES}')
        if reference_type != 'unknown' and reference_m is None:
            raise ValueError('a measured or nominal reference needs a value')
        use = row['use'].strip()
        if use not in USES:
            raise ValueError(f'use must be one of {USES}')
        spec = RunSpec(run_id=row['run_id'].strip(), file=row['file'].strip(),
                       tag_id=int(row['tag_id']), anchor_id=int(row['anchor_id']),
                       reference_m=reference_m, reference_type=reference_type,
                       condition=row['condition'].strip(), use=use,
                       setup=(row.get('setup') or 'unknown').strip(),
                       antenna_height=(row.get('antenna_height') or 'unknown').strip(),
                       orientation=(row.get('orientation') or 'unknown').strip(),
                       notes=(row.get('notes') or '').strip(), reference_text=reference_text, units=units,
                       set_id=_optional(row, 'set_id', int), stage=(row.get('stage') or '').strip(),
                       round=_optional(row, 'round', int), **geometry)
    except (KeyError, ValueError, AttributeError) as exc:
        raise ValueError(f'manifest line {line}: {exc}') from exc
    if not spec.run_id or not spec.file:
        raise ValueError(f'manifest line {line}: run_id and file are required')
    if spec.use == 'los_calibration' and spec.condition != 'open_view':
        raise ValueError(f'manifest line {line}: los_calibration runs must have condition open_view')
    return spec


def load_manifest(path=MANIFEST):
    with Path(path).open(newline='', encoding='utf-8') as source:
        reader = csv.DictReader(row for row in source if not row.lstrip().startswith('#'))
        missing = set(COLUMNS[:9]) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f'manifest is missing columns: {sorted(missing)}')
        runs = [_spec(row, index) for index, row in enumerate(reader, 2)]
    ids = [run.run_id for run in runs]
    duplicates = sorted({run_id for run_id in ids if ids.count(run_id) > 1})
    if duplicates:
        raise ValueError(f'duplicate run_id in manifest: {duplicates}')
    return runs


def append_run(spec, path=MANIFEST):
    runs = load_manifest(path)
    if any(run.run_id == spec.run_id for run in runs):
        raise ValueError(f'run_id {spec.run_id!r} already exists')
    _spec(spec.row(), 'new')
    with Path(path).open(newline='', encoding='utf-8') as source:
        header = next(csv.reader(line for line in source if not line.lstrip().startswith('#')))
    with Path(path).open('a', newline='', encoding='utf-8') as output:
        csv.DictWriter(output, fieldnames=header, lineterminator='\n', extrasaction='ignore').writerow(spec.row())


class RunData:
    """Packets of one capture, de-duplicated, with the target pair's measurements."""

    def __init__(self, spec):
        self.spec = spec
        self.capture = CaptureStats()
        self.tracker = SequenceTracker()
        self.packets = []
        self.other_tag_packets = 0
        for packet in read_packets(spec.path, self.capture):
            if packet['tag_id'] != spec.tag_id or spec.set_id not in (None, packet.get('set_id')):
                self.other_tag_packets += 1
                continue
            if not self.tracker.update(packet['sequence'], packet['timestamp_ms']):
                continue
            self.packets.append(packet)
        self.statuses = {}
        for packet in self.packets:
            for measurement in measurements_from_packet(packet):
                if measurement.anchor_id == spec.anchor_id:
                    self.statuses[measurement.status] = self.statuses.get(measurement.status, 0) + 1

    def raw_values_m(self):
        values = []
        for packet in self.packets:
            for result in packet['ranges']:
                if result['anchor_id'] == self.spec.anchor_id and result['status'] == 'OK':
                    values.append(result['distance_mm'] / 1000.0)
        return values

    def summary(self):
        return dict(run_id=self.spec.run_id, packets=len(self.packets), statuses=self.statuses,
                    missing_sequences=self.tracker.missing, duplicates=self.tracker.duplicates,
                    sequence_resets=self.tracker.resets, other_tag_packets=self.other_tag_packets,
                    **{'capture_' + key: value for key, value in self.capture.as_dict().items()})
