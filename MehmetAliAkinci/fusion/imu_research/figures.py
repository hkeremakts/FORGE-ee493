"""Comparison figures (one multi-panel PNG per case) for the overnight IMU research report.

Panels: XY trajectory, X(t), Y(t), speed(t), heading(t), accelerometer bias(t), gyro bias(t), ZUPT decisions(t),
lateral-NHC confidence(t), stationary confidence(t). Real recordings have no continuous truth: their panels show the
estimators only. Synthetic panels also show the simulated truth (simulation, not hardware evidence).
"""
import math
from pathlib import Path

import numpy as np

from . import benchmark, replay, synthetic as sy

FIG_DIR = benchmark.RESULTS / 'figures'
SHOWN = ('S3', 'S3_early_zupt', 'Adaptive_Board', 'Adaptive_Robot')
COLORS = {'S3': '#555555', 'S3_early_zupt': '#d08c00', 'Adaptive_Board': '#1f6fb4', 'Adaptive_Robot': '#2e9a4a',
          'truth': '#000000'}


def _traces(source, variants=SHOWN):
    out = {}
    for v in variants:
        alg, sets = benchmark.sets_for(v)
        if isinstance(source, str):
            out[v] = replay.run_session(source, alg, sets).as_dict()
        else:
            out[v] = sy.run_case(source, alg, sets).as_dict()
    return out


def plot(title, traces, path, truth=None):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(5, 2, figsize=(13, 17))
    ax = ax.ravel()
    if truth is not None:
        t, p, yaw = truth
        ax[0].plot(p[:, 0], p[:, 1], color=COLORS['truth'], lw=2.2, ls='--', label='truth (simulated)')
        ax[1].plot(t, p[:, 0], color=COLORS['truth'], lw=1.8, ls='--')
        ax[2].plot(t, p[:, 1], color=COLORS['truth'], lw=1.8, ls='--')
        ax[4].plot(t, np.degrees(np.unwrap(yaw)), color=COLORS['truth'], lw=1.8, ls='--')
    for name, d in traces.items():
        c = COLORS.get(name)
        ax[0].plot(d['x'], d['y'], color=c, lw=1.2, label=name)
        ax[1].plot(d['t'], d['x'], color=c, lw=1.0)
        ax[2].plot(d['t'], d['y'], color=c, lw=1.0)
        ax[3].plot(d['t'], d['speed'], color=c, lw=1.0)
        ax[4].plot(d['t'], np.degrees(np.unwrap(np.radians(d['yaw']))), color=c, lw=1.0)
        ax[5].plot(d['t'], np.hypot(d['bax'], d['bay']), color=c, lw=1.0)
        ax[6].plot(d['t'], np.degrees(d['bgz']), color=c, lw=1.0)
        ax[7].plot(d['t'], np.cumsum(d['zupt']), color=c, lw=1.0)
        if np.isfinite(d['c_lat']).any():
            ax[8].plot(d['t'], d['c_lat'], color=c, lw=1.0, drawstyle='steps-post')
        if np.isfinite(d['p_stat']).any():
            ax[9].plot(d['t'], d['p_stat'], color=c, lw=0.8)
    first = next(iter(traces.values()))
    ax[7].fill_between(first['t'], 0, np.where(first['stationary'] > 0.5, ax[7].get_ylim()[1], 0), color='#cccccc',
                       alpha=0.4, step='post', label='detector rest (S3 detector)')
    labels = [('x (m)', 'y (m)', 'XY trajectory (arena frame, start at origin)'),
              ('t (s)', 'x (m)', 'X position'), ('t (s)', 'y (m)', 'Y position'),
              ('t (s)', '|v| (m/s)', 'Estimated speed'), ('t (s)', 'yaw (deg, unwrapped)', 'Heading'),
              ('t (s)', '|b_a,xy| (m/s^2)', 'Horizontal accelerometer bias estimate'),
              ('t (s)', 'b_g,z (deg/s)', 'Residual gyro z bias estimate'),
              ('t (s)', 'accepted ZUPTs (cumulative)', 'ZUPT decisions (grey: detector rest)'),
              ('t (s)', '1 engaged / 0 released', 'Lateral NHC confidence (adaptive only)'),
              ('t (s)', 'p(stationary)', 'Multi-window GLRT stationary confidence (adaptive only)')]
    for a, (xl, yl, tt) in zip(ax, labels):
        a.set_xlabel(xl)
        a.set_ylabel(yl)
        a.set_title(tt, fontsize=10)
        a.grid(alpha=0.3)
    ax[0].axis('equal')
    ax[0].legend(fontsize=8)
    ax[7].legend(fontsize=8, loc='upper left')
    fig.suptitle(title, fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=80)
    plt.close(fig)
    return path


def make_all(out=FIG_DIR):
    paths = []
    for name, label in (('sdd_r1_20261215_033822', 'SDD 033822 (validation; reported -Y slide, no continuous truth)'),
                        ('cp_r1_20261215_031033', 'CP 031033 (development; turn then stop, no continuous truth)'),
                        ('sd_r1_20261215_033313', 'SD 033313 (holdout; no continuous truth)')):
        paths.append(plot(label, _traces(name), out / f'{name}.png'))
    for key, seed in (('Z30', 101), ('Z28', 101), ('Z05', 101)):
        case = sy.build(key, seed)
        n = len(case.p)
        t = case.t_truth[:n] if len(case.t_truth) >= n else np.arange(n) * 0.01
        paths.append(plot(f'Synthetic {key} {case.scenario.name} seed {seed} (simulation)', _traces(case),
                          out / f'synthetic_{key}.png', truth=(t, case.p, case.yaw)))
    return paths


if __name__ == '__main__':
    for p in make_all():
        print(p)


def compare(session):
    """Replay one recorded session IMU-only with the four main estimators; table of the raw-detected rest segments.

    Rest segments come from the raw IMU only (benchmark.raw_rest_mask, 1 s windows), never from an estimator. Compare
    each row with the tape-measured position of that stop. No truth is invented: the table only lists estimates.
    """
    name = Path(session).name
    tr = _traces(name)
    imu, start, t0, arena = replay.session_inputs(name)
    first = next(iter(tr.values()))
    t = first['t']
    rest = benchmark.raw_rest_mask(name, t, t0)
    segs = [(i0, i1) for i0, i1 in benchmark._intervals(rest) if t[i1 - 1] - t[i0] >= 2.0]
    lines = [f'IMU-only replay of {name} (start x={start["x"]}, y={start["y"]}, yaw={start["yaw_deg"]} deg).',
             'Rest segments detected from raw IMU (>= 2 s). Positions are medians over each segment, metres.',
             '', 'seg | t start-end (s) | ' + ' | '.join(f'{v} x, y' for v in tr)]
    for j, (i0, i1) in enumerate(segs, 1):
        cells = []
        for d in tr.values():
            cells.append(f"{np.median(d['x'][i0:i1]):+.3f}, {np.median(d['y'][i0:i1]):+.3f}")
        lines.append(f'{j} | {t[i0]:.1f}-{t[i1 - 1]:.1f} | ' + ' | '.join(cells))
    drift = []
    for v, d in tr.items():
        drift.append(f"{v}: {sum(float(np.hypot(d['x'][i1 - 1] - d['x'][i0], d['y'][i1 - 1] - d['y'][i0])) for i0, i1 in segs):.3f} m")
    lines += ['', 'Position change summed over all rest segments (should be ~0): ' + '; '.join(drift)]
    path = plot(f'{name} (IMU-only replay; no continuous truth)', tr, FIG_DIR / 'compare' / f'{name}.png')
    lines.append(f'Figure: {path}')
    return '\n'.join(lines)
