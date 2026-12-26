from pathlib import Path
import json
R=Path(__file__).resolve().parents[1]
def write(p,s):
    # LF on every OS so regenerated files stay byte-identical on Windows and Linux.
    with open(R/p,'w',newline='\n') as f: f.write(s)
cfg={'seed':42,'timestep_ms':32,'duration_s':90,'wheel_radius':0.08,'track_width':0.36,'tag_height':0.16,'anchors':{'A1':[-4.7,-4.7,2.0],'A2':[4.7,-4.7,2.0],'A3':[4.7,4.7,2.0],'A4':[-4.7,4.7,2.0]},'waypoints':[[-2,-3],[-2,-1],[-3,-1],[-3,-2],[-3,-3]],'uwb':{'rate_hz':10,'sigma':0.02,'bias':{},'failed':[],'dropout':0.0,'packet_loss':0.0,'latency':0.064,'faults':[]}}
if (R/'configs/simulation.json').exists(): cfg=json.loads((R/'configs/simulation.json').read_text())
else: write('configs/simulation.json',json.dumps(cfg,indent=2)+'\n')
p='''#VRML_SIM R2025a utf8
PROTO RaptorRobot [ field SFVec3f translation -3 -3 0.16 field SFString name "RAPTOR" field SFString controller "raptor_controller" field SFColor color 0.1 0.35 0.8 ] {
Robot { translation IS translation name IS name controller IS controller children [
Shape { appearance PBRAppearance { baseColor IS color roughness 0.7 metalness 0 } geometry Box { size 0.42 0.28 0.14 } }
Accelerometer { name "accelerometer" } Gyro { name "gyro" }
Camera { translation 0.22 0 0.09 name "camera" width 320 height 240 fieldOfView 1.2 near 0.02 }
Receiver { name "uwb" channel 7 }
'''
for name,y in [('left',cfg['track_width']/2),('right',-cfg['track_width']/2)]:
 p+=f'''HingeJoint {{ jointParameters HingeJointParameters {{ axis 0 1 0 anchor 0 {y} -0.08 }} device [ RotationalMotor {{ name "{name}_motor" maxVelocity 12 maxTorque 3 }} PositionSensor {{ name "{name}_encoder" }} ] endPoint Solid {{ name "{name}_wheel" translation 0 {y} -0.08 rotation 1 0 0 1.57079632679 children [ Shape {{ appearance PBRAppearance {{ baseColor 0.05 0.05 0.05 roughness 1 metalness 0 }} geometry Cylinder {{ radius 0.08 height 0.04 }} }} ] boundingObject Cylinder {{ radius 0.08 height 0.04 }} physics Physics {{ density -1 mass 0.15 }} }} }}\n'''
for x in [-0.15,0.15]:
 p+=f'''Solid {{ name "caster_{x}" translation {x} 0 -0.13 contactMaterial "caster" children [ Shape {{ geometry Sphere {{ radius 0.03 }} }} ] boundingObject Sphere {{ radius 0.03 }} physics Physics {{ density -1 mass 0.03 }} }}\n'''
p+=''' ] boundingObject Box { size 0.42 0.28 0.14 } physics Physics { density -1 mass 3 centerOfMass [ 0 0 -0.02 ] } } }
'''
p=p.replace('radius 0.08', f"radius {cfg['wheel_radius']}").replace('0 -0.13',f"0 {-cfg['wheel_radius']-0.05}").replace('mass 3 ',f"mass {cfg['chassis_mass_kg']} ").replace('width 320 height 240 fieldOfView 1.2',f"width {cfg['camera']['width']} height {cfg['camera']['height']} fieldOfView {cfg['camera']['field_of_view']}").replace('translation -3 -3 0.16',f"translation -3 -3 {cfg['wheel_radius']+0.08}")
write('protos/RaptorRobot.proto',p)
w='''#VRML_SIM R2025a utf8
EXTERNPROTO "../protos/RaptorRobot.proto"
WorldInfo { basicTimeStep 32 coordinateSystem "ENU" randomSeed 42 contactProperties [ ContactProperties { material1 "caster" material2 "default" coulombFriction [ 0.01 ] } ] }
Viewpoint { fieldOfView 1.0 orientation 0 1 0 1.57079632679 position 0 0 22 }
Background { skyColor [ 0.16 0.19 0.23 ] }
DirectionalLight { direction -0.4 0.3 -1 intensity 1 }
'''
def box(name,pos,size,color,collision=True):
 return f'DEF {name} Solid {{ translation {" ".join(map(str,pos))} name "{name}" children [ Shape {{ appearance PBRAppearance {{ baseColor {color} roughness 1 metalness 0 }} geometry Box {{ size {" ".join(map(str,size))} }} }} ] '+(f'boundingObject Box {{ size {" ".join(map(str,size))} }}' if collision else '')+' }\n'
w+=box('FLOOR',[0,0,-0.1],[10.2,10.2,0.2],'0.65 0.65 0.65')
for n,pos,sz in [('NORTH',[0,5.1,0.5],[10.4,0.2,1]),('SOUTH',[0,-5.1,0.5],[10.4,0.2,1]),('EAST',[5.1,0,0.5],[0.2,10,1]),('WEST',[-5.1,0,0.5],[0.2,10,1])]: w+=box(n,pos,sz,'0.3 0.35 0.4')
for i,(x,y,z) in enumerate(cfg['anchors'].values(),1): w+=box(f'A{i}',[x,y,z],[0.15,0.15,0.15],['1 0.2 0.2','0.2 1 0.2','0.2 0.2 1','1 1 0.2'][i-1])
for i,(x,y) in enumerate(cfg['waypoints'],1): w+=box(f'WP{i}',[x,y,0.003],[0.2,0.2,0.006],'1 0.6 0',False)
w+=box('SAFE_ZONE',[-3,-3,0.001],[1.2,1.2,0.002],'0.1 0.65 0.25',False)
for i,(x,y) in enumerate([(0,0),(1.7,1.2),(1.5,-2)],1): w+=box(f'OBSTACLE{i}',[x,y,0.4],[0.8,0.8,0.8],'0.55 0.3 0.15')
w+='DEF RAPTOR RaptorRobot { }\nDEF TARGET RaptorRobot { translation 2 3 0.16 name "TARGET" color 0.9 0.1 0.15 }\nDEF EVALUATOR Robot { supervisor TRUE controller "evaluator" children [ Emitter { name "uwb_tx" channel 7 } ] }\n'
w=w.replace('basicTimeStep 32',f"basicTimeStep {cfg['timestep_ms']}").replace('randomSeed 42',f"randomSeed {cfg['seed']}").replace('translation 2 3 0.16',f"translation 2 3 {cfg['wheel_radius']+0.08}")
write('worlds/raptor_arena.wbt',w)
# The source project's legacy worlds/ entry point and controller symlinks are not
# reproduced here: this folder is itself the Webots project root.
