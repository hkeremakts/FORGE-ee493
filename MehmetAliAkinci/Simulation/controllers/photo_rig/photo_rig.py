"""High-resolution still camera. Reads a JSON request from its own customData field, moves itself there, saves, answers.

request  {"id": n, "position": [x,y,z], "rotation": [x,y,z,angle], "fov": rad, "file": path}
answer   {"done": n, "ok": bool}
Its camera is enabled only while a picture is taken, so it costs nothing during experiments.
"""
import json

from controller import Supervisor

rig = Supervisor()
step = int(rig.getBasicTimeStep())
camera = rig.getDevice('photo')
me = rig.getSelf()
last = None
while rig.step(step) != -1:
    text = rig.getCustomData()
    request = json.loads(text) if text else {}
    if 'id' not in request or request['id'] == last:
        continue
    last = request['id']
    me.getField('translation').setSFVec3f(request['position'])
    me.getField('rotation').setSFRotation(request['rotation'])
    camera.enable(step)
    camera.setFov(request['fov'])
    if any(rig.step(step) == -1 for _ in range(4)):
        break
    ok = camera.saveImage(request['file'], 95) == 0
    camera.disable()
    me.getField('translation').setSFVec3f([0, 0, 30])
    rig.setCustomData(json.dumps({'done': last, 'ok': ok}))
