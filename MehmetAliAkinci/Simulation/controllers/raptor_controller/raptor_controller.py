"""Operational controller: encoder odometry and known start pose; no supervisor API."""
import json
import math
import os
from pathlib import Path
from controller import Robot
ROOT = Path(__file__).resolve().parents[2]
cfg = json.loads((ROOT/'configs/simulation.json').read_text())
robot = Robot()
dt_ms = int(robot.getBasicTimeStep())
motion=cfg['motion']
is_target = robot.getName() == 'TARGET'
motors = [robot.getDevice(n+'_motor') for n in ('left', 'right')]
encoders = [robot.getDevice(n+'_encoder') for n in ('left', 'right')]
for motor, encoder in zip(motors, encoders):
    motor.setPosition(float('inf')); motor.setVelocity(0); encoder.enable(dt_ms)
acc, gyro, camera, rx = [robot.getDevice(n) for n in ('accelerometer','gyro','camera','uwb')]
for sensor in (acc, gyro, camera, rx): sensor.enable(dt_ms)
x,y,yaw = (2,3,0) if is_target else (-3,-3,0)
previous = None
index = 0
waypoints = [[3,3],[3,2],[2,2],[2,3]] if is_target else cfg['waypoints']
logdir = Path(os.environ.get('RAPTOR_LOG_DIR', str(ROOT/'logs/latest')))
logdir.mkdir(parents=True,exist_ok=True)
log = (logdir/(robot.getName().lower()+'.jsonl')).open('w')
bridge = None
if os.environ.get('RAPTOR_ROS') == '1' and not is_target:
    import sys
    sys.path.insert(0,str(ROOT/'ros2_ws/src/raptor_bridge'))
    from bridge import SensorBridge
    bridge = SensorBridge()

def command(v,w):
    speeds = [(v-w*cfg['track_width']/2)/cfg['wheel_radius'], (v+w*cfg['track_width']/2)/cfg['wheel_radius']]
    for motor,speed in zip(motors,speeds): motor.setVelocity(max(-12,min(12,speed)))
    return speeds

while robot.step(dt_ms) != -1:
    now=robot.getTime()
    angles=[e.getValue() for e in encoders]
    if previous is not None:
        dl,dr=[(a-b)*cfg['wheel_radius'] for a,b in zip(angles,previous)]
        turn=gyro.getValues()[2]*dt_ms/1000; distance=(dr+dl)/2
        x+=distance*math.cos(yaw+turn/2); y+=distance*math.sin(yaw+turn/2); yaw+=turn
    previous=angles
    packets=[]
    while rx.getQueueLength():
        packet=json.loads(rx.getString()); rx.nextPacket()
        if not is_target: packets.append(packet)
    # Known-start odometry is a milestone placeholder, not UWB fusion.
    if index < len(waypoints):
        gx,gy=waypoints[index]; error=math.hypot(gx-x,gy-y)
        if error < motion['waypoint_tolerance']: index+=1
        heading=math.atan2(gy-y,gx-x)-yaw
        heading=math.atan2(math.sin(heading),math.cos(heading))
        v=min(motion['max_linear_speed'],motion['distance_gain']*error) if abs(heading)<motion['heading_gate'] else 0
        w=max(-motion['max_angular_speed'],min(motion['max_angular_speed'],motion['heading_gain']*heading))
    else:
        v=w=0
        if is_target: index=0
    if not is_target and now < motion['startup_delay']: v=w=0
    if os.environ.get('RAPTOR_COLLISION') in ('1','wall') and not is_target: v,w=0.3,0
    speeds=command(v,w)
    record={'stamp':now,'pose_est':[x,y,yaw],'encoders':angles,'wheel_commands':speeds,'cmd_vel':[v,w],'waypoint_index':index,'imu':{'acceleration':acc.getValues(),'angular_velocity':gyro.getValues()},'uwb':packets,'camera_bytes':len(camera.getImage()),'state':'COMPLETE' if index==len(waypoints) else 'WAYPOINT'}
    log.write(json.dumps(record)+'\n')
    if bridge: bridge.publish(record,camera)
log.close()
if bridge: bridge.close()
