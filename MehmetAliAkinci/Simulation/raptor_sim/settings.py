"""Paths, YAML configuration and rigid-body geometry shared by the world builder, the controller and the tests."""
import math
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import yaml

SIM = Path(__file__).resolve().parents[1]
OWNER = SIM.parent                                   # MehmetAliAkinci/: fusion, raptor/IMU, raptor/UWB, imu_odometry
ARENAS = ('real_test', 'mission_10x10')
DEFAULT_ARENA = 'real_test'
G = 9.80665
if str(OWNER) not in sys.path:
    sys.path.insert(0, str(OWNER))


def load_yaml(path):
    return yaml.safe_load(Path(path).read_text(encoding='utf-8'))


def robot():
    return load_yaml(SIM / 'configs' / 'robot.yaml')


@lru_cache(maxsize=1)
def robot_cached():
    return robot()


def arena(name):
    if name not in ARENAS:
        raise ValueError(f'unknown arena {name!r}; choose one of {", ".join(ARENAS)}')
    return load_yaml(SIM / 'configs' / 'arenas' / f'{name}.yaml')


def world_path(name):
    return SIM / 'worlds' / f'raptor_{name}.wbt'


def look_at(position, target):
    """Webots axis-angle [x, y, z, angle] of a camera/viewpoint (x forward, y left, z up) at position facing target."""
    f = np.subtract(target, position).astype(float)
    f /= np.linalg.norm(f)
    left = np.cross([0, 0, 1], f)
    left = np.array([0.0, 1.0, 0.0]) if np.linalg.norm(left) < 1e-6 else left / np.linalg.norm(left)
    return axis_angle(np.column_stack([f, left, np.cross(f, left)]))


def axis_angle(R):
    """Axis-angle through the quaternion (stable at 180 deg, which a straight-down view reaches)."""
    m = np.asarray(R, float)
    q = np.array([1 + m[0, 0] + m[1, 1] + m[2, 2], 1 + m[0, 0] - m[1, 1] - m[2, 2],
                  1 - m[0, 0] + m[1, 1] - m[2, 2], 1 - m[0, 0] - m[1, 1] + m[2, 2]])
    k = int(np.argmax(q))
    rows = [[q[0], m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1]],
            [m[2, 1] - m[1, 2], q[1], m[0, 1] + m[1, 0], m[0, 2] + m[2, 0]],
            [m[0, 2] - m[2, 0], m[0, 1] + m[1, 0], q[2], m[1, 2] + m[2, 1]],
            [m[1, 0] - m[0, 1], m[0, 2] + m[2, 0], m[1, 2] + m[2, 1], q[3]]]
    w, x, y, z = np.array(rows[k]) / np.linalg.norm(rows[k])
    n = math.sqrt(x * x + y * y + z * z)
    if n < 1e-9:
        return [0.0, 0.0, 1.0, 0.0]
    return [float(x / n), float(y / n), float(z / n), float(2 * math.atan2(n, w))]


def wrap_deg(a):
    return (a + 180.0) % 360.0 - 180.0


def camera_model(cfg=None):
    """Pinhole intrinsics and rigid transforms. T_a_b maps coordinates in b to a.
    optical frame: x right, y down, z forward. Intrinsics come from the data-sheet FOV, they are NOT a calibration."""
    cfg = cfg or robot()
    c, m = cfg['camera'], cfg['mounts']
    fx = c['width'] / 2 / math.tan(math.radians(c['hfov_deg']) / 2)
    p = math.radians(c['pitch_deg'])
    R_pitch = np.array([[math.cos(p), 0, math.sin(p)], [0, 1, 0], [-math.sin(p), 0, math.cos(p)]])
    R_link_optical = np.array([[0, 0, 1], [-1, 0, 0], [0, -1, 0]], float)
    T_robot_cam = np.eye(4)
    T_robot_cam[:3, :3], T_robot_cam[:3, 3] = R_pitch @ R_link_optical, m['camera']
    T_robot_imu = np.eye(4)
    T_robot_imu[:3, 3] = m['imu']
    T_imu_cam = np.linalg.inv(T_robot_imu) @ T_robot_cam
    tidy = lambda T: [[round(float(v), 9) + 0.0 for v in row] for row in T]
    return {'model': c['model'], 'status': 'nominal data-sheet values, not a calibration',
            'width': c['width'], 'height': c['height'], 'distortion': [0.0] * 5,
            'K': [[fx, 0, c['width'] / 2], [0, fx, c['height'] / 2], [0, 0, 1]],
            'hfov_deg': c['hfov_deg'], 'vfov_deg': math.degrees(2 * math.atan(c['height'] / 2 / fx)),
            'frames': 'robot: x forward, y left, z up, origin on the floor below the axle midpoint; imu: same axes; '
                      'camera optical: x right, y down, z forward',
            'T_robot_camera': tidy(T_robot_cam), 'T_robot_imu': tidy(T_robot_imu), 'T_imu_camera': tidy(T_imu_cam),
            'T_camera_imu': tidy(np.linalg.inv(T_imu_cam))}
