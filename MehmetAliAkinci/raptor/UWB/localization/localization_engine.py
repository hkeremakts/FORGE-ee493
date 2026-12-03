"""Local Python fusion boundary: ranges and positions are separate records."""
import math
import time
from .coordinate_system import finite
from .geometry_analysis import geometry,inverse2
from .linear_least_squares import solve as linear
from .precomputed_least_squares import PrecomputedSolver
from .nonlinear_least_squares import solve as nonlinear

class LocalizationEngine:
    def __init__(self,config):
        self.config=config; self.cached=PrecomputedSolver(); self.warm=None
    def update_config(self,validated_config):
        self.config=validated_config; self.cached.clear(); self.warm=None
    def solve(self,measurements,now=None):
        start=time.perf_counter(); now=time.monotonic() if now is None else now
        c=self.config; l=c['localization']; algorithm=l['algorithm']
        out=dict(timestamp_monotonic_s=now,configuration_version=c['version'],algorithm_id=algorithm,valid=False,quality='invalid',position_covariance_m2=None,excluded=[],x_m=None,y_m=None)
        anchors=[]; ranges=[]; raw=[]; times=[]; ids=[]; variances=[]
        by_id={}
        for m in measurements:
            if m.get('anchor_id') in by_id:
                out['reason']='duplicate measurement ID'; return self._finish(out,start)
            by_id[m.get('anchor_id')]=m
        for a in c['anchors']:
            if not a['enabled']: continue
            m=by_id.get(a['id']); reason=None
            if m is None: reason='missing'
            elif m.get('status')!='OK' or not finite(m.get('range_m')) or m['range_m']<=0: reason='invalid range/status'
            elif not finite(m.get('monotonic_s')) or not 0<=now-m['monotonic_s']<=l['max_age_s']: reason='stale/future'
            elif not finite(m.get('variance_m2',l['variance_m2'])) or m.get('variance_m2',l['variance_m2'])<=0: reason='invalid variance'
            if reason:
                out['excluded'].append({'anchor_id':a['id'],'reason':reason}); continue
            calibrated=m['range_m']-c.get('calibration',{}).get('bias_m',0.)
            if calibrated<=0 or calibrated<abs(a['z']-c['tag']['height']):
                out['excluded'].append({'anchor_id':a['id'],'reason':'range shorter than vertical separation'}); continue
            anchors.append((a['x'],a['y'],a['z'])); ranges.append(calibrated); raw.append(m['range_m'])
            times.append(m['monotonic_s']); ids.append(a['id']); variances.append(m.get('variance_m2',l['variance_m2']))
        out.update(active_anchor_count=len(ids),anchor_ids=ids,raw_ranges_m=raw,calibrated_ranges_m=ranges,filtered_ranges_m=None)
        if len(ids)<3: out['reason']='insufficient anchors'; return self._finish(out,start)
        if max(times)-min(times)>l['max_skew_s']: out['reason']='asynchronous measurements'; return self._finish(out,start)
        h=c['tag']['height']
        try:
            if algorithm=='precomputed_least_squares':
                pos,condition=self.cached.solve(anchors,ranges,h,l['max_condition']); converged=True; iterations=0
            else:
                _,_,condition=geometry(anchors,l['max_condition'])
                pos=linear(anchors,ranges,h,l['max_condition']); converged=True; iterations=0
                if algorithm!='linear_least_squares':
                    # Warm start is used only for close temporal trajectories, never across config changes.
                    initial=self.warm if self.warm and math.dist(self.warm,pos)<1 else pos
                    pos,converged,iterations=nonlinear(anchors,ranges,h,initial,
                        variances=variances if algorithm in ('weighted_least_squares','robust_localization') else None,
                        robust=algorithm=='robust_localization',max_iterations=l['max_iterations'],time_budget_ms=l['time_budget_ms'])
            x,y=pos
            residuals=[math.sqrt((x-a[0])**2+(y-a[1])**2+(h-a[2])**2)-r for a,r in zip(anchors,ranges)]
            rmse=math.sqrt(sum(e*e for e in residuals)/len(residuals))
            reliable=converged and rmse<=l['residual_limit_m'] and all(map(math.isfinite,pos))
            out.update(x_m=x,y_m=y,residuals_m=residuals,residual_rmse_m=rmse,geometry_condition=condition,iterations=iterations,converged=converged,valid=reliable,quality='nominal' if reliable and len(ids)>=4 else 'low',reason=None if reliable else 'residual or convergence failure')
            # Approximate local Fisher covariance; optimistic under bias/NLOS and correlated errors.
            aa=bb=cc=0.
            for a,v in zip(anchors,variances):
                d=max(1e-9,math.sqrt((x-a[0])**2+(y-a[1])**2+(h-a[2])**2))
                jx,jy=(x-a[0])/d,(y-a[1])/d
                aa+=jx*jx/v; bb+=jx*jy/v; cc+=jy*jy/v
            cov,_=inverse2(aa,bb,cc,l['max_condition'])
            out['position_covariance_m2']=[[cov[0],cov[1]],[cov[1],cov[2]]]
            out['covariance_note']='Local independent-range approximation; not validated physical covariance'
            if reliable: self.warm=pos
        except (ValueError,OverflowError) as exc:
            out['reason']=str(exc)
        return self._finish(out,start)
    @staticmethod
    def _finish(out,start):
        out['computation_ms']=(time.perf_counter()-start)*1000
        return out
