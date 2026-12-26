"""Webots controller of the RAPTOR robot: scene access, session loop, commands.

One process, strict direction of data:
    scene truth -> SensorSuite (synthesis + faults) -> events -> EstimatorHost (existing algorithms) -> poses
    scene truth -> Truth/Scorer, Recorder, page
EstimatorHost receives sensor events only (raptor_sim/estimation.py checks every one).
Supervisor writes the robot pose only in reset(); driving always goes through the two wheel motors.
"""
import io
import json
import math
import os
import subprocess
import sys
import time
from collections import Counter, deque
from pathlib import Path

import numpy as np
from controller import Supervisor
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from raptor_sim import settings as S  # noqa: E402
from raptor_sim import estimation, faults, metrics, scenarios, sensors  # noqa: E402
from raptor_sim.drive import Drive, WheelOdometry  # noqa: E402
from raptor_sim.recorder import Recorder  # noqa: E402
from raptor_sim.server import Page  # noqa: E402

OVERLAYS = ('grid', 'axes', 'ranges', 'sensors', 'labels', 'waypoints')
SETTLE_S = 1.0
EXPECTED = {'imu': 20.0, 'fused': 20.0}           # fusion output.publish_period_s = 0.05


class Node:
    def __init__(self):
        self.robot = Supervisor()
        self.step_ms = int(self.robot.getBasicTimeStep())
        self.dt = self.step_ms / 1000
        self.arena_name = sys.argv[1] if len(sys.argv) > 1 else S.DEFAULT_ARENA
        self.arena, self.cfg = S.arena(self.arena_name), S.robot()
        self.me = self.robot.getSelf()
        dev = self.robot.getDevice
        self.acc, self.gyro, self.camera = dev('accelerometer'), dev('gyro'), dev('camera')
        self.motors = [dev('left wheel motor'), dev('right wheel motor')]
        self.encoders = [dev('left wheel sensor'), dev('right wheel sensor')]
        for d in (self.acc, self.gyro, *self.encoders):
            d.enable(self.step_ms)
        for m in self.motors:
            m.setPosition(math.inf)
            m.setVelocity(0)
        get = self.robot.getFromDef
        self.anchor_nodes = {k: {n: get(d) for n, d in (('base', f'ANCHOR_{k}'), ('mast', f'A{k}_MAST'), ('pole', f'A{k}_POLE'),
                             ('module', f'A{k}_MODULE'), ('led', f'A{k}_LED'), ('label', f'DBG_LABEL_A{k}'))} for k in range(1, 5)}
        self.lines = {k: (get(f'DBG_RANGE_{k}'), get(f'RANGE_{k}_GEO'), get(f'RANGE_{k}_MAT')) for k in range(1, 5)}
        self.dbg = {'grid': get('DBG_GRID'), 'axes': get('DBG_AXES'), 'sensors': get('DBG_SENSORS'), 'waypoints': get('DBG_WAYPOINTS')}
        self.target, self.rig, self.contact = get('TARGET'), get('PHOTO_RIG'), get('WHEEL_CONTACT')
        self.eye = eye = self.robot.getFromDevice(self.camera._tag)
        for node in (*self.dbg.values(), *(v[0] for v in self.lines.values()), *(a['label'] for a in self.anchor_nodes.values())):
            node.setVisibility(eye, False)               # analysis graphics never enter the onboard image
        self.camera_model = S.camera_model(self.cfg)
        self.drive, self.sensor_config, self.seed = Drive(), sensors.default_config(), int(os.environ.get('RAPTOR_SEED', 42))
        self.algorithm, self.faults = dict(estimation.DEFAULTS), faults.FaultSet()
        self.show, self.presentation, self.record_camera, self.target_on = {'labels', 'waypoints'}, False, False, True
        self.paused, self.message, self.photo_id = False, '', 0
        self.page, self.recorder, self.host, self.scenario, self.last_result, self.compare_job = None, None, None, None, None, None
        self.jpeg_wall = 0.0
        self.step_once()
        self.home = {k: list(self.arena['anchors'][k]) for k in range(1, 5)}
        self.anchors_reset()
        self.apply_overlays()
        self.reset()

    # ---- scene
    def step_once(self):
        if self.robot.step(self.step_ms) == -1:
            self.close_session()
            sys.exit(0)

    def pose(self):
        p, r = np.array(self.me.getPosition()), np.array(self.me.getOrientation()).reshape(3, 3)
        return p, r, math.degrees(math.atan2(r[1, 0], r[0, 0]))

    def place_anchor(self, k, xyz):
        x, y, z = (float(c) for c in xyz)
        (x0, x1), (y0, y1) = self.arena['room']['x'], self.arena['room']['y']
        if not (x0 < x < x1 and y0 < y < y1 and 0.1 <= z <= 2.5):
            raise ValueError('anchor konumu oda içinde ve 0.1–2.5 m yükseklikte olmalı')
        n, face = self.anchor_nodes[k], [0, 0, 1, math.atan2(-y, -x)]
        n['base'].getField('translation').setSFVec3f([x, y, 0])
        n['mast'].getField('translation').setSFVec3f([0, 0, z / 2])
        n['pole'].getField('height').setSFFloat(z)
        n['module'].getField('translation').setSFVec3f([0, 0, z])
        n['module'].getField('rotation').setSFRotation(face)
        n['label'].getField('rotation').setSFRotation(face)
        self.physical[k] = [x, y, z]
        self.place_labels()

    def place_labels(self):
        for k, n in self.anchor_nodes.items():
            x, y, z = self.physical[k]
            n['label'].getField('translation').setSFVec3f([x, y, z if self.visible('labels') else -50])

    def anchors_reset(self):
        self.physical, self.believed, self.disabled = dict(self.home), dict(self.home), set()
        for k in range(1, 5):
            self.place_anchor(k, self.home[k])
            self.set_led(k)

    def set_led(self, k):
        self.anchor_nodes[k]['led'].getField('emissiveColor').setSFColor([.9, .1, .1] if k in self.disabled else [.1, .9, .25])

    def visible(self, name):
        return name in self.show and not self.presentation

    def apply_overlays(self):
        for name in ('grid', 'axes', 'waypoints'):
            self.dbg[name].getField('translation').setSFVec3f([0, 0, 0 if self.visible(name) else -50])
        if not self.visible('sensors'):
            self.dbg['sensors'].getField('translation').setSFVec3f([0, 0, -50])
        if not self.visible('ranges'):
            for node, _, _ in self.lines.values():
                node.getField('translation').setSFVec3f([0, 0, -50])
        self.place_labels()

    def follow_overlays(self, p, r):
        if self.visible('sensors'):
            self.dbg['sensors'].getField('translation').setSFVec3f(p.tolist())
            self.dbg['sensors'].getField('rotation').setSFRotation(S.axis_angle(r))
        if self.visible('ranges'):
            tag = p + r @ np.array(self.cfg['mounts']['tag'])
            for k, (node, geo, material) in self.lines.items():
                d = np.array(self.physical[k]) - tag
                n = float(np.linalg.norm(d))
                node.getField('translation').setSFVec3f((tag + d / 2).tolist())
                axis = np.cross([0, 0, 1], d / n)
                s = float(np.linalg.norm(axis))
                node.getField('rotation').setSFRotation([*(axis / s).tolist(), math.atan2(s, d[2] / n)] if s > 1e-6 else [0, 0, 1, 0])
                geo.getField('height').setSFFloat(n)
                off = k in self.disabled or bool(self.faults.active(self.t, 'uwb', 'disable', k))
                bad = off or any(f.type in ('bias', 'ramp', 'nlos', 'outlier', 'noise') for f, _ in self.faults.active(self.t, 'uwb', None, k))
                colour = [.85, .08, .08] if bad else [.95, .55, .08]
                for field in ('baseColor', 'emissiveColor'):
                    material.getField(field).setSFColor(colour)
                material.getField('transparency').setSFFloat(.8 if off else .15)

    def move_target(self, p):
        path, speed = self.arena['target']['path'], self.arena['target']['speed']
        here = self.target.getField('translation').getSFVec3f()
        if not self.target_on or math.dist(here[:2], p[:2]) < 0.7:
            return
        goal = path[self.target_i % len(path)]
        d = [goal[0] - here[0], goal[1] - here[1]]
        n, reach = math.hypot(*d), speed * self.dt * 4
        if n <= reach:
            self.target_i += 1
            return
        self.target.getField('translation').setSFVec3f([here[0] + d[0] / n * reach, here[1] + d[1] / n * reach, 0])
        self.target.getField('rotation').setSFRotation([0, 0, 1, math.atan2(d[1], d[0])])

    # ---- session
    def reset(self, name='manual'):
        """New session: robot back at its start pose, everything seeded again. The only place that sets the robot pose."""
        self.close_session()
        x, y, yaw = self.arena['start']
        for m in self.motors:
            m.setVelocity(0)
        self.me.getField('translation').setSFVec3f([x, y, 0])
        self.me.getField('rotation').setSFRotation([0, 0, 1, math.radians(yaw)])
        # A fresh Webots process repeats exactly. A later session of the same process settles about 0.04 mm away.
        for _ in range(3):
            for wheel in ('LEFT_WHEEL', 'RIGHT_WHEEL'):
                self.me.getFromProtoDef(wheel).getParentNode().setJointPosition(0.0)
            self.me.getField('translation').setSFVec3f([x, y, 0])
            self.me.getField('rotation').setSFRotation([0, 0, 1, math.radians(yaw)])
            self.me.resetPhysics()
            self.step_once()
        for m in self.motors:                            # setJointPosition left them in position control
            m.setPosition(math.inf)
            m.setVelocity(0)
        self.target.getField('translation').setSFVec3f([*self.arena['target']['path'][0], 0])
        self.target_i, self.epoch, self.t, self.steps = 1, self.robot.getTime(), 0.0, 0
        self.name, self.started, self.seq = name, False, 0
        self.faults.calibration_end, self.faults._active = None, set()
        self.suite = sensors.SensorSuite(self.sensor_config, self.seed, self.faults)
        self.period_steps = max(1, round(1000 / self.sensor_config['camera']['rate_hz'] / self.step_ms))
        self.camera.enable(self.period_steps * self.step_ms) if self.sensor_config['camera']['enabled'] else self.camera.disable()
        self.truth = metrics.Truth()
        self.scorer = metrics.Scorer(self.truth, {**EXPECTED, 'uwb': self.sensor_config['uwb']['rate_hz']})
        self.alarms, self.log, self.moves = metrics.Alarms(), deque(maxlen=60), []
        self.counts, self.lost, self.delivered_at = Counter(), Counter(), {}
        self.acc_buffer, self.gyro_buffer, self.frames, self.camera_steps = [], [], [], 0
        self.drive.reset()
        self.wheels = WheelOdometry(x, y, yaw)
        self.trail = {k: deque(maxlen=3000) for k in ('truth', 'uwb', 'imu', 'fused')}
        self.scorecard, self.window, self.host, self.scenario, self.action_done = None, None, None, None, False
        self.slipping = None

    def close_session(self):
        r = self.recorder
        if r is None or r.closed:
            return
        report = self.final_report()
        r.close(report)
        self.last_result = {'folder': r.folder.name, 'metrics': report}
        self.recorder = None

    def final_report(self):
        windows = []
        for f in self.faults.items:
            w = f.window(self.faults.calibration_end)
            if w and f.enabled and w[0] < self.t:
                windows.append({'id': f.id, 'label': f'{f.sensor}/{f.type} {f.target}', 'start': round(w[0], 3), 'end': None if math.isinf(w[1]) else round(w[1], 3)})
        windows += self.moves
        return {**self.scorer.report(), 'faults': metrics.fault_report(self.scorer, windows, self.alarms.items),
                'rates_hz': self.rates(), 'lost_samples': dict(self.lost), 'phase': None if self.host is None else self.host.phase,
                'phase_text': '' if self.host is None else self.host.core.phase_text, 'scenario': self.scenario,
                'control_source': self.drive.nav_source if self.drive.waypoints else 'timed or manual commands',
                'diagnostics': None if self.host is None else self.host.diagnostics()}

    def rates(self):
        return {k: round(n / max(self.t, self.dt), 2) for k, n in self.counts.items()}

    def begin(self, x=None, y=None, yaw=None, mode='manual'):
        """Start the estimators (30 s start-up calibration at rest) and the recording."""
        a = self.arena['start']
        calibration = sensors.imu_calibration(self.suite.config)
        document = estimation.arena_document(self.arena, self.cfg['mounts']['tag'][2], self.believed)
        self.host = estimation.EstimatorHost(document, calibration, self.algorithm, self.on_pose, self.on_output)
        self.active_algorithm = dict(self.host.settings)
        self.recorder = Recorder(self.name, {
            'schema': 'raptor-webots-session/1', 'name': self.name, 'scenario': self.scenario, 'arena': self.arena_name, 'seed': self.seed,
            'algorithm': self.active_algorithm, 'sensors': self.suite.config, 'imu_calibration': calibration, 'imu_hardware': self.suite.hw,
            'believed_arena': document, 'physical_anchors': self.physical, 'faults': self.faults.document(self.t), 'robot': self.cfg,
            'camera': self.camera_model, 'expected_hz': self.scorer.expected, 'reference_point': 'tag antenna'})
        self.send(estimation.start_event(self.next_seq(), self.now_ns(), a[0] if x is None else x, a[1] if y is None else y,
                                         a[2] if yaw is None else yaw, mode))
        self.started = True

    def next_seq(self):
        self.seq += 1
        return self.seq

    def now_ns(self):
        return sensors.T0_NS + round(self.t * 1e9)

    def send(self, event):
        self.recorder.line('inputs', event)
        self.host.submit(event)

    def on_pose(self, message):
        self.scorer.add(message)
        self.alarms.pose(message)
        if self.recorder is not None:
            self.recorder.pose(message)
        v = metrics.pose_values(message)
        if v and self.host_phase == 'running' or v and message['source'] == 'uwb':
            self.trail[message['source']].append((round(v[0], 2), round(v[1], 3), round(v[2], 3)))

    def on_output(self, record):
        self.alarms.output(self.t, record)
        if self.recorder is not None:
            self.recorder.line('outputs', record)

    @property
    def host_phase(self):
        return 'idle' if self.host is None else self.host.phase

    def note(self, name, **info):
        record = {'t_s': round(self.t, 3), 'event': name, **info}
        self.log.append(record)
        if self.recorder is not None:
            self.recorder.line('faults', record)

    # ---- one simulation step
    def tick(self):
        self.step_once()
        self.steps += 1
        self.t = round(self.robot.getTime() - self.epoch, 6)
        t = self.t
        p, r, yaw = self.pose()
        velocity = self.me.getVelocity()
        tag = p + r @ np.array(self.cfg['mounts']['tag'])
        speed = velocity[0] * r[0, 0] + velocity[1] * r[1, 0] + velocity[2] * r[2, 0]
        row = (float(tag[0]), float(tag[1]), yaw, float(speed), math.degrees(velocity[5]))
        self.truth.add(t, *row)
        for name, info in self.faults.transitions(t):
            self.note(name, **info)
        friction = self.faults.active(t, 'encoder', 'slip')
        friction = friction[-1][0].magnitude if friction else self.cfg['physics']['wheel_friction']
        if friction != self.slipping:
            self.contact.getField('coulombFriction').setMFFloat(0, friction)
            self.slipping = friction
        self.sense(t, tag)
        self.recorder and self.recorder.truth(t, row)
        if self.host_phase == 'running' and self.faults.calibration_end is None:
            self.faults.calibration_end = t
            self.scorer.begin(t)
            self.note('calibration_done')
        self.run_scenario(t)
        nav = {'encoder': self.wheels.pose, 'truth': lambda: (row[0], row[1], yaw), 'fused': self.fused_pose}[self.drive.nav_source]()
        for motor, w in zip(self.motors, self.drive.step(t, self.dt, time.monotonic(), nav)):
            motor.setVelocity(w)
        if self.steps % 4 == 0:
            self.move_target(p)
            self.follow_overlays(p, r)
        if self.steps % 20 == 0:
            self.trail['truth'].append((round(t, 2), round(row[0], 3), round(row[1], 3)))

    def fused_pose(self):
        m = None if self.host is None else self.host.poses.get('fused')
        if not m or m['pose'] is None or self.t - m['t'] > 0.5:
            return None
        return m['pose']['x'], m['pose']['y'], math.degrees(m['pose']['heading'])

    def sense(self, t, tag):
        s, active = self.suite, self.host is not None

        def store(sample):
            kind = sample['kind']
            event = sample.pop('event', None)
            if sample['delivered'] is None:
                self.lost[kind] += 1
            else:
                self.counts[kind] += 1
                self.delivered_at[kind] = t
            self.last[kind] = sample
            if self.recorder is not None:
                self.recorder.line('sensors', sample)
            return event
        # The samples since the last IMU instant are averaged (anti-alias, like the sensor's own low-pass).
        self.acc_buffer.append(self.acc.getValues())
        self.gyro_buffer.append(self.gyro.getValues())
        if s.clock['imu'].due(t):
            mean = lambda b: [float(v) for v in np.mean(b, axis=0)]
            event = store(s.imu(t, mean(self.acc_buffer), mean(self.gyro_buffer)))
            self.acc_buffer, self.gyro_buffer = [], []
            if event and active:
                self.send(event)
        if s.clock['uwb'].due(t):
            sample = s.uwb(t, tag.tolist(), self.physical, self.disabled)
            self.scorer.add_ranges(sample)
            store(sample)
        for event in s.arrived(t):
            if active:
                self.send(event)
        if s.clock['encoder'].due(t):
            sample = s.encoder(t, *(e.getValue() for e in self.encoders))
            store(sample)
            self.wheels.update(sample['delivered'])
        if s.config['camera']['enabled']:
            self.camera_steps += 1
            if self.camera_steps % self.period_steps == 0:
                info = s.camera(t)
                if info is not None and info['deliver_at'] is None:
                    self.lost['camera'] += 1
                elif info is not None:
                    wanted = self.record_camera and self.recorder is not None or self.page is not None and time.monotonic() - self.jpeg_wall > 0.08
                    self.frames.append((info, self.encode() if wanted else None))
                    if wanted:
                        self.jpeg_wall = time.monotonic()
            while self.frames and self.frames[0][0]['deliver_at'] <= t + 1e-9:
                info, jpeg = self.frames.pop(0)
                self.counts['camera'] += 1
                self.delivered_at['camera'] = t
                if jpeg and self.page is not None:
                    self.page.jpeg = jpeg
                if jpeg and self.record_camera and self.recorder is not None:
                    self.recorder.frame(info, jpeg, self.camera_model)

    last = {}

    def image(self):
        raw = self.camera.getImage()
        return None if raw is None else Image.frombytes('RGB', (self.camera.getWidth(), self.camera.getHeight()), raw, 'raw', 'BGRX')

    def encode(self):
        picture = self.image()
        if picture is None:
            return None
        out = io.BytesIO()
        picture.save(out, 'JPEG', quality=85)
        return out.getvalue()

    # ---- scenarios
    def start_scenario(self, key):
        if key not in scenarios.SCENARIOS:
            raise ValueError(f'senaryo yok: {key}')
        spec = scenarios.SCENARIOS[key]
        self.faults.clear()
        for f in spec['faults']:
            self.faults.add(**f)
        self.anchors_reset()
        self.algorithm = {**estimation.DEFAULTS, **spec['settings']}
        self.reset(key)
        self.scenario = key

    def run_scenario(self, t):
        if self.scenario is None:
            return
        if not self.started and t >= SETTLE_S:
            self.begin()
        base, spec = self.faults.calibration_end, scenarios.SCENARIOS[self.scenario]
        if base is None:
            if self.host_phase == 'failed' or t > 60:
                self.finish('Senaryo başlatılamadı: ' + (self.host.core.phase_text if self.host else ''))
            return
        if self.drive.program_t0 is None:
            self.drive.start_program(spec['program'], t)
        action = spec['action']
        if action and not self.action_done and t >= base + action['t']:
            self.action_done = True
            if action['type'] == 'estop':
                self.drive.emergency(True)
                self.note('estop')
            else:
                k = action['anchor']
                self.move_anchor(k, [a + b for a, b in zip(self.physical[k], action['delta'])], action['sync'])
        if t >= base + self.drive.program_length() + 0.5:
            self.finish(f'{self.scenario} tamamlandı')

    def finish(self, text):
        key, folder = self.scenario, self.recorder.folder if self.recorder else None
        self.close_session()
        self.message, self.host_keep = text, True
        for m in self.motors:
            m.setVelocity(0)
        self.scenario = None
        self.finished = key
        if folder and scenarios.SCENARIOS[key]['compare']:
            self.compare_job = subprocess.Popen([sys.executable, str(S.SIM / 'scripts' / 'replay.py'), str(folder), '--scenario', key],
                                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.compare_folder = folder
        self.host = None

    finished = None

    def move_anchor(self, k, xyz, sync):
        k = int(k)
        if k not in self.physical:
            raise ValueError('anchor 1–4 olmalı')
        self.place_anchor(k, xyz)
        moved = {'id': f'A{k}', 'label': f'A{k} taşındı' + (' (senkron)' if sync else ' (yalnız fiziksel)'), 'start': round(self.t, 3), 'end': None}
        if sync:
            self.believed[k] = list(self.physical[k])
            if self.host is not None:
                self.send(estimation.control(self.next_seq(), self.now_ns(), 'uwb_ins_arena',
                                             estimation.arena_document(self.arena, self.cfg['mounts']['tag'][2], self.believed)))
        elif self.host is not None:
            self.moves.append(moved)
        self.note('anchor_moved', anchor=k, physical=self.physical[k], believed=self.believed[k], synchronised=bool(sync))

    # ---- photos
    def photo(self, group, view, file):
        v = S.load_yaml(S.SIM / 'configs' / 'viewpoints.yaml')[group][view]
        before = self.show, self.presentation
        self.show, self.presentation = set(v['show']), False
        self.apply_overlays()
        eye, aim = np.array(v['eye'], float), np.array(v['aim'], float)
        if v.get('frame') == 'robot':
            p, r, _ = self.pose()
            eye, aim = p + r @ eye, p + r @ aim
        self.photo_id += 1
        Path(file).parent.mkdir(parents=True, exist_ok=True)
        self.rig.getField('customData').setSFString(json.dumps({
            'id': self.photo_id, 'position': eye.tolist(), 'rotation': S.look_at(eye, aim), 'fov': v['fov'], 'file': str(file)}))
        ok = None
        for _ in range(60):
            self.tick()
            answer = json.loads(self.rig.getField('customData').getSFString() or '{}')
            if answer.get('done') == self.photo_id:
                ok = answer['ok']
                break
        self.show, self.presentation = before
        self.apply_overlays()
        if not ok:
            raise ValueError('fotoğraf kaydedilemedi')
        return {'file': str(file)}

    # ---- page
    def execute(self, c):
        cmd = c.pop('cmd')
        action = getattr(self, 'cmd_' + cmd, None)
        if action is None:
            raise ValueError(f'bilinmeyen komut {cmd!r}')
        return action(**c)

    def cmd_start(self, x=None, y=None, yaw=None, mode='manual'):
        self.reset()
        while self.t < SETTLE_S:
            self.tick()
        self.begin(x, y, yaw, mode)
        return {'text': 'Kalibrasyon başladı: robot 30 s sabit kalmalı.'}

    def cmd_stop(self):
        self.drive.stop()
        folder = self.recorder.folder if self.recorder else None
        self.scenario = None
        self.close_session()
        self.host = None
        return {'text': f'Oturum kapandı: {folder.name}' if folder else 'Robot durduruldu.'}

    def cmd_reset(self):
        self.anchors_reset()
        self.reset()

    def cmd_halt(self):
        self.drive.stop()

    def cmd_estop(self, on=True):
        self.drive.emergency(on)
        self.note('estop' if on else 'estop_released')

    def cmd_pause(self, on=True):
        self.paused = bool(on)

    def cmd_speed(self, fast=False):
        self.robot.simulationSetMode(Supervisor.SIMULATION_MODE_FAST if fast else Supervisor.SIMULATION_MODE_REAL_TIME)

    def cmd_drive(self, v=0.0, w=0.0):
        if self.drive.estop:
            raise ValueError('Acil durdurma etkin; önce kaldırın.')
        if self.host is not None and self.host_phase not in ('running', 'failed') and (v or w):
            raise ValueError('Kalibrasyon sürüyor: robot sabit kalmalı.')
        if self.scenario:
            raise ValueError('Senaryo çalışıyor; önce durdurun.')
        self.drive.command_manual(v, w, time.monotonic())

    def cmd_waypoints(self, source='encoder', speed=0.25):
        if self.drive.estop or self.scenario or self.host is not None and self.host_phase not in ('running', 'failed'):
            raise ValueError('Şu anda rota başlatılamaz (acil durdurma, kalibrasyon veya senaryo).')
        self.drive.start_waypoints(self.arena['waypoints'], source, speed)
        return {'text': 'TEST MODU: sürüş ground truth kullanıyor; kestirim sonucu değildir.' if source == 'truth' else 'Rota başladı.'}

    def cmd_scenario(self, id):
        self.start_scenario(id)
        return {'text': f'{id} başladı.'}

    def cmd_algorithm(self, **changes):
        if self.scenario:
            raise ValueError('Senaryo çalışıyor; ayar değiştirilemez.')
        new = estimation.check_settings({**self.algorithm, **changes})
        self.algorithm = new
        if self.host is None:
            return {'text': 'Ayar kaydedildi; bir sonraki başlatmada geçerli.', 'restart': False}
        if set(changes) == {'use_uwb'}:
            self.send(estimation.control(self.next_seq(), self.now_ns(), 'uwb_fusion', {'enabled': new['use_uwb']}))
            self.active_algorithm['use_uwb'] = new['use_uwb']
            return {'text': 'UWB girişi hemen değiştirildi (filtre sıfırlanmadı).', 'restart': False}
        return {'text': 'Bu değişiklik filtrenin sıfırlanmasını gerektirir: yeniden başlatın.', 'restart': True}

    def cmd_sensors(self, **changes):
        merged = {k: {**v, **changes.get(k, {})} for k, v in self.sensor_config.items()}
        if set(changes) - set(merged):
            raise ValueError('bilinmeyen sensör')
        self.sensor_config = sensors.check_config(merged)
        return {'text': 'Sensör ayarı kaydedildi; bir sonraki başlatmada geçerli.', 'restart': self.host is not None}

    def cmd_seed(self, value):
        self.seed = int(value)

    def cmd_fault_add(self, **spec):
        return {'id': self.faults.add(**spec).id}

    def cmd_fault_toggle(self, id, enabled):
        self.faults.set_enabled(id, enabled)

    def cmd_faults_clear(self):
        self.faults.clear()
        self.disabled.clear()
        for k in range(1, 5):
            self.set_led(k)
        self.note('faults_cleared')
        return {'text': 'Tüm hatalar temizlendi. Taşınan anchorlar için "Anchorları sıfırla" kullanın.'}

    def cmd_anchor_move(self, id, x, y, z, sync=False):
        self.move_anchor(id, [x, y, z], sync)

    def cmd_anchor_enable(self, id, enabled):
        k = int(id)
        self.disabled.discard(k) if enabled else self.disabled.add(k)
        self.set_led(k)
        self.note('anchor_enabled' if enabled else 'anchor_disabled', anchor=k)

    def cmd_anchors_reset(self):
        for k in range(1, 5):
            if self.physical[k] != self.home[k] or self.believed[k] != self.home[k]:
                self.move_anchor(k, self.home[k], True)

    def cmd_overlay(self, name, on):
        if name not in OVERLAYS:
            raise ValueError('bilinmeyen gösterim')
        self.show.add(name) if on else self.show.discard(name)
        self.apply_overlays()

    def cmd_presentation(self, on):
        self.presentation = bool(on)
        self.apply_overlays()

    def cmd_target(self, on):
        self.target_on = bool(on)

    def cmd_record_camera(self, on):
        self.record_camera = bool(on)

    def cmd_snapshot(self):
        picture = self.image()
        if picture is None:
            raise ValueError('kamera görüntüsü yok')
        file = S.SIM / 'outputs' / 'snapshots' / f'camera_{time.strftime("%Y%m%d_%H%M%S")}_{self.steps}.png'
        file.parent.mkdir(parents=True, exist_ok=True)
        picture.save(file)
        file.with_suffix('.json').write_text(json.dumps({'t_s': self.t, **self.camera_model}, indent=1), encoding='utf-8')
        return {'text': f'Kaydedildi: outputs/snapshots/{file.name}'}

    def cmd_photo(self, view):
        group = 'robot' if view in ('front', 'perspective', 'sensors', 'rear') else self.arena_name
        file = S.SIM / 'outputs' / 'snapshots' / f'{view}_{time.strftime("%Y%m%d_%H%M%S")}.png'
        self.photo(group, view, file)
        return {'text': f'Kaydedildi: outputs/snapshots/{file.name}'}

    def static(self):
        return {'arena': self.arena, 'arena_name': self.arena_name, 'camera': self.camera_model, 'robot': self.cfg,
                'fault_catalog': faults.catalog_document(), 'scenarios': scenarios.document(), 'overlays': OVERLAYS,
                'estimators': [':'.join(p) for p in estimation.pairs()], 'not_available': estimation.NOT_AVAILABLE,
                'imu_hardware': sensors.hardware(), 'default_algorithm': estimation.DEFAULTS}

    def update_state(self):
        t = self.t
        if self.compare_job is not None and self.compare_job.poll() is not None:
            file = self.compare_folder / 'comparison.json'
            if file.is_file() and self.last_result:
                self.last_result['comparison'] = {k: {s: m['numeric'] for s, m in v['metrics']['sources'].items()}
                                                  for k, v in json.loads(file.read_text(encoding='utf-8')).items()}
            self.compare_job = None
        if self.host is not None and self.steps - self.scored > 200:
            self.scored = self.steps
            self.scorecard, self.window = self.scorer.report(rests=False), self.scorer.report(5.0)
        poses = {}
        for s in ('uwb', 'imu', 'fused'):
            m = None if self.host is None else self.host.poses.get(s)
            v = metrics.pose_values(m) if m else None
            poses[s] = None if m is None else {'status': m['status'], 'reason': m.get('reason'), 'age_s': round(t - m['t'], 3),
                                               'x': v and v[1], 'y': v and v[2], 'heading': v and v[3], 'valid': bool(v and v[4])}
        true = self.truth.rows[-1] if self.truth.rows else None
        limit = {'imu': .1, 'uwb': 1.0, 'encoder': .2, 'camera': .5}
        self.page.state = {
            't': round(t, 2), 'name': self.name, 'phase': self.host_phase, 'phase_text': self.host.core.phase_text if self.host else '',
            'calibration_end': self.faults.calibration_end, 'scenario': self.scenario, 'message': self.message, 'paused': self.paused,
            'truth': true and dict(zip(('x', 'y', 'yaw', 'speed', 'rate'), (round(v, 4) for v in true))), 'poses': poses,
            'trail': {k: list(v)[-1500:] for k, v in self.trail.items()},
            'link': {k: t - self.delivered_at.get(k, -9) < v for k, v in limit.items()}, 'rates': self.rates(), 'lost': dict(self.lost),
            'last': {k: {n: v[n] for n in ('truth', 'healthy', 'delivered')} for k, v in self.last.items()},
            'anchors': {k: {'physical': self.physical[k], 'believed': self.believed[k], 'enabled': k not in self.disabled} for k in self.physical},
            'drive': {'mode': self.drive.mode, 'estop': self.drive.estop, 'v': round(self.drive.v, 3), 'w': round(self.drive.w, 3),
                      'waypoint': self.drive.index, 'source': self.drive.nav_source},
            'algorithm': self.algorithm, 'active_algorithm': self.active_algorithm if self.host else None,
            'diagnostics': self.host.diagnostics() if self.host else None, 'sensors': self.sensor_config, 'seed': self.seed,
            'faults': self.faults.document(t), 'log': list(self.log)[-25:], 'metrics': self.scorecard, 'window': self.window,
            'recording': self.recorder.folder.name if self.recorder else None, 'record_camera': self.record_camera,
            'last_result': self.last_result, 'comparing': self.compare_job is not None,
            'show': sorted(self.show), 'presentation': self.presentation, 'target': self.target_on}

    scored, active_algorithm = 0, None

    def serve(self, port):
        self.page = Page(port)
        self.page.static = self.static()
        print(f'RAPTOR kontrol paneli: http://127.0.0.1:{self.page.port}/', flush=True)
        updated = 0.0
        while True:
            self.page.handle(self.execute)
            if self.paused:
                time.sleep(0.02)
            else:
                self.tick()
            if time.monotonic() - updated > 0.1:
                updated = time.monotonic()
                self.update_state()


def main():
    node = Node()
    task = os.environ.get('RAPTOR_TASK')
    if not task:
        return node.serve(int(os.environ.get('RAPTOR_PORT', 8095)))
    sys.path.insert(0, str(S.SIM / 'scripts'))
    try:
        import webots_tasks
        webots_tasks.run(node, json.loads(task))
        code = 0
    except Exception:                      # reported in the console and by the exit status of the run
        import traceback
        traceback.print_exc()
        code = 1
    node.close_session()
    node.robot.simulationQuit(code)
    node.robot.step(node.step_ms)


if __name__ == '__main__':
    main()
