"""Privileged simulation evaluation and UWB geometry. Never sends poses to robot."""
import json
import os
import sys
from pathlib import Path
from controller import Supervisor
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from uwb import UWBModel
cfg=json.loads((ROOT/'configs/simulation.json').read_text())
s=Supervisor(); step=int(s.getBasicTimeStep())
robot=s.getFromDef('RAPTOR'); target=s.getFromDef('TARGET')
for name in ['RAPTOR','TARGET']:
    s.getFromDef(name).enableContactPointsTracking(step,True)
assert all(s.getFromDef('A'+str(i)) for i in range(1,5))
assert all(s.getFromDef('WP'+str(i)) for i in range(1,6))
collision_test=os.environ.get('RAPTOR_COLLISION') in ('1','wall')
if collision_test:
    robot.getField('translation').setSFVec3f(([4.5,-3,0.16] if os.environ.get('RAPTOR_COLLISION')=='wall' else [0.8,-2,0.16])); robot.resetPhysics()
for key,position in cfg['anchors'].items():
    assert s.getFromDef(key).getPosition()==position, 'Regenerate world after changing anchor geometry'
tx=s.getDevice('uwb_tx')
model=UWBModel(cfg['anchors'],cfg['uwb'],cfg['seed'])
logdir=Path(os.environ.get('RAPTOR_LOG_DIR',str(ROOT/'logs/latest'))); logdir.mkdir(parents=True,exist_ok=True)
log=(logdir/'evaluation.jsonl').open('w'); next_sample=0
screenshot=False
initial=None; max_displacement=0; target_start=None; target_motion=0; collision=False; samples=0
while s.step(step)!=-1:
    now=s.getTime(); p=robot.getPosition(); q=target.getPosition()
    if now >= 2 and not screenshot:
        s.exportImage(str(logdir/"arena.jpg"),90); screenshot=True
    if initial is None: initial=p; target_start=q
    max_displacement=max(max_displacement, sum((p[i]-initial[i])**2 for i in (0,1))**0.5)
    target_motion=max(target_motion,sum((q[i]-target_start[i])**2 for i in (0,1))**0.5)
    if now+1e-9>=next_sample:
        model.sample(now,p); next_sample+=1/cfg['uwb']['rate_hz']; samples+=1
    for packet in model.receive(now): tx.send(json.dumps(packet).encode())
    contacts=robot.getContactPoints(True)
    # Floor/wheel contacts are normal; obstacle/wall contacts occur above floor.
    elevated=[c.point for c in contacts if c.point[2]>0.025]
    if elevated: collision=True
    log.write(json.dumps({'stamp':now,'robot_position':p,'target_position':q,'elevated_contacts':elevated})+'\n')
    if now>=float(os.environ.get('RAPTOR_DURATION',cfg['duration_s'])):
        result={'duration':now,'robot_displacement_max':max_displacement,'target_displacement_max':target_motion,'elevated_collision':collision,'final_position':p,'uwb_samples':samples,'anchors':{k:s.getFromDef(k).getPosition() for k in cfg['anchors']},'waypoints':[s.getFromDef('WP'+str(i)).getPosition() for i in range(1,6)]}
        (logdir/'summary.json').write_text(json.dumps(result,indent=2)+'\n'); log.close(); print('RAPTOR_EVALUATION '+json.dumps(result),flush=True); s.simulationQuit(0); break
