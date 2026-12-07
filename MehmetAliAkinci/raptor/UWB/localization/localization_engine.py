"""One packet in, one position record out. Shared by live serial and offline replay.

Cycle semantics (RAPTOR JSON protocol): each tag report holds one result per anchor of the
set from the same ranging cycle; the protocol parser rejects reports whose OK results are
>= 100 ms older than the report. Each report is solved on its own. A missing or non-OK
anchor is simply absent from that fix: ranges are never carried over from earlier cycles.
(The optional median filter uses earlier cycles of the same pair by design and only emits a
value when the pair is valid in the current cycle.)

Fix status:
- FIX       >= 4 usable anchors, converged, residual RMS <= solver.residual_limit
- DEGRADED  converged, but only 3 usable anchors (flag ``three_anchors``) and/or residual RMS
            above the limit (flag ``high_residual``)
- NO_FIX    fewer than 3 usable anchors, degenerate (collinear/coincident) geometry, or
            solver failure / non-convergence; x and y are null and ``reason`` says why
Out-of-arena estimates are never clamped; they carry ``in_bounds: false`` and the flag
``out_of_bounds``.
"""
from collections import Counter
import math
import time

from communication.protocol import SequenceTracker
from ranging.pipeline import build_pipeline, check_profile, needs_profile
from ranging.profiles import load_profile, resolve_profile_path

from . import linear_least_squares, nonlinear_least_squares, robust_least_squares
from .coordinate_system import SOLVERS
from .geometry_analysis import anchor_geometry, hdop

SOLVER_FUNCTIONS = {'linear': linear_least_squares.solve, 'nls': nonlinear_least_squares.solve,
                    'robust': robust_least_squares.solve}
assert set(SOLVER_FUNCTIONS) == set(SOLVERS)


def resolve_profile(config, range_method, profile_ref=None):
    """Load the calibration profile only when the range method needs one."""
    if not needs_profile(range_method):
        return None
    reference = profile_ref if profile_ref is not None else config.calibration_profile
    path = resolve_profile_path(reference)
    if path is None:
        raise ValueError(f'range method {range_method!r} needs a calibration profile: pass --profile PATH, '
                         'set processing.calibration_profile, or select one with "calib select"')
    return check_profile(range_method, load_profile(path))


class LocalizationEngine:
    def __init__(self, config, range_method=None, solver=None, profile=None):
        self.config = config
        self.range_method = range_method or config.range_method
        self.solver = solver or config.solver
        if self.solver not in SOLVER_FUNCTIONS:
            raise ValueError(f'unknown solver {self.solver!r}; choose one of {", ".join(SOLVERS)}')
        self.profile = profile
        self.pipeline = build_pipeline(self.range_method, profile, config.median_max_gap_s,
                                       config.extrapolation, config.extrapolation_margin)
        self.tracker = SequenceTracker()
        self.stats = Counter()

    def reset(self):
        """Clear filter history and sequence tracking (capture start, serial reconnect)."""
        self.pipeline.reset()
        self.tracker = SequenceTracker()

    def describe(self):
        described = {'range': self.pipeline.describe(), 'solver': self.solver,
                     'calibration_profile': self.profile.profile_id if self.profile else None,
                     'config': self.config.path, 'config_version': self.config.version}
        if self.profile is not None and self.profile.per_link:
            described['calibration_warnings'] = self.profile.height_warnings(self.config)
        return described

    def process_packet(self, packet, source='replay', host_time_utc=None):
        config = self.config
        if packet['tag_id'] != config.tag_id or packet.get('set_id') != config.set_id:
            self.stats['skipped_other_tag_or_set'] += 1
            return None
        resets_before = self.tracker.resets
        if not self.tracker.update(packet['sequence'], packet['timestamp_ms']):
            self.stats['duplicates'] += 1
            return None
        started = time.perf_counter()
        flags = ['device_reset'] if self.tracker.resets != resets_before else []
        measurements = {m.anchor_id: m for m in self.pipeline.process_packet(packet)}
        display = config.display
        anchors_out, used = {}, []
        for anchor_id in sorted(set(measurements) | set(config.anchors)):
            m = measurements.get(anchor_id)
            anchor = config.anchors.get(anchor_id)
            entry = {'status': m.status if m else 'MISSING', 'raw_mm': m.raw_mm if m else None,
                     'raw': display(m.raw_m) if m else None, 'corrected': display(m.value_m) if m else None,
                     'age_ms': (packet['timestamp_ms'] - m.result_ms) & 0xFFFFFFFF if m and m.result_ms is not None else None,
                     'calibration': m.calibration if m else None,
                     'filter_window': m.filter_window if m else None,
                     'flags': list(m.flags) if m else [], 'used': False, 'excluded_reason': None,
                     'residual': None, 'weight': None}
            if self.profile is not None:  # raw output keeps its original fields
                entry.update(calibration_status=m.calibration_status if m else 'unavailable',
                             model_id=m.model_id if m else None)
            if anchor is None:
                reason = 'position_not_measured' if anchor_id in config.unmeasured else 'not_in_config'
            elif not anchor.enabled:
                reason = 'disabled_in_config'
            elif m is None:
                reason = 'missing_from_packet'
            elif m.status != 'OK':
                reason = f'status_{m.status}'
            elif not m.valid or not math.isfinite(m.value_m) or m.value_m <= 0:
                reason = 'no_valid_value'
            elif m.value_m < abs(anchor.z - config.tag_z):
                reason = 'range_shorter_than_height_difference'
            else:
                reason = None
                entry['used'] = True
                used.append((anchor_id, anchor, m))
            entry['excluded_reason'] = reason
            anchors_out[str(anchor_id)] = entry
        record = {'type': 'uwb_fix', 'source': source, 'sequence': packet['sequence'],
                  'device_timestamp_ms': packet['timestamp_ms'], 'host_time_utc': host_time_utc,
                  'tag_id': packet['tag_id'], 'set_id': packet.get('set_id'), 'units': config.display_units,
                  'x': None, 'y': None, 'fix_status': 'NO_FIX', 'reason': None, 'flags': flags,
                  'in_bounds': None, 'anchors_used': [anchor_id for anchor_id, _, _ in used],
                  'range_method': self.range_method, 'solver': self.solver,
                  'calibration_profile': self.profile.profile_id if self.profile else None,
                  'residual_rms': None, 'hdop': None, 'geometry_ratio': None, 'iterations': None,
                  'converged': None, 'anchors': anchors_out, 'config_version': config.version}
        if any('extrapolated' in m.flags for _, _, m in used):
            flags.append('calibration_extrapolated')
        if any('uncalibrated' in m.flags for _, _, m in used):
            flags.append('uncalibrated_anchor')
        result = self._solve(record, used)
        record['solve_ms'] = round((time.perf_counter() - started) * 1000.0, 3)
        self.stats[record['fix_status']] += 1
        return result

    def _no_fix(self, record, reason):
        record['reason'] = reason
        return record

    def _solve(self, record, used):
        config = self.config
        if len(used) < 3:
            return self._no_fix(record, f'fewer_than_3_usable_anchors ({len(used)})')
        points = [(anchor.x, anchor.y, anchor.z) for _, anchor, _ in used]
        ranges = [m.value_m for _, _, m in used]
        geometry = anchor_geometry(points, config.min_geometry_ratio)
        record['geometry_ratio'] = None if geometry['ratio'] is None else round(geometry['ratio'], 6)
        if not geometry['ok']:
            return self._no_fix(record, f"degenerate_geometry ({geometry['reason']})")
        initial = linear_least_squares.solve(points, ranges, config.tag_z)
        if self.solver == 'linear':
            result = initial
        else:
            start = (initial.x, initial.y) if initial.ok else (
                sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))
            result = SOLVER_FUNCTIONS[self.solver](points, ranges, config.tag_z, initial=start,
                                                   huber_threshold=config.huber_threshold,
                                                   max_iterations=config.max_iterations)
        record['iterations'], record['converged'] = result.iterations, result.converged
        if not result.ok:
            return self._no_fix(record, f'solver_failure ({result.message})')
        if not result.converged:
            return self._no_fix(record, f'solver_failure (not converged after {result.iterations} iterations)')
        x, y = result.x, result.y
        residuals = []
        for index, ((anchor_id, anchor, m), r) in enumerate(zip(used, ranges)):
            predicted = math.sqrt((x - anchor.x) ** 2 + (y - anchor.y) ** 2 + (config.tag_z - anchor.z) ** 2)
            residuals.append(predicted - r)
            entry = record['anchors'][str(anchor_id)]
            entry['residual'] = config.display(predicted - r)
            if result.weights is not None:
                entry['weight'] = round(result.weights[index], 4)
        rms = math.sqrt(sum(e * e for e in residuals) / len(residuals))
        dop = hdop(points, x, y, config.tag_z)
        in_bounds = config.in_bounds(x, y)
        record.update(x=config.display(x), y=config.display(y), residual_rms=config.display(rms),
                      hdop=None if dop is None else round(dop, 4), in_bounds=in_bounds, fix_status='FIX')
        if len(used) == 3:
            record['fix_status'] = 'DEGRADED'
            record['flags'].append('three_anchors')
        if rms > config.residual_limit:
            record['fix_status'] = 'DEGRADED'
            record['flags'].append('high_residual')
        if not in_bounds:
            record['flags'].append('out_of_bounds')
        if result.weights is not None:
            downweighted = [anchor_id for (anchor_id, _, _), w in zip(used, result.weights) if w < 1.0]
            if downweighted:
                record['flags'].append('robust_downweighted')
                record['downweighted_anchors'] = downweighted
        return record
