"""Run recorded sensor events through the estimators again, with the same or other algorithm settings.

Only inputs.jsonl enters the estimators. truth.csv is read afterwards, by the scorer.
"""
import csv
import json
from pathlib import Path

from .estimation import EstimatorHost
from .metrics import Scorer, Truth
from .sensors import T0_NS


def load_truth(folder):
    truth = Truth()
    with open(Path(folder) / 'truth.csv', encoding='utf-8') as f:
        rows = csv.reader(f)
        next(rows)
        for r in rows:
            truth.add(*map(float, r))
    return truth


def run(folder, changes=None, keep_poses=False):
    """{'settings', 'phase', 'metrics', 'diagnostics', 'poses'} of one replay. changes: algorithm settings to replace."""
    folder = Path(folder)
    config = json.loads((folder / 'config.json').read_text(encoding='utf-8'))
    settings = {**config['algorithm'], **(changes or {})}
    messages, started = [], []

    def on_pose(message):
        messages.append(message)
    host = EstimatorHost(config['believed_arena'], config['imu_calibration'], settings, on_pose)
    with open(folder / 'inputs.jsonl', encoding='utf-8') as f:
        for line in f:
            event = json.loads(line)
            if changes and 'use_uwb' in changes and event['kind'] == 'control' and event['name'] == 'uwb_fusion':
                continue                                 # the variant decides, not the recorded switch
            host.submit(event)
            if not started and host.phase == 'running':
                started.append((event['t_ns'] - T0_NS) * 1e-9)
    truth = load_truth(folder)
    scorer = Scorer(truth, config['expected_hz'])
    if started:
        scorer.begin(started[0])
    for m in messages:
        scorer.add(m)
    out = {'settings': settings, 'phase': host.phase, 'text': host.core.phase_text, 'metrics': scorer.report(), 'diagnostics': host.diagnostics()}
    if keep_poses:
        out['poses'] = scorer.rows
    return out


def compare(folder, variants):
    result = {name: run(folder, changes) for name, changes in variants.items()}
    (Path(folder) / 'comparison.json').write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    return result
