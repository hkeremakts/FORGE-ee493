"""Validate actual Webots telemetry, never synthesizes evidence."""
import argparse
import json
import math
from pathlib import Path
R=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--log-root',type=Path,default=R/'logs')
parser.add_argument('--output',type=Path,help='Optional new result path; existing files are never replaced')
args=parser.parse_args()
LOG_ROOT=args.log_root.resolve()
def load(run,name): return [json.loads(l) for l in (LOG_ROOT/run/name).read_text().splitlines()]
def summary(run): return json.loads((LOG_ROOT/run/'summary.json').read_text())
a=summary('nominal'); r=load('nominal','raptor.jsonl'); e=load('nominal','evaluation.jsonl')
assert len(a['anchors'])==4 and len(a['waypoints'])==5
assert a['robot_displacement_max']>1 and a['target_displacement_max']>0.5
assert not a['elevated_collision']
assert r[-1]['waypoint_index']==5
assert any(abs(t['cmd_vel'][1])>0.2 for t in r)
assert any(t['cmd_vel'][0]>0.2 for t in r)
assert r[-1]['wheel_commands']==[0,0]
assert all(t['camera_bytes']==320*240*4 for t in r)
assert all(math.isfinite(v) for t in r for values in t['imu'].values() for v in values)
assert sum(len(t['uwb']) for t in r)>800
# Check actual delivered ranges against geometry at acquisition time.
bytime={round(t['stamp'],6):t['robot_position'] for t in e}; errors=[]
for row in r:
    for packet in row['uwb']:
        p=bytime[round(packet['stamp'],6)]
        assert packet['received_stamp']>=packet['stamp']+0.064-1e-9
        for m in packet['ranges']: errors.append(m['range_m']-math.dist(p,a['anchors'][m['anchor_id']]))
rmse=(sum(x*x for x in errors)/len(errors))**0.5
assert 0.015<rmse<0.025
b=summary('repeat'); er=load('repeat','evaluation.jsonl')
# Same packets, times and anchors; ranges within the 1e-6 m used for positions below (Windows physics repeats to about 1e-8 m).
def packets(rows): return [(u['stamp'],u['received_stamp'],[m['anchor_id'] for m in u['ranges']]) for x in rows for u in x['uwb']]
def ranges(rows): return [m['range_m'] for x in rows for u in x['uwb'] for m in u['ranges']]
rr=load('repeat','raptor.jsonl')
assert packets(r)==packets(rr)
assert all(abs(x-y)<1e-6 for x,y in zip(ranges(r),ranges(rr)))
assert len(e)==len(er)
max_delta=max(math.dist(x['robot_position'],y['robot_position']) for x,y in zip(e,er))
assert max_delta<1e-6
c=summary('collision'); assert c['elevated_collision']; assert c['final_position'][0]<1.05
wall=summary('wall'); assert wall['elevated_collision']; assert wall['final_position'][0]<4.82
# Ground truth verifies arrival, but never drives operational navigation.
arrivals=[]
previous_index=0
for row,truth in zip(r,e):
    if row['waypoint_index']>previous_index:
        goal=a['waypoints'][previous_index]
        error=math.dist(goal[:2],truth['robot_position'][:2]); assert error<0.15
        arrivals.append(error); previous_index=row['waypoint_index']
assert len(arrivals)==5
result={'waypoint_arrival_errors_m':arrivals,'boundary_collision_confirmed':True,'status':'PASS','waypoints_completed':r[-1]['waypoint_index'],'uwb_delivered_range_count':len(errors),'uwb_rmse_m':rmse,'repeat_max_position_delta_m':max_delta,'nominal_collision':a['elevated_collision'],'obstacle_collision_confirmed':c['elevated_collision'],'final_odometry_error_m':math.dist(r[-1]['pose_est'][:2],a['final_position'][:2])}
if args.output:
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x') as output: output.write(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
