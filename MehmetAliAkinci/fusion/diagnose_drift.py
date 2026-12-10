"""Read-only hardware replay audit. All per-sample traces are RECOMPUTED, not measured.

python -m fusion.diagnose_drift --out fusion/analysis/run_name
Never writes inside a session; refuses to reuse an output directory.
"""
import argparse
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
from unittest.mock import patch

from .core import FusionCore
from .runtime import replay_session, session_config
from .session import load_session
from .estimators import levelled_input


def numeric_difference(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        if a.keys() != b.keys():
            return math.inf
        return max((numeric_difference(a[k], b[k]) for k in a), default=0)
    if isinstance(a, list) and isinstance(b, list):
        return max((numeric_difference(x,y) for x,y in zip(a,b)), default=0) if len(a)==len(b) else math.inf
    if isinstance(a, (float,int)) and isinstance(b, (float,int)):
        return abs(a-b)
    return 0 if a == b else math.inf


def metrics(outputs, t0):
    result = {}
    for source in ('imu', 'fused'):
        rows = [r for r in outputs if r.get('source')==source and r.get('kind')=='estimate']
        if not rows:
            continue
        steps = [(math.hypot(b['x_m']-a['x_m'],b['y_m']-a['y_m']), b) for a,b in zip(rows,rows[1:])]
        step, row = max(steps,key=lambda r:r[0])
        end = rows[-1]
        result[source] = {'max_recorded_step_m': step, 'step_time_s': (row['t_ns']-t0)/1e9,
                          'end_xy_m': [end['x_m'],end['y_m']],
                          'end_distance_from_start_m': math.hypot(end['x_m'],end['y_m']),
                          'end_speed_mps': end.get('speed_mps',math.hypot(end.get('vx_mps',0),end.get('vy_mps',0))),
                          'end_std_xy_m': [end.get('std_x_m'),end.get('std_y_m')]}
        if source == 'imu':
            result[source]['causal_end_xy_m'] = [end['causal_x_m'],end['causal_y_m']]
    result['stops'] = [r for r in outputs if r.get('what')=='stop_correction']
    return result


def variants(cfg, offset):
    """label -> configuration: as recorded, without the turn hold, strapdown, strapdown with an offset."""
    strapdown = replace(cfg.imu, algorithm='strapdown')
    out = {'old': cfg, 'old_no_turn_hold': replace(cfg, imu=replace(cfg.imu, turn_rate=0)),
           'new': replace(cfg, imu=strapdown)}
    if offset:
        out['new_spin_offset'] = replace(cfg, imu=replace(strapdown, accel_bias_g=tuple(offset)))
    return out


def run(folder, target, offset=None):
    data = load_session(folder)
    cfg = session_config(data.meta)
    raw = [r for r in data.inputs if r['kind']=='imu']
    t0 = data.meta['clock']['session_start_monotonic_ns']
    dts = [(b['t_ns']-a['t_ns'])/1e9 for a,b in zip(raw,raw[1:])]
    result = {'session': folder.name, 'software': data.meta['software'], 'reference': data.meta['reference'],
              'sha256': {n:hashlib.sha256((folder/n).read_bytes()).hexdigest() for n in ('inputs.jsonl','outputs.jsonl','session.json')},
              'raw': {'samples':len(raw),'min_dt_s':min(dts),'max_dt_s':max(dts),
                      'nonpositive_dt':sum(x<=0 for x in dts),
                      'repeat_readings':sum(a['acc_g']==b['acc_g'] and a['gyro_dps']==b['gyro_dps'] for a,b in zip(raw,raw[1:])),
                      'acc_axis_max_g':max(abs(v) for r in raw for v in r['acc_g']),
                      'gyro_axis_max_dps':max(abs(v) for r in raw for v in r['gyro_dps']),
                      'acc_norm_range_g':[min(math.sqrt(sum(v*v for v in r['acc_g'])) for r in raw),max(math.sqrt(sum(v*v for v in r['acc_g'])) for r in raw)]}}
    for label, config in variants(cfg, offset).items():
        traces = []
        original = FusionCore._imu_sample
        def observe(core,event,dt):
            original(core,event,dt)
            if core.phase != 'running' or core.imu_only.state is None:
                return
            s, att, ekf = core.imu_only.state, core.attitude, core.fused.ekf
            acc = att.corrected(*core.mount(event['acc_g']))
            from odometry import q_rotate
            world = q_rotate(att.q,acc)
            traces.append({'t_s':s.t,'dt_s':dt,'raw_acc_g':event['acc_g'],'raw_gyro_dps':event['gyro_dps'],
                           'acc_norm_g':math.sqrt(sum(v*v for v in event['acc_g'])),
                           'state':s._asdict(),'quaternion_body_to_world':att.q,
                           'horizontal_accel_mps2':[world[0]*9.80665,world[1]*9.80665],
                           'quiet_candidate':getattr(att,'quiet_candidate',s.still),
                           'rest_source':getattr(att,'rest_source','legacy_imu_quiet'),
                           'fused_state':list(ekf.x),'fused_covariance':[list(r) for r in ekf.P],
                           'zupt':getattr(ekf,'last_zero_velocity_update',None) if core.fused.last_zupt==s.t else None,
                           'last_ekf_update':getattr(ekf,'last_update',None)})
        with patch.object(FusionCore,'_imu_sample',observe):
            outputs,core,_ = replay_session(folder,config)
        (target/f'{folder.name}_{label}_outputs.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in outputs),encoding='utf-8')
        (target/f'{folder.name}_{label}_recomputed.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in traces),encoding='utf-8')
        result[label] = metrics(outputs,t0)
        result[label]['phase'] = core.phase
        result[label]['valid_until_s'] = traces[-1]['t_s'] if traces else None
        result[label]['session_end_available'] = core.phase == 'running'
        result[label]['fault_events'] = [r for r in outputs if r.get('what') in ('imu_interrupted','fusion_failed','start_failed')]
        result[label]['full_rate_max_causal_step_m'] = max((math.hypot(b['state']['x']-a['state']['x'],b['state']['y']-a['state']['y']) for a,b in zip(traces,traces[1:])),default=0)
        result[label]['max_speed_mps'] = max((math.hypot(r['state']['vx'],r['state']['vy']) for r in traces),default=0)
        result[label]['max_abs_roll_pitch_deg'] = [max((abs(r['state'][k]) for r in traces),default=0) for k in ('roll','pitch')]
        if label == 'old':
            result['baseline_max_numeric_difference'] = numeric_difference(data.outputs,outputs)
        print(folder.name,label,result[label],flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--plot',action='store_true',help='optional matplotlib time-series figures')
    parser.add_argument('--campaign',type=Path,help='also audit an existing IMU-only CSV directory')
    parser.add_argument('sessions',nargs='*',type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    sessions = args.sessions or sorted(Path('fusion/data/sessions').glob('imu_test*'))
    offset = None
    if args.campaign:
        runs, offset = campaign(args.campaign)
        (args.out/'campaign.json').write_text(json.dumps(runs,indent=2)+'\n',encoding='utf-8')
    results = [run(folder,args.out,offset) for folder in sessions]
    (args.out/'summary.json').write_text(json.dumps(results,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    if args.plot:
        for folder in sessions:
            plot(args.out,folder.name)


def campaign(folder):
    """(rows, spin offset of all rotate360 runs in g). Every run with the recorded-era tilt, strapdown without an
    offset and strapdown with the spin offset of the OTHER rotate360 runs (held out, never fitted on itself)."""
    from calibrate_spin import combine, fit
    from odometry import create, Params
    from recording import load
    recordings={path:load(path) for path in sorted(folder.glob('*.csv'))}
    spins={path:fit(data.calibration,data.samples)[0] for path,data in recordings.items()
           if data.meta.get('test')=='rotate360'}
    result=[]
    for path,data in recordings.items():
        others=[offset for other,offset in spins.items() if other!=path]
        held_out=tuple(combine(others)[0]) if others else (0.0,0.0,0.0)
        truth=data.meta.get('truth') or {}
        measured=set(truth.get('measured',[]))
        row={'file':path.name,'truth':truth,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
             'held_out_offset_g':held_out}
        for label,params in (('tilt',Params(algorithm='tilt')),('strapdown',Params(algorithm='strapdown')),
                             ('strapdown_spin_offset',Params(algorithm='strapdown',accel_bias_g=held_out))):
            obj=create(data.calibration,params)
            states=[];fault=None
            for sample in data.samples:
                try:
                    states.append(obj.update(sample))
                except ValueError as exc:
                    fault=str(exc);break
            last=states[-1] if states else None
            eligible=last is not None and not fault and {'x_m','y_m'}<=measured
            row[label]={'fault':fault,'processed':len(states),'total':len(data.samples),
                            'last_valid_state':last._asdict() if last else None,
                            'causal_end_error_m':math.hypot(last.x-truth['x_m'],last.y-truth['y_m']) if eligible else None,
                            'retrospective_end_error_m':math.hypot(last.cx-truth['x_m'],last.cy-truth['y_m']) if eligible else None}
        result.append(row)
    return result,(combine(list(spins.values()))[0] if spins else None)


def plot(target,name):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    old,new=([json.loads(l) for l in (target/f'{name}_{label}_recomputed.jsonl').read_text().splitlines()] for label in ('old','new'))
    fig,axs=plt.subplots(4,2,figsize=(14,12),sharex=True)
    ax=axs.ravel(); t=[r['t_s'] for r in old]
    for i,k in enumerate('xyz'):
        ax[0].plot(t,[r['raw_acc_g'][i] for r in old],label=k)
        ax[1].plot(t,[r['raw_gyro_dps'][i] for r in old],label=k)
    for rows,label,style in ((old,'old','--'),(new,'new','-')):
        ts=[r['t_s'] for r in rows]
        for k in ('roll','pitch'):
            ax[2].plot(ts,[r['state'][k] for r in rows],style,label=f'{label} {k}')
        for i,k in enumerate('xy'):
            ax[3].plot(ts,[r['horizontal_accel_mps2'][i] for r in rows],style,label=f'{label} {k}')
            ax[6].plot(ts,[r['state'][k] for r in rows],style,label=f'{label} causal {k}')
            ax[7].plot(ts,[r['fused_state'][i] for r in rows],style,label=f'{label} {k}')
        ax[4].plot(ts,[math.hypot(r['state']['vx'],r['state']['vy']) for r in rows],style,label=label)
        ax[5].plot(ts,[int(r['state']['still']) for r in rows],style,label=f'{label} ZUPT eligible')
    for k in ('cx','cy'):
        ax[6].plot(t,[r['state'][k] for r in old],':',label='old retrospective '+k)
    titles=('Recorded acceleration [g]','Recorded gyro [deg/s]','Recomputed attitude [deg]',
            'Recomputed horizontal acceleration [m/s2]','Recomputed IMU speed [m/s]',
            'Recomputed rest decisions','Recomputed IMU position [m]','Recomputed fused position [m]')
    for a,title in zip(ax,titles):
        a.set_title(title);a.grid(alpha=.2);a.legend(fontsize=7)
    ax[6].set_xlabel('session time [s]');ax[7].set_xlabel('session time [s]')
    fig.suptitle(name+' | no measured trajectory truth; new trace stops on invalid data',fontsize=12)
    fig.tight_layout();fig.savefig(target/(name+'.png'),dpi=130);plt.close(fig)


if __name__ == '__main__':
    main()
