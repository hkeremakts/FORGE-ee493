"""Report and presentation pictures.

    python scripts/presentation.py            # all pictures, from Webots (needs a display), about a few minutes
    python scripts/presentation.py --compose  # only redo the drawings from the last capture

capture() runs inside Webots. compose() adds call-outs and draws the trajectory figure from recorded session data.
Every picture is a real render or real data of this simulation; nothing is drawn that was not simulated.
"""
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from raptor_sim import settings as S  # noqa: E402

OUT = S.SIM / 'outputs' / 'presentation'
RAW = S.SIM / 'outputs' / 'raw'
SIZE = (2560, 1440)
COLOURS = {'truth': '#1b1f24', 'uwb': '#d9822b', 'imu': '#8a56c2', 'fused': '#1f77b4'}
NAMES = {'truth': 'Ground truth', 'uwb': 'UWB only', 'imu': 'IMU only', 'fused': 'IMU + UWB fusion'}


def project(point, eye, aim, fov, size=SIZE):
    """Pixel of a world point in a photo-rig picture."""
    a = S.look_at(eye, aim)
    k, t = np.array(a[:3]), a[3]
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    R = np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K
    x, y, z = R.T @ (np.asarray(point, float) - np.asarray(eye, float))
    f = size[0] / 2 / math.tan(fov / 2)
    return size[0] / 2 - f * y / x, size[1] / 2 - f * z / x


def capture(node, out):
    """Inside Webots."""
    import webots_tasks as W
    RAW.mkdir(parents=True, exist_ok=True)
    node.target_on = False
    node.reset()
    node.target.getField('translation').setSFVec3f([*(np.add(node.arena['start'][:2], [2.6, .55])), 0])
    W.settle(node)
    for view in ('arena_overview', 'arena_top', 'anchor_layout', 'ranging'):
        node.photo(node.arena_name, view, RAW / f'{node.arena_name}_{view}.png')
    for view in ('front', 'perspective', 'sensors', 'rear'):
        node.photo('robot', view, RAW / f'{node.arena_name}_robot_{view}.png')
    node.image().save(RAW / f'{node.arena_name}_onboard.png')
    # fault demonstration: the same view with A1 biased and A3 switched off, on the real fault path
    node.faults.add('uwb', 'bias', '1', 0.30)
    node.faults.add('uwb', 'disable', '3')
    W.settle(node, .5)
    node.photo(node.arena_name, 'ranging', RAW / f'{node.arena_name}_fault.png')
    p, R, yaw = node.pose()
    m = {k: (p + R @ np.array(v)).tolist() for k, v in node.cfg['mounts'].items()}
    m['pose'] = [*p.tolist(), yaw]
    out.write_text(json.dumps({'mounts': m, 'uwb': node.last['uwb'], 'anchors': node.physical, 'yaw': yaw}), encoding='utf-8')
    node.faults.clear()


def plt():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as p
    p.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 13, 'axes.spines.top': False, 'axes.spines.right': False})
    return p


def canvas(image):
    from PIL import Image
    p = plt()
    fig = p.figure(figsize=(SIZE[0] / 160, SIZE[1] / 160), dpi=160)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(np.asarray(Image.open(image).convert('RGB')))
    ax.set_xlim(0, SIZE[0]), ax.set_ylim(SIZE[1], 0), ax.axis('off')
    return p, fig, ax


def note(ax, text, at, to, ha='center', size=15):
    ax.annotate(text, xy=at, xytext=to, ha=ha, va='center', fontsize=size, color='#14202b', linespacing=1.35,
                bbox=dict(boxstyle='round,pad=0.45', fc='white', ec='#9aa5b1', lw=1, alpha=.94),
                arrowprops=dict(arrowstyle='-', color='#14202b', lw=1.6, shrinkA=0, shrinkB=0))
    ax.plot(*at, 'o', ms=7, mfc='#e4572e', mec='white', mew=1.5)


def compose(arena, sessions):
    OUT.mkdir(parents=True, exist_ok=True)
    info = json.loads((RAW / f'{arena}.json').read_text(encoding='utf-8'))
    views = S.load_yaml(S.SIM / 'configs' / 'viewpoints.yaml')
    raw = lambda name: RAW / f'{arena}_{name}.png'
    for number, name in (('01_Arena_Overview', 'arena_overview'), ('03_RAPTOR_Front_View', 'robot_front'),
                         ('04_RAPTOR_Perspective', 'robot_perspective'), ('07_Onboard_Camera_View', 'onboard')):
        shutil.copyfile(raw(name), OUT / f'{number}.png')
    # 02 top view: the vertical name plates are edge-on from above, so the names are written next to the masts
    v = views[arena]['arena_top']
    p, fig, ax = canvas(raw('arena_top'))
    for k, q in info['anchors'].items():
        u, w = project([q[0], q[1] - .42, 0], v['eye'], v['aim'], v['fov'])
        ax.text(u, w, f'A{k}', ha='center', va='center', fontsize=17, color='white', weight='bold', bbox=dict(boxstyle='round,pad=0.35', fc='#1c2634', ec='white', lw=1))
    fig.savefig(OUT / '02_Arena_Top_View.png', dpi=160)
    p.close(fig)
    # 05 sensor placement
    pose = np.array(info['mounts']['pose'][:3])
    c, s = math.cos(math.radians(info['yaw'])), math.sin(math.radians(info['yaw']))
    R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    v = views['robot']['sensors']
    eye, aim = pose + R @ np.array(v['eye']), pose + R @ np.array(v['aim'])
    at = lambda q: project(pose + R @ np.array(q), eye, aim, v['fov'])
    p, fig, ax = canvas(raw('robot_sensors'))
    note(ax, 'UWB tag T2\nantenna 0.270 m above floor', at([0, 0, .272]), (650, 170))
    note(ax, 'Raspberry Pi Camera Module V2 (IMX219)\noptical centre 0.250 m above floor', at([.020, -.012, .250]), (2010, 230))
    note(ax, 'IMU (accelerometer, gyroscope)\n0.082 m above floor', at([-.0615, -.008, .082]), (470, 620))
    note(ax, 'Drive wheel with encoder\n65 mm diameter, 184 mm track', at([.012, -.106, .020]), (1960, 1190))
    fig.savefig(OUT / '05_RAPTOR_Sensor_Placement.png', dpi=160)
    p.close(fig)
    # 06 anchor layout
    v = views[arena]['anchor_layout']
    p, fig, ax = canvas(raw('anchor_layout'))
    a = {int(k): q for k, q in info['anchors'].items()}
    for i, j in ((1, 2), (2, 3), (3, 4), (4, 1)):
        ends = [project(a[k], v['eye'], v['aim'], v['fov']) for k in (i, j)]
        ax.plot(*zip(*ends), color='#1f5fa8', lw=1.8, ls=(0, (6, 4)))
        mid = project(np.mean([a[i], a[j]], axis=0), v['eye'], v['aim'], v['fov'])
        ax.text(*mid, f'{math.dist(a[i], a[j]):.2f} m', ha='center', va='center', fontsize=14, color='#14202b',
                bbox=dict(boxstyle='round,pad=0.35', fc='white', ec='#1f5fa8', lw=1))
    fig.savefig(OUT / '06_UWB_Anchor_Layout.png', dpi=160)
    p.close(fig)
    # 08 ranging and 10 faults: delivered values of the recorded packet
    v = views[arena]['ranging']
    for file, source, fault in (('08_UWB_Ranging_Visualization', 'ranging', False), ('10_Fault_Injection_Demonstration', 'fault', True)):
        p, fig, ax = canvas(raw(source))
        for k in range(1, 5):
            mid = np.array(a[k]) * .62 + np.array(info['mounts']['tag']) * .38
            true, got = info['uwb']['truth'][str(k)], info['uwb']['delivered'][str(k)]
            text, edge = f'A{k}–T2: {true:.2f} m', '#d9822b'
            if fault and k == 1:
                text, edge = f'A1: +0.30 m bias\ntrue {true:.2f} m, measured {got:.2f} m', '#c0201c'
            if fault and k == 3:
                text, edge = 'A3: link disabled\nno range', '#c0201c'
            u, w = project(mid, v['eye'], v['aim'], v['fov'])
            ax.text(u, w + (150 if k == 3 else 0), text, ha='center', va='center', fontsize=14, color='#14202b',
                    bbox=dict(boxstyle='round,pad=0.4', fc='white', ec=edge, lw=1.6, alpha=.95))
        fig.savefig(OUT / f'{file}.png', dpi=160)
        p.close(fig)
    if sessions:
        trajectories(Path(sessions))


def trajectories(folder):
    """09: recorded truth and published estimates of one session."""
    import csv
    p = plt()
    config = json.loads((folder / 'config.json').read_text(encoding='utf-8'))
    report = json.loads((folder / 'metrics.json').read_text(encoding='utf-8'))
    start = report['start_s']
    truth = np.loadtxt(folder / 'truth.csv', delimiter=',', skiprows=1)
    truth = truth[truth[:, 0] >= start]
    rows = {s: [] for s in ('uwb', 'imu', 'fused')}
    with open(folder / 'estimates.csv', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if float(r['t_s']) >= start:
                rows[r['source']].append((float(r['t_s']), float(r['x_m']), float(r['y_m'])))
    fig, (ax, er) = p.subplots(1, 2, figsize=(16, 9), dpi=160, gridspec_kw={'width_ratios': [1.35, 1], 'wspace': .18, 'left': .06, 'right': .97, 'top': .93, 'bottom': .2})
    ax.plot(truth[:, 1], truth[:, 2], color=COLOURS['truth'], lw=3.2, label=NAMES['truth'], zorder=3)
    for s in ('uwb', 'imu', 'fused'):
        q = np.array(rows[s])
        n = report['sources'][s]['numeric']
        label = f"{NAMES[s]} (RMSE {n['rmse_m']:.3f} m)"
        ax.plot(q[:, 1], q[:, 2], '.' if s == 'uwb' else '-', color=COLOURS[s], ms=4, lw=1.8, alpha=.55 if s == 'uwb' else 1, label=label,
                zorder=2 if s == 'uwb' else 4)
        e = np.hypot(q[:, 1] - np.interp(q[:, 0], truth[:, 0], truth[:, 1]), q[:, 2] - np.interp(q[:, 0], truth[:, 0], truth[:, 2]))
        er.plot(q[:, 0] - start, e, color=COLOURS[s], lw=1.4, alpha=.6 if s == 'uwb' else 1)
        er.annotate(NAMES[s], (q[-1, 0] - start, e[-20:].mean()), xytext=(8, 0), textcoords='offset points', color=COLOURS[s], va='center')
    ax.plot(*truth[0, 1:3], 'o', ms=11, mfc='white', mec='#2a7f3f', mew=2.5, zorder=6)
    ax.annotate('start', truth[0, 1:3], xytext=(4, 14), textcoords='offset points', color='#2a7f3f', ha='left')
    ax.set_aspect('equal', 'datalim'), ax.grid(alpha=.25), ax.set_xlabel('x (m)'), ax.set_ylabel('y (m)')
    ax.set_title('Tag trajectory', loc='left'), ax.legend(loc='upper center', bbox_to_anchor=(.5, -.1), ncol=2, frameon=False)
    er.set_xlabel('time after start-up calibration (s)'), er.set_ylabel('position error (m)'), er.set_title('Position error', loc='left')
    er.grid(alpha=.25), er.set_ylim(0), er.set_xlim(0, 1.36 * (truth[-1, 0] - start))
    fig.savefig(OUT / '09_Localization_Trajectories.png', dpi=160)
    p.close(fig)
    (OUT / '09_source.json').write_text(json.dumps({'session': folder.name, 'scenario': config['scenario'], 'seed': config['seed'],
                                                    'sources': {s: report['sources'][s] for s in rows}}, indent=1), encoding='utf-8')


def main():
    import run_sim
    arena = 'real_test'
    pointer = RAW / 'session.json'
    if '--compose' not in sys.argv:
        for name in S.ARENAS:
            code, text = run_sim.run_task({'kind': 'photos', 'out': str(RAW / f'{name}.json')}, name, rendering=True)
            if code:
                raise SystemExit(text[-3000:])
        code, text = run_sim.run_task({'kind': 'scenarios', 'keys': ['T09'], 'out': str(pointer)}, arena)
        if code:
            raise SystemExit(text[-3000:])
        shutil.copyfile(RAW / 'mission_10x10_arena_overview.png', OUT / '01b_Mission_Arena_Overview.png') if OUT.is_dir() else None
    session = S.SIM / 'logs' / 'sessions' / json.loads(pointer.read_text())['T09'] if pointer.is_file() else None
    compose(arena, session)
    print('pictures in', OUT)


if __name__ == '__main__':
    main()
