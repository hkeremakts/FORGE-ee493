"""Validated SI configuration. Origin is a label; coordinates must use that origin."""
import copy
import hashlib
import json
import math
from pathlib import Path

ALGORITHMS = ('linear_least_squares','precomputed_least_squares','nonlinear_least_squares','weighted_least_squares','robust_localization')

def finite(value):
    return type(value) in (int,float) and math.isfinite(value)

def validate_config(config):
    c=copy.deepcopy(config)
    cs=c['coordinate_system']; unit=cs['unit']
    if unit not in ('m','cm','mm'): raise ValueError('unit must be m, cm or mm')
    scale={'m':1.,'cm':.01,'mm':.001}[unit]
    for key in ('width','height'):
        if not finite(cs[key]) or cs[key]<=0: raise ValueError('invalid field size')
        cs[key]*=scale
    if cs.get('origin') not in ('bottom_left','top_left','center','custom'): raise ValueError('invalid origin')
    cs['unit']='m'
    ids=set()
    for a in c['anchors']:
        if type(a['id']) is not int or a['id'] in ids: raise ValueError('duplicate/invalid anchor ID')
        ids.add(a['id'])
        if type(a.get('enabled',True)) is not bool: raise ValueError('enabled must be boolean')
        a.setdefault('enabled',True)
        for axis in ('x','y','z'):
            if not finite(a.get(axis)): raise ValueError('nonfinite coordinate')
            a[axis]*=scale
    if not finite(c['tag']['height']): raise ValueError('invalid tag height')
    c['tag']['height']*=scale
    l=c.setdefault('localization',{})
    l.setdefault('algorithm','precomputed_least_squares')
    if l['algorithm'] not in ALGORITHMS: raise ValueError('unknown algorithm')
    for key,default in [('variance_m2',.01),('max_age_s',.3),('max_skew_s',.1),('max_condition',1e5),('residual_limit_m',.3),('time_budget_ms',5.)]:
        l.setdefault(key,default)
        if not finite(l[key]) or l[key]<=0: raise ValueError('invalid '+key)
    l.setdefault('max_iterations',15)
    if type(l['max_iterations']) is not int or not 1<=l['max_iterations']<=100: raise ValueError('invalid iteration limit')
    cal=c.setdefault('calibration',{'bias_m':0.})
    if not finite(cal.get('bias_m',0)): raise ValueError('invalid bias')
    c['version']=hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()[:16]
    return c

def load_config(path):
    text=Path(path).read_text(encoding='utf-8')
    try: config=json.loads(text)
    except json.JSONDecodeError:
        import yaml
        config=yaml.safe_load(text)
    return validate_config(config)
