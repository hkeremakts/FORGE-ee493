"""Common raw streams, nominal initialization and scoring for S1-S5.

S4 uses an evaluation-only adapter to start from the S1 initializer at the same
sample. Native estimator covariance priors and learned Q/P factors are retained.
No truth is passed to a pipeline. Existing study outputs are never overwritten.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import platform
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from analysis.ai_imu_evaluation import dataset as ds
from analysis.ai_imu_evaluation import study as s5
from analysis.aided_evaluation.metrics import TruthComparison, quat_matrix
from analysis.aided_evaluation.synthetic_eval import _profile
from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
from analysis import synthetic_motion as sm

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'results/comparative_evaluation'
MODEL4 = ROOT / 'models/rins_w/s42'
METHODS = tuple(s5.METHODS)[:4] + ('S4_heuristic', 'S4_learned') + tuple(s5.METHODS)[4:]
SEED_BASE = 2027011900
COUNT = 12
VERSION = 'raptor-comparative/1'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# Files that only render the report or set the process environment; they cannot change a per-case number,
# so they are excluded from the checkpoint fingerprint (the report is always regenerated from the rows).
RENDER_ONLY = ('analysis/comparative_evaluation/report.py', 'analysis/comparative_evaluation/__main__.py')


def computation_sources(sources):
    """Path-normalized source hashes that can affect case results (checkpoint reuse key)."""
    norm = {k.replace('\\', '/'): v for k, v in sources.items()}
    return {k: v for k, v in norm.items() if k not in RENDER_ONLY}


def dump(path, value):
    path = Path(path)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(s5._jsonable(value), indent=2, allow_nan=False) + '\n', encoding='utf-8')
    temp.replace(path)


def specs():
    return ([('held_out', i) for i in range(COUNT)] +
            [('development', k) for k in s5.S3_KEYS] +
            [('s2_development', k) for k in ('06', '07', '11b', '17c')])


def case(spec):
    group, ident = spec
    if group == 'held_out':
        tr = ds.make_trajectory(ident, seed_base=SEED_BASE)
        return f'H{ident:02d}', tr.run, tr.lever, tr.tags, tr.violation_s, tr.seed
    if group == 'development':
        key, run, lever, tags, violations, _ = s5.trajectory(('s3', ident))
        return key, run, lever, tags, violations, None
    from analysis.aided_evaluation import scenarios
    sc = scenarios.build_all(only=(ident,))[0]
    return 'S2_' + ident, sc.run, (0., 0., 0.), [sc.category], [], None


class SharedStartS4:
    """Evaluation adapter; native S4 propagation/detector, S1 nominal startup.

    Calibrate each raw sample exactly once. The S1 stationary initializer consumes
    that same calibrated stream. No extra N_init window and no post-hoc yaw fit.
    """
    def __init__(self, profile, period_ns, lever, learned):
        from algorithms.baseline_ins.navigator import NavigationPipeline
        from algorithms.rins_w import RinsWPipeline, load_config
        from algorithms.rins_w.detector import load_trained_detector
        det = load_trained_detector(MODEL4/'raptor_imunet_s42.pt', MODEL4/'model_card.json') if learned else None
        self.pipe = RinsWPipeline(profile, config=load_config(lever_arm_m=tuple(lever)),
                                  period_ns=period_ns, detector=det)
        self.ref = NavigationPipeline(profile, calibrator=self.pipe.calibrator, covariance=False, period_ns=period_ns)
        self.initial = None

    def process(self, raw):
        import torch
        p = self.pipe
        if p.kf.started:
            return p.process(raw)
        p.counts['raw'] += 1
        s = p.calibrator.process(raw)
        out = self.ref.process_calibrated(s)
        if s.valid and s.ready:
            p.detector.probability(s)
        else:
            p.detector.invalidate(s if not s.valid else None)
        if out is None or out.step != 'initial':
            return None
        k = p.kf
        # Reuse native buffer initialization, then supply the common nominal state.
        k.start(torch.tensor([tuple(s.gyro_rad_s) + tuple(s.accel_m_s2)], dtype=torch.float64))
        k.Rot = torch.tensor(quat_matrix(out.q), dtype=torch.float64)
        k.v = torch.tensor(out.v, dtype=torch.float64)
        k.ps[:] = torch.tensor(out.p, dtype=torch.float64)
        k.b_omega.zero_(); k.b_acc.zero_()
        k.P = k.P0.clone()  # native prior, no extra stationary pseudo-updates
        p.last_t_ns = p.t0_ns = s.t_sensor_ns
        p.status = 'ok'
        self.initial = out
        return p._output(s, 0.0, 0)

    def finish(self):
        self.pipe.finish()


def make(method, period_ns, lever):
    if method.startswith('S4'):
        return SharedStartS4(_profile(), period_ns, lever, method == 'S4_learned')
    return s5.make_pipeline(method, SimpleNamespace(period_ns=period_ns), lever)


def navigate(raws, method, period_ns, lever):
    pipe = make(method, period_ns, lever)
    outs, snaps, latency, zupt = [], {}, [], []
    initial = None
    for raw in raws:
        a = time.perf_counter_ns()
        o = pipe.process(raw)
        dt = time.perf_counter_ns() - a
        if o is None or getattr(o, 'step', 'propagated') not in ds.INTEGRATED:
            continue
        latency.append(dt)
        if initial is None:
            initial = {'t_ns': o.t_sensor_ns, 'p': list(o.p), 'v': list(o.v), 'q': list(o.q),
                       'bg': list(getattr(o, 'b_omega', getattr(o, 'bg_ins', None)) or (0.,)*3),
                       'ba': list(getattr(o, 'b_acc', getattr(o, 'ba_ins', None)) or (0.,)*3)}
        if method.startswith('S4'):
            zupt.append(bool(o.zupt))
            out = SimpleNamespace(t_sensor_ns=o.t_sensor_ns, elapsed_s=o.elapsed_s, p=o.p, v=o.v, q=o.q,
                                  bg_ins=o.b_omega, ba_ins=o.b_acc, step='propagated')
            if len(outs) % 100 == 0:
                snaps[o.t_sensor_ns] = pipe.pipe.kf.standard_covariance()[6:9, 6:9].numpy().copy()
        else:
            z = getattr(o, 'zupt', None)
            zupt.append(bool(z is not None and z.accepted))
            out = o
            if len(outs) % 100 == 0:
                snaps[o.t_sensor_ns] = np.array(pipe.navigator.covariance.P)[:3, :3].copy()
        outs.append(out)
    pipe.finish()
    if not outs:
        raise RuntimeError(f'{method}: no navigation outputs')
    return outs, snaps, np.asarray(zupt), np.asarray(latency), initial


def wrapped_heading(Rt, Re):
    d = np.arctan2(Rt[:, 1, 0], Rt[:, 0, 0]) - np.arctan2(Re[:, 1, 0], Re[:, 0, 0])
    return np.degrees(np.arctan2(np.sin(d), np.cos(d)))


def metrics(run, outs, snaps, zupt, violations):
    from algorithms.ai_imu.train import rpe_windows
    ts = np.array([o.t_sensor_ns for o in outs], dtype=np.int64)
    pt, vt, Rt, k = ds.truth_in_nav(run, ts)
    pe = np.array([o.p for o in outs]); Re = np.array([quat_matrix(o.q) for o in outs])
    err = pe - pt; h = np.linalg.norm(err[:, :2], axis=1)
    rms = lambda x: float(np.sqrt(np.mean(np.asarray(x)**2)))
    heading = wrapped_heading(Rt, Re)
    path = float(np.linalg.norm(np.diff(pt[:, :2], axis=0), axis=1).sum())
    # A zero-velocity update concerns translation, not zero angular rate. A vehicle
    # rotating in place can have zero sensor velocity only with zero lever arm.
    moving = np.linalg.norm(vt, axis=1) > 0.01
    m = {'epochs': len(ts), 'start_ns': int(ts[0]), 'end_ns': int(ts[-1]),
         'ate_horizontal_m': rms(h), 'position_rmse_3d_m': rms(np.linalg.norm(err, axis=1)),
         'endpoint_horizontal_m': float(h[-1]), 'endpoint_3d_m': float(np.linalg.norm(err[-1])),
         'path_m': path, 'endpoint_pct': float(100*h[-1]/path) if path > 0.1 else None,
         'heading_rmse_deg': rms(heading), 'heading_endpoint_deg': float(heading[-1]),
         'zupt_updates': int(zupt.sum()), 'false_zupt_updates': int(np.sum(zupt & moving)),
         'false_zupt_fraction_of_updates': float(np.mean(moving[zupt])) if zupt.any() else None,
         'moving_epochs': int(moving.sum())}
    w = rpe_windows(Rt, pt, (1., 2., 4.))
    m['rte_pct'] = None
    if w is not None:
        i0, i1, lengths, dp = w
        dp_e = np.einsum('nji,nj->ni', Re[::10][i0], pe[::10][i1] - pe[::10][i0])
        m['rte_pct'] = float(np.mean(100*np.linalg.norm(dp_e-dp, axis=1)/lengths))
    mask = np.zeros(len(k), dtype=bool)
    for a, b in violations:
        mask |= (np.array(run.tau)[k] >= a) & (np.array(run.tau)[k] <= b)
    m['violation_rmse_horizontal_m'] = rms(h[mask]) if mask.any() else None
    nees, failures = [], 0
    index = {int(t): i for i, t in enumerate(ts)}
    for t, P in snaps.items():
        if not np.isfinite(P).all() or not np.allclose(P, P.T, atol=1e-9) or np.linalg.eigvalsh(P).min() < -1e-9:
            failures += 1
            continue
        e = err[index[t]]
        try:
            if np.linalg.eigvalsh(P).min() <= 0: continue
            nees.append(float(e @ np.linalg.solve(P, e)))
        except np.linalg.LinAlgError:
            failures += 1
    m['covariance_bad_snapshots'] = failures
    m['nees_samples'] = len(nees)
    m['nees_position_per_dof'] = float(np.mean(nees)/3) if nees else None
    m['nees_inside_95_fraction'] = float(np.mean((np.array(nees)>=0.2157952826) &
                                                 (np.array(nees)<=9.3484036045))) if nees else None
    return m


def synthetic_task(spec):
    key, run, lever, tags, violations, seed = case(spec)
    raws = tuple(sm.raw_stream(run, _profile(), GYRO_OFFSET))
    digest = hashlib.sha256(repr(raws).encode()).hexdigest()
    rows = []; reference = None; timestamps = None
    for method in METHODS:
        outs, snaps, z, lat, init = navigate(raws, method, run.period_ns, lever)
        current = [o.t_sensor_ns for o in outs]
        if reference is None:
            reference, timestamps = init, current
        else:
            assert current == timestamps, (key, method, 'different evaluation epochs')
            for field in ('p', 'v', 'q', 'bg', 'ba'):
                np.testing.assert_allclose(init[field], reference[field], atol=1e-12, rtol=0,
                                           err_msg=f'{key}/{method}: different initial {field}')
        row = metrics(run, outs, snaps, z, violations)
        row.update(case=key, method=method, partition=spec[0], seed=seed, tags=tags,
                   raw_sha256=digest, initial=init, lever_arm_m=lever,
                   pooled_latency_us=float(np.mean(lat)/1000))
        rows.append(row)
    return rows


def real_task(tag):
    from calibration import replay
    folder = replay.find_recording(tag)
    before = replay.verify_checksums(folder)
    if not all(before.values()): raise RuntimeError(f'{tag}: checksum failure')
    md = replay.load_metadata(folder)
    raws = tuple(replay.iter_raw_samples(folder))
    period = int(round(np.median(np.diff([r.t_sensor_ns for r in raws]))))
    rows=[]; tsref=None; ref=None
    for method in METHODS:
        outs, snaps, z, lat, initial = navigate(raws, method, period, (0.,0.,0.))
        ts=[o.t_sensor_ns for o in outs]
        if tsref is None: tsref,ref=ts,initial
        assert ts==tsref, (tag,method,'different epochs')
        for f in ('p','v','q','bg','ba'): np.testing.assert_allclose(initial[f],ref[f],atol=1e-12,rtol=0)
        p=np.array([o.p for o in outs]); R=np.array([quat_matrix(o.q) for o in outs])
        m={'case':tag,'method':method,'partition':'real_regression','epochs':len(outs),
           'start_ns':ts[0],'end_ns':ts[-1], 'raw_sha256':sha(folder/'imu_raw.csv'),
           'endpoint_horizontal_m':float(np.linalg.norm(p[-1,:2])),
           'zupt_updates':int(z.sum()), 'position_truth_available':tag=='IMUSTATICV1',
           'heading_change_deg':float(wrapped_heading(R[:1],R[-1:])[0]),
           'initial':initial}
        if tag=='IMUSTATICV1':
            m['ate_horizontal_m']=float(np.sqrt(np.mean(np.sum(p[:,:2]**2,axis=1))))
            m['position_rmse_3d_m']=float(np.sqrt(np.mean(np.sum(p**2,axis=1))))
        else:
            # Registered hand-turn angle is a reference, not a 6DoF trajectory.
            from analysis.calibration_study.registry import Registry
            from analysis.navigation_evaluation.metrics import vertical_rotation_deg
            reg=Registry()
            angle=float(vertical_rotation_deg(np.array([o.q for o in outs]))[-1])
            m.update(rotation_deg=angle,rotation_reference_deg=reg.references[tag],
                     rotation_error_deg=angle-reg.references[tag])
        rows.append(m)
    if replay.verify_checksums(folder)!=before: raise RuntimeError('raw checksums changed')
    return rows


def startup_accepted(tag):
    """True if the shared S1 stationary initializer starts navigation on this recording (no error is computed)."""
    from calibration import replay
    raws=tuple(replay.iter_raw_samples(replay.find_recording(tag)))
    period=int(round(np.median(np.diff([r.t_sensor_ns for r in raws]))))
    pipe=make('S1_strapdown',period,(0.,0.,0.))
    return any(pipe.process(r) is not None for r in raws)


def worker_init():
    import torch
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)


def benchmark():
    # Serial, same raw input and initialization; construction excluded, navigation
    # outputs only. First 1 s excluded from percentiles to avoid warm-up distortion.
    _, run, lever, *_ = case(('held_out',0))
    raws=tuple(sm.raw_stream(run,_profile(),GYRO_OFFSET))[:run.nav_start_index+1100]
    rows=[]
    for method in METHODS:
        _,_,_,lat,_=navigate(raws,method,run.period_ns,lever)
        lat=lat[100:]/1000
        rows.append({'method':method,'samples':len(lat),'mean_us':float(lat.mean()),
                     'p50_us':float(np.percentile(lat,50)),'p95_us':float(np.percentile(lat,95)),
                     'p99_us':float(np.percentile(lat,99)),'max_us':float(lat.max())})
    return rows


def write_csv(path, rows):
    keys=list(dict.fromkeys(k for r in rows for k in r if not isinstance(r[k],(list,dict,tuple))))
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');w.writeheader();w.writerows(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--resume',action='store_true',help='reuse matching completed checkpoints')
    a=p.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    # Mandatory model loading; no silent learned-model omission or fallback.
    from algorithms.rins_w.detector import load_trained_detector
    from algorithms.ai_imu.model import ModelBundle
    from algorithms.ai_imu import load_config
    load_trained_detector(MODEL4/'raptor_imunet_s42.pt',MODEL4/'model_card.json')
    ModelBundle.load(load_config(mode='learned').model_dir())
    sources={str(f.relative_to(ROOT)):sha(f) for tree in ('algorithms','analysis','calibration','configs')
             for f in sorted((ROOT/tree).rglob('*')) if f.is_file() and f.suffix in ('.py','.yaml','.json')}
    sources.update({str(f.relative_to(ROOT)):sha(f) for f in sorted((ROOT/'models').rglob('*'))
                    if f.is_file() and f.suffix in ('.pt','.npz','.json')})
    computation=computation_sources(sources)
    fingerprint=hashlib.sha256(json.dumps(computation,sort_keys=True).encode()).hexdigest()
    import torch, matplotlib, yaml
    manifest={'format':VERSION,'fingerprint':fingerprint,'source_sha256':sources,'seed_base':SEED_BASE,
              'held_out_count':COUNT,'methods':METHODS,'python':platform.python_version(),
              'platform':platform.platform(),'cpu':platform.processor(),'numpy':np.__version__,
              'initialization':'shared S1 nominal p/v/q/bg/ba at same epoch; native covariance priors retained',
              'versions':{'torch':torch.__version__,'numpy':np.__version__,'matplotlib':matplotlib.__version__,
                          'PyYAML':yaml.__version__},
              'thread_environment':{k:os.environ.get(k) for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS',
                                                                    'MKL_NUM_THREADS')}}
    old=OUT/'manifest.json'
    if a.resume and old.exists():
        previous=json.loads(old.read_text())
        if computation_sources(previous['source_sha256'])!=computation:
            raise RuntimeError('checkpoint source/model fingerprint mismatch; use a fresh output run')
        manifest['checkpoints_from_fingerprint']=previous['fingerprint']
    from analysis.calibration_study.registry import Registry
    reg=Registry()
    # One registered validation rotation per axis: the alphabetically first whose stationary startup window the
    # shared S1 initializer accepts (every method starts from it). Decided before any method runs; never by error.
    tags,rejected=['IMUSTATICV1'],[]
    for axis in ('x','y','z'):
        for t in sorted(t for t in reg.references if reg.axis_of[t]==axis and reg.role(t)=='validation'):
            if startup_accepted(t):
                tags.append(t);break
            rejected.append({'tag':t,'reason':'shared S1 stationary startup window rejected (motion in the window)'})
    manifest['real_recordings']={'selected':tags,'rejected_candidates':rejected}
    dump(old,manifest)
    jobs=[('synthetic',s) for s in specs()]+[('real',t) for t in tags]
    import concurrent.futures as cf
    import multiprocessing as mp
    allrows=[]
    with cf.ProcessPoolExecutor(max_workers=a.workers,mp_context=mp.get_context('spawn'),initializer=worker_init) as pool:
        pending={}
        for kind,spec in jobs:
            name=(spec[0]+'_'+str(spec[1])) if kind=='synthetic' else spec
            dest=OUT/(name+'.json')
            if a.resume and dest.exists():
                allrows+=json.loads(dest.read_text());print('reused',name,flush=True);continue
            pending[pool.submit(synthetic_task if kind=='synthetic' else real_task,spec)]=(dest,name)
        for f in cf.as_completed(pending):
            dest,name=pending[f];rows=f.result();dump(dest,rows);allrows+=rows
            print('completed',name,flush=True)
    worker_init()
    bench=OUT/'latency.json'
    latency=json.loads(bench.read_text()) if a.resume and bench.exists() else benchmark()
    dump(bench,latency)
    allrows.sort(key=lambda r:(r['partition'],r['case'],METHODS.index(r['method'])))
    dump(OUT/'results.json',allrows);write_csv(OUT/'results.csv',allrows);write_csv(OUT/'latency.csv',latency)
    from .report import write
    write(allrows,latency,manifest,OUT)
    print('report:',OUT/'report.md',flush=True)


if __name__=='__main__':
    main()
