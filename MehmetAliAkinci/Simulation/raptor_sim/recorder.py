"""One folder per session under logs/sessions/ (local, not in Git).

  config.json      settings, seed, arena, sensor configuration, calibration, camera model
  inputs.jsonl     estimator inputs, the envelope of a fusion session (imu, uwb, control): replay uses only this file
  sensors.jsonl    per sample: truth / healthy (hardware model) / delivered (after faults, null = lost)
  truth.csv        simulator truth (scoring only)     estimates.csv   published poses
  outputs.jsonl    estimator records and decisions     faults.jsonl    fault and anchor events
  metrics.json     written at the end                 camera/         frames, frames.csv, camera.json (optional)
"""
import csv
import json
import time
from pathlib import Path

from . import settings as S
from .metrics import pose_values

ROOT = S.SIM / 'logs' / 'sessions'
TRUTH = ('t_s', 'tag_x_m', 'tag_y_m', 'yaw_deg', 'speed_m_s', 'yaw_rate_dps')


class Recorder:
    def __init__(self, name, config, root=None):
        base = Path(root or ROOT)
        stamp = time.strftime('%Y%m%d_%H%M%S')
        k = 0
        while True:
            self.folder = base / (f'{stamp}_{name}' + (f'_{k}' if k else ''))
            try:
                self.folder.mkdir(parents=True)
                break
            except FileExistsError:
                k += 1
        self.closed = False
        self.write('config.json', config)
        self.files = {n: open(self.folder / f'{n}.jsonl', 'w', encoding='utf-8', newline='\n') for n in ('inputs', 'sensors', 'outputs', 'faults')}
        self.csv_files = {n: open(self.folder / f'{n}.csv', 'w', encoding='utf-8', newline='') for n in ('truth', 'estimates')}
        self.csv = {n: csv.writer(f, lineterminator='\n') for n, f in self.csv_files.items()}
        self.csv['truth'].writerow(TRUTH)
        self.csv['estimates'].writerow(('t_s', 'source', 'status', 'valid', 'x_m', 'y_m', 'heading_deg'))
        self.frames = None

    def write(self, name, document):
        (self.folder / name).write_text(json.dumps(document, ensure_ascii=False, indent=1), encoding='utf-8')

    def line(self, name, record):
        if not self.closed:
            self.files[name].write(json.dumps(record, ensure_ascii=False, separators=(',', ':'), default=str) + '\n')

    def truth(self, t, row):
        if not self.closed:
            self.csv['truth'].writerow((round(t, 4), *(round(v, 6) for v in row)))

    def pose(self, message):
        v = pose_values(message)
        if v and not self.closed:
            self.csv['estimates'].writerow((v[0], message['source'], message['status'], int(v[4]), round(v[1], 5), round(v[2], 5),
                                            '' if v[3] is None else round(v[3], 4)))

    def frame(self, info, jpeg, camera_model):
        if self.closed:
            return
        folder = self.folder / 'camera'
        if self.frames is None:
            folder.mkdir()
            self.write('camera/camera.json', camera_model)
            self.csv_files['frames'] = open(folder / 'frames.csv', 'w', encoding='utf-8', newline='')
            self.frames = csv.writer(self.csv_files['frames'], lineterminator='\n')
            self.frames.writerow(('seq', 't_capture_s', 't_delivered_s', 'file'))
        name = f'{info["seq"]:06d}.jpg'
        (folder / name).write_bytes(jpeg)
        self.frames.writerow((info['seq'], round(info['t'], 4), round(info['deliver_at'], 4), name))

    def close(self, metrics=None):
        if self.closed:
            return
        if metrics is not None:
            self.write('metrics.json', metrics)
        self.closed = True
        for f in (*self.files.values(), *self.csv_files.values()):
            f.close()
