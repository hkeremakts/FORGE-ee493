"""Work done inside Webots by the controller in batch mode (RAPTOR_TASK). Not started directly: see run_sim.run_task."""
import json
import math
from pathlib import Path

import numpy as np

from raptor_sim import settings as S


def drive_for(node, segments, extra=0.5):
    node.drive.start_program(segments, node.t)
    end = node.t + node.drive.program_length() + extra
    while node.t < end:
        node.tick()


def settle(node, seconds=1.0):
    end = node.t + seconds
    while node.t < end:
        node.tick()


def physics(node, out):
    """Robot, camera and sensor geometry checks from the scene itself."""
    r = {}
    node.target_on = False
    node.reset()
    settle(node, 2.0)
    p, R, yaw = node.pose()
    cam = node.eye
    r['camera_height_m'] = cam.getPosition()[2]
    r['camera_axis_z'] = float(np.array(cam.getOrientation()).reshape(3, 3)[2, 0])
    r['tag_height_m'] = float((p + R @ np.array(node.cfg['mounts']['tag']))[2])
    r['tilt_deg'] = math.degrees(math.acos(min(1.0, R[2, 2])))
    r['rest_acc'] = node.last['imu']['truth']['acc_m_s2']
    r['rest_gyro_dps'] = node.last['imu']['truth']['gyro_dps']
    r['ranges_true'] = node.last['uwb']['truth']
    tag = p + R @ np.array(node.cfg['mounts']['tag'])
    r['ranges_geometry'] = {str(k): math.dist(tag, node.anchor_nodes[k]['module'].getPosition()) for k in range(1, 5)}
    heights = []
    for name, segments in (('forward_1m', [(4.0, .25, 0)]), ('backward', [(4.0, -.25, 0)]), ('left_90', [(math.pi / 2 / .6, 0, .6)]),
                           ('right_90', [(math.pi / 2 / .6, 0, -.6)]), ('left_360', [(2 * math.pi / .8, 0, .8)]), ('curve', [(4.0, .25, .5)]),
                           ('fast_1.2m', [(2.0, .6, 0)])):
        node.reset()
        settle(node)
        a, _, y0 = node.pose()
        e0, turned, last, peak_rate = [e.getValue() for e in node.encoders], 0.0, y0, 0.0
        node.drive.start_program(segments, node.t)
        end, peak_ax, peak_tilt = node.t + node.drive.program_length() + 1.0, 0.0, 0.0
        while node.t < end:
            node.tick()
            q, R, y = node.pose()
            turned, last = turned + S.wrap_deg(y - last), y
            peak_ax = max(peak_ax, node.last['imu']['truth']['acc_m_s2'][0], key=abs)
            peak_rate = max(peak_rate, node.last['imu']['truth']['gyro_dps'][2], key=abs)
            peak_tilt = max(peak_tilt, math.degrees(math.acos(min(1.0, R[2, 2]))))
            heights.append(node.eye.getPosition()[2])
        c, s = math.cos(math.radians(y0)), math.sin(math.radians(y0))
        d = np.array(q) - np.array(a)
        r[name] = {'dx': c * d[0] + s * d[1], 'dy': -s * d[0] + c * d[1], 'turn_deg': turned, 'peak_ax': peak_ax, 'peak_gz_dps': peak_rate,
                   'peak_tilt_deg': peak_tilt, 'end_speed': node.truth.rows[-1][3], 'encoder': [e.getValue() - b for e, b in zip(node.encoders, e0)]}
    r['camera_height_moving'] = [min(heights), max(heights)]
    # collision: drive straight into the first obstacle and keep pushing
    node.reset()
    settle(node)
    ob = node.arena['obstacles'][0]
    a = math.radians(ob['yaw'])
    start = [ob['at'][0] - math.cos(a) * (ob['size'][0] / 2 + .6), ob['at'][1] - math.sin(a) * (ob['size'][0] / 2 + .6), 0]
    node.me.getField('translation').setSFVec3f(start)          # test set-up, before the drive
    node.me.getField('rotation').setSFRotation([0, 0, 1, a])
    node.me.resetPhysics()
    settle(node)
    b = node.pose()[0]
    drive_for(node, [(5.0, .25, 0)])
    q, R, _ = node.pose()
    front = max(((R @ np.array(c))[:2] @ [math.cos(a), math.sin(a)] for c in ((.0435, .068, .0175), (.0435, -.068, .0175))))
    along = (np.array(q) - np.array(ob['at'] + [0]))[:2] @ [math.cos(a), math.sin(a)]
    r['collision'] = {'commanded_m': 1.25, 'moved_m': math.dist(b, q), 'penetration_m': float(along + front + ob['size'][0] / 2),
                      'turn_deg': S.wrap_deg(node.pose()[2] - ob['yaw']), 'wheel_turned_m': (node.encoders[0].getValue()) * node.drive.radius, 'tilt_deg': math.degrees(math.acos(min(1.0, R[2, 2])))}
    # emergency stop from speed
    node.reset()
    settle(node)
    node.drive.start_program([(9.0, .4, 0)], node.t)
    settle(node, 2.5)
    b, v0 = node.pose()[0], node.truth.rows[-1][3]
    node.drive.emergency(True)
    settle(node, 1.0)
    r['estop'] = {'speed_before': v0, 'stop_distance_m': math.dist(b, node.pose()[0]), 'speed_after': node.truth.rows[-1][3]}
    r['camera_optics'] = optics(node)
    r['slip'] = slip(node)
    r['step_ms'] = node.step_ms
    Path(out).write_text(json.dumps(r, indent=1), encoding='utf-8')


def red_centroid(picture):
    a = np.asarray(picture).astype(int)
    mask = (a[..., 0] > 90) & (a[..., 1] < 0.45 * a[..., 0]) & (a[..., 2] < 0.45 * a[..., 0])
    v, u = np.nonzero(mask)
    return None if len(u) < 50 else [float(u.mean()), float(v.mean()), int(len(u))]


def optics(node):
    """The red target straight ahead must be centred; after a left turn it must move right in the image."""
    node.reset()
    x, y, _ = node.arena['start']
    spot = node.target.getField('translation')
    spot.setSFVec3f([x + 1.5, y, 0])
    settle(node)
    ahead = red_centroid(node.image())
    drive_for(node, [(math.radians(12) / .3, 0, .3)], 1.0)
    left_turn = red_centroid(node.image())
    drive_for(node, [(math.radians(24) / .3, 0, -.3)], 1.0)
    right_turn = red_centroid(node.image())
    size = [node.camera.getWidth(), node.camera.getHeight()]
    low = np.asarray(node.image())[-40:]
    return {'ahead': ahead, 'after_left_turn': left_turn, 'after_right_turn': right_turn, 'size': size, 'fov': node.camera.getFov(),
            'image_std': float(np.asarray(node.image()).std()), 'bottom_rows_std': float(low.std())}


def slip(node):
    """The physical slip fault: same command, lower friction, less motion than the encoders report."""
    node.faults.clear()
    node.reset()
    node.faults.add('encoder', 'slip', 'all', 0.02)
    settle(node)
    a, e0 = node.pose()[0], node.encoders[0].getValue()
    drive_for(node, [(2.0, .5, 0)], 1.0)
    out = {'moved_m': math.dist(a, node.pose()[0]), 'encoder_m': (node.encoders[0].getValue() - e0) * node.drive.radius}
    node.faults.clear()
    return out


def scenario_run(node, keys, camera=False, settings=None, sensor=None):
    folders = {}
    node.sensor_config['camera']['enabled'] = camera
    if sensor:
        node.cmd_sensors(**sensor)
    for key in keys:
        node.start_scenario(key)
        if settings:
            node.algorithm.update(settings)
        while node.scenario:
            node.tick()
        if node.compare_job:
            node.compare_job.wait()
            node.compare_job = None
        folders[key] = node.last_result['folder']
        print('SCENARIO', key, folders[key], node.message, flush=True)
    return folders


def waypoints(node, out, source='encoder'):
    node.reset()
    settle(node)
    node.drive.start_waypoints(node.arena['waypoints'], source)
    start = node.t
    errors = []
    while node.drive.mode == 'waypoints' and node.t < start + 180:
        done = len(node.drive.reached)
        node.tick()
        if len(node.drive.reached) > done:
            errors.append(math.dist(node.truth.rows[-1][:2], node.arena['waypoints'][done]))
    Path(out).write_text(json.dumps({'reached': len(node.drive.reached), 'of': len(node.arena['waypoints']), 'arrival_error_m': errors,
                                     'duration_s': node.t - start}), encoding='utf-8')


def run(node, task):
    kind = task['kind']
    if kind == 'physics':
        physics(node, task['out'])
    elif kind == 'waypoints':
        waypoints(node, task['out'], task.get('source', 'encoder'))
    elif kind == 'scenarios':
        folders = scenario_run(node, task['keys'], task.get('camera', False), task.get('settings'), task.get('sensors'))
        Path(task['out']).write_text(json.dumps(folders), encoding='utf-8')
    elif kind == 'photos':
        import presentation
        presentation.capture(node, Path(task['out']))
    else:
        raise ValueError(f'unknown task {kind!r}')
