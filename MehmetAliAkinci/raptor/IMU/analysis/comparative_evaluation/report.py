"""Consolidated tables and figures, with development and fresh evidence separated."""
import json
import numpy as np


def write(rows, latency, manifest, out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from .study import METHODS, dump
    held=[r for r in rows if r['partition']=='held_out']
    aggregates={}
    for partition in sorted({r['partition'] for r in rows}):
        aggregates[partition]={}
        for method in METHODS:
            rs=[r for r in rows if r['partition']==partition and r['method']==method]
            if not rs:continue
            d={}
            for key in ('ate_horizontal_m','position_rmse_3d_m','rte_pct','heading_rmse_deg','endpoint_horizontal_m',
                        'nees_position_per_dof','nees_inside_95_fraction','violation_rmse_horizontal_m'):
                v=[r[key] for r in rs if r.get(key) is not None]
                if v:d[key]={'median':float(np.median(v)),'mean':float(np.mean(v)),'n':len(v)}
            d['false_zupt_updates']=sum(r.get('false_zupt_updates',0) for r in rs)
            d['covariance_bad_snapshots']=sum(r.get('covariance_bad_snapshots',0) for r in rs)
            aggregates[partition][method]=d
    dump(out/'summary.json',aggregates)
    fig,axs=plt.subplots(2,2,figsize=(13,8),layout='constrained')
    for ax,key,title in zip(axs.flat,('ate_horizontal_m','rte_pct','heading_rmse_deg','endpoint_horizontal_m'),
                          ('Horizontal ATE / RMSE (m)','RTE (%)','Wrapped yaw RMSE (deg)','Endpoint drift (m)')):
        data=[[r[key] for r in held if r['method']==m and r.get(key) is not None] for m in METHODS]
        ax.boxplot(data,labels=METHODS,showfliers=True)
        ax.tick_params(axis='x',rotation=65,labelsize=8);ax.set_ylabel(title);ax.grid(axis='y',alpha=.3)
        ax.set_yscale('symlog',linthresh=.01)
    fig.suptitle('Fresh independent synthetic seeds; shared nominal initialization; 12 trajectories')
    fig.savefig(out/'held_out_comparison.png',dpi=160);plt.close(fig)
    fig,axs=plt.subplots(1,3,figsize=(15,5),layout='constrained')
    slip=[r for r in held if 'slip' in r.get('tags',[])]
    axs[0].bar(METHODS,[np.median([r['ate_horizontal_m'] for r in slip if r['method']==m]) for m in METHODS]);axs[0].set_ylabel('Slip-tagged trajectory ATE median (m)')
    axs[1].bar(METHODS,[aggregates['held_out'][m]['nees_position_per_dof']['median'] for m in METHODS]);axs[1].axhline(1,color='red');axs[1].set_ylabel('Median position NEES / dof');axs[1].set_yscale('symlog',linthresh=.1)
    axs[2].bar(METHODS,[r['p95_us']/1000 for r in latency]);axs[2].axhline(10,color='red');axs[2].set_ylabel('Serial CPU latency p95 (ms)')
    for ax in axs:ax.tick_params(axis='x',rotation=65,labelsize=8)
    fig.savefig(out/'slip_consistency_latency.png',dpi=160);plt.close(fig)
    lines=['# Unified S1-S5 independent evaluation','',
           'Evidence date: 2026-12-14. Simulation and PC replay only; no retraining, Git operations or Pi access.',
           '', '## Reproduce', '', 'From `MehmetAliAkinci/raptor/IMU`:', '',
           '```powershell','python -m analysis.comparative_evaluation --workers 4','```','',
           'Requires the existing numpy, torch, matplotlib, PyYAML environment, both pinned upstream sources, the S4 model bundle in `models/rins_w/s42/` and the configured S5 bundle. `--resume` reuses per-case checkpoints only if every computation source, configuration and model hash matches (report rendering excluded). Delete no baselines; a source mismatch deliberately refuses reuse.',
           '', '## Protocol and scope', '',
           '- Eight variants: S1 strapdown, S2 ZUPT/ZARU, S3 NHC-only and NHC+ZUPT+ZARU, S4 heuristic and learned detector, S5 fixed and learned covariance. All receive the same materialized raw samples, calibration profile B, mounting, lever arm, nominal initial p/v/q/biases, and exact timestamp sequence. Assertions enforce the initialization and interval invariants.',
           '- Fresh test set: 12 trajectories, seeds 2027011900–2027011911, fixed before scoring. Existing S5 vehicle generator reused; no tuning or training. Four motion templates and randomized slip/bumps/vibration/mounting/lever arm. This tests fresh noise and mission parameters within a known synthetic family, not transfer to unseen real dynamics.',
           '- Development/regression evidence is separate: all eight S3 named scenarios and S2 06/07/11b/17c. These were previously evaluated or used during development; their results are not independent held-out evidence. S4 and S5 training seed ranges overlap despite earlier claims of distinct seed ranges; new seeds are disjoint from both.',
           '- S4 evaluation-only adapter replaces its extra N_init alignment with the common S1 stationary initializer. It keeps native propagation, detector and updates, starts at the identical causal epoch, and performs no fitted yaw/trajectory alignment. Therefore these S4 numbers are controlled-initialization results, not a reproduction of native S4 startup. Native covariance priors and S5 learned process/initial covariance factors remain part of each algorithm.',
           '- Real regression: full IMUSTATICV1 and one registered validation hand rotation per axis: the alphabetically first whose stationary startup window the shared S1 initializer accepts (checked before any method runs, never by error; rejected candidates in manifest.json). Raw file checksums are verified before and after. Static p=0 is supported by acquisition conditions. Hand-turn references support only total rotation, never position/trajectory accuracy. Sensor mounting and lever arm remain unmeasured on the robot.',
           '', '## Metrics and mathematical review', '',
           '- ATE is unaligned horizontal position RMSE; 3D RMSE is separate. RTE reuses S5 body-frame relative displacement windows of 1/2/4 m, normalized by window length. No available windows yields null. Endpoint is final position error, also normalized by distance where nonzero.',
           '- Heading is wrapped Euler yaw difference, not the z component of the SO(3) logarithm used in prior reports. Euler yaw is ill-conditioned near vertical pitch; real hand rotations use the existing accumulated navigation-vertical twist metric instead.',
           '- False ZUPT counts accepted zero-velocity updates while true sensor speed exceeds 0.01 m/s. Counts are update events, not falsely claimed elapsed seconds: S2/S3 and S4 have different update rates. In-place rotation alone is not translation; vibration below this speed is tolerated. These labels are used only in scoring.',
           '- Slip tolerance is shown both on slip-tagged missions and within declared violation windows (which can include bumps). No external slip observation exists. Horizontal constant velocity remains unobservable from IMU alone.',
           '- Position NEES uses each estimator\'s full 3x3 position covariance, sampled every second; exact chi-square(3) 95% limits 0.2157952826–9.3484036045. It is descriptive, not an independent-sample hypothesis test: epochs are correlated, and only 12 independent trajectories exist. Zero/singular startup covariance is excluded. PSD/finite health alone does not establish consistency.',
           '- Confirmed S4 correction: standard_covariance used +[p] and +[v] in the left-multiplicative invariant-to-additive mapping. Since Exp(dtheta)p = p - [p]dtheta, both signs must be negative. A finite-difference test of upstream state_update verifies the correction with cross-covariances. Only exported uncertainty changes; internal P, updates and numerical trajectories are unchanged. Older S4 NEES claims are not valid evidence until recomputed with this mapping.',
           '- Test correction: test_recover_interrupted now fixes file mtimes and the clock, explicitly rejects future/recent writes, then recovers only after the unchanged 30 s guard. No integrity check was disabled.',
           '- S5 covariance mapping uses the correct negative skew sign. S4/S5 native constraints and lever conventions were inspected; S5 estimates residual mounting and lever states whereas S3/S4 use configured values. Thus this is a system comparison, not an ablation isolating only one network.',
           '', '## Fresh held-out results', '',
           '| Method | ATE median m | 3D RMSE median m | RTE median % | Heading RMSE median deg | Endpoint median m | Position NEES/dof median | False ZUPT events |',
           '|---|---:|---:|---:|---:|---:|---:|---:|']
    for m in METHODS:
        d=aggregates['held_out'][m]
        vals=[d[k]['median'] for k in ('ate_horizontal_m','position_rmse_3d_m','rte_pct','heading_rmse_deg','endpoint_horizontal_m','nees_position_per_dof')]
        lines.append('| '+m+' | '+' | '.join(f'{v:.4g}' for v in vals)+f" | {d['false_zupt_updates']} |")
    lines+=['','![Held-out comparison](held_out_comparison.png)','','![Slip, consistency and latency](slip_consistency_latency.png)',
            '', '## PC CPU latency', '', 'Serial, one torch thread, 1,000 navigation outputs per variant after discarding the first second; raw calibration and processing included, model construction excluded. Pool timings in JSON are not deployment latency. This is one run on '+manifest['cpu']+'; no hard real-time or Pi claim.',
            '', '| Method | Mean us | p95 us | p99 us |','|---|---:|---:|---:|']
    for r in latency:lines.append(f"| {r['method']} | {r['mean_us']:.1f} | {r['p95_us']:.1f} | {r['p99_us']:.1f} |")
    lines+=['','## Real recordings (regression only)','','| Recording | Method | Final horizontal displacement m | Rotation error deg |','|---|---|---:|---:|']
    for r in rows:
        if r['partition']=='real_regression':
            val=r.get('rotation_error_deg');lines.append(f"| {r['case']} | {r['method']} | {r['endpoint_horizontal_m']:.4g} | {val if val is not None else 'n/a'} |")
    lines+=['','## Limits and S6 decision','','S6 recommendations and the observed test-suite outcome are recorded in `review.md` alongside this generated report. Full machine-readable results include separate development partitions and per-case hashes. The 12 fresh seeds are a bounded comparative test, not a population-level superiority claim. No fabricated dynamic truth, no hardware accuracy claim, no new S6 implementation.',
            '', 'Artifacts: `results.csv`, `results.json`, `summary.json`, `latency.csv`, `manifest.json`, per-case continuation JSON, and the two comparison plots. Existing S1-S5 reports and numerical baselines are preserved.']
    review = out/'review.md'
    if review.exists():
        lines += ['', '---', '', review.read_text(encoding='utf-8')]
    (out/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
