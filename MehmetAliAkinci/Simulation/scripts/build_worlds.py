"""Build worlds/raptor_<arena>.wbt from configs/robot.yaml and configs/arenas/*.yaml.

    python scripts/build_worlds.py          # write
    python scripts/build_worlds.py --check  # exit 1 if a world file differs from its configuration

Never writes protos/ (the robot model is hand-maintained) and never touches baseline/, which has its own generator.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from raptor_sim import settings as S  # noqa: E402

CHECK = '--check' in sys.argv


def v(*xs):
    return ' '.join(f'{x:.6g}' for x in xs)


def mat(rgb, rough=0.6, metal=0, extra=''):
    return f'PBRAppearance {{ baseColor {v(*rgb)} roughness {rough} metalness {metal} {extra} }}'


def tex(name, su=1.0, sv=1.0, rough=0.7, metal=0):
    return (f'PBRAppearance {{ baseColorMap ImageTexture {{ url [ "textures/{name}.png" ] }} roughness {rough} '
            f'metalness {metal} textureTransform TextureTransform {{ scale {v(su, sv)} }} }}')


def shape(app, geo, at=(0, 0, 0), rot=(0, 0, 1, 0), shadow=True, define=''):
    return (f'Pose {{ translation {v(*at)} rotation {v(*rot)} children [ {define}Shape {{ appearance {app} geometry {geo} '
            f'castShadows {"TRUE" if shadow else "FALSE"} }} ] }}')


def box(x, y, z):
    return f'Box {{ size {v(x, y, z)} }}'


def cyl(r, h):
    return f'Cylinder {{ radius {v(r)} height {v(h)} subdivision 36 }}'


def solid(name, children, at=(0, 0, 0), yaw=0.0, bound='', define=''):
    b = f'boundingObject {bound}' if bound else ''
    return (f'{define}Solid {{ translation {v(*at)} rotation 0 0 1 {v(yaw)} name "{name}" children [\n  '
            + '\n  '.join(children) + f'\n] {b} }}')


STEEL, DARK, WHITE = mat((.72, .73, .75), .35, 1), mat((.09, .09, .10), .6), mat((.85, .85, .83), .5)


def anchor(k, xyz):
    x, y, z = xyz
    led = f'DEF A{k}_LED PBRAppearance {{ baseColor 0 0 0 roughness 0.4 metalness 0 emissiveColor 0.1 0.9 0.25 }}'
    legs = [shape(DARK, box(.17, .018, .012), (.075 * math.cos(a), .075 * math.sin(a), .008), (0, 0, 1, a))
            for a in (math.pi / 2, math.pi * 7 / 6, math.pi * 11 / 6)]
    face = math.atan2(-y, -x)                          # the module faces the centre of the arena
    module = [shape(WHITE, box(.030, .062, .100)), shape(mat((.04, .30, .16), .5), box(.002, .050, .080), (.0155, 0, 0)),
              shape(mat((.92, .55, .10), .5), box(.003, .022, .016), (.0165, 0, .026)),
              shape(led, box(.003, .006, .006), (.0170, -.016, -.028))]
    label = [shape(tex(f'label_a{k}', rough=.9), 'Plane { size 0.24 0.15 }', (s * .004, 0, .19),
                   S.axis_angle([[0, 0, s], [s, 0, 0], [0, 1, 0]]), False) for s in (1, -1)]
    return '\n'.join([
        f'DEF ANCHOR_{k} Solid {{ translation {v(x, y, 0)} name "anchor A{k}" children [', *legs,
        shape(DARK, cyl(.03, .03), (0, 0, .02)),
        f'DEF A{k}_MAST Pose {{ translation 0 0 {v(z / 2)} children [ Shape {{ appearance {STEEL} geometry '
        f'DEF A{k}_POLE Cylinder {{ radius 0.011 height {v(z)} }} }} ] }}',
        f'DEF A{k}_MODULE Pose {{ translation 0 0 {v(z)} rotation 0 0 1 {v(face)} children [', *module, '] }',
        '] boundingObject Pose { translation 0 0 0.45 children [ Cylinder { radius 0.03 height 0.9 } ] } }',
        f'DEF DBG_LABEL_A{k} Pose {{ translation {v(x, y, z)} rotation 0 0 1 {v(face)} children [', *label, '] }'])


def quads(rects, z):
    """One IndexedFaceSet of horizontal rectangles (cx, cy, sx, sy)."""
    pts, idx = [], []
    for cx, cy, sx, sy in rects:
        n = len(pts)
        pts += [(cx - sx / 2, cy - sy / 2, z), (cx + sx / 2, cy - sy / 2, z), (cx + sx / 2, cy + sy / 2, z),
                (cx - sx / 2, cy + sy / 2, z)]
        idx.append(f'{n} {n + 1} {n + 2} {n + 3} -1')
    return ('IndexedFaceSet { coord Coordinate { point [ ' + ', '.join(v(*p) for p in pts) + ' ] } coordIndex [ '
            + ' '.join(idx) + ' ] }')


def room(a):
    (x0, x1), (y0, y1), h = a['room']['x'], a['room']['y'], a['room']['wall_height']
    w, d, cx, cy = x1 - x0, y1 - y0, (x0 + x1) / 2, (y0 + y1) / 2
    out = [solid('floor', [shape(tex('floor', w / 1.2, d / 1.2, .42), f'Plane {{ size {v(w, d)} }}', (cx, cy, 0))],
                 bound=f'Pose {{ translation {v(cx, cy, -.05)} children [ {box(w + .4, d + .4, .1)} ] }}')]
    # Walls are one-sided planes: an outside viewpoint looks into the room, the robot always sees them.
    for name, at, yaw, length in (('west', (x0, cy), 0, d), ('east', (x1, cy), math.pi, d),
                                  ('south', (cx, y0), math.pi / 2, w), ('north', (cx, y1), -math.pi / 2, w)):
        wall = [shape(tex('wall', length / 1.5, h / 1.5, .9), f'Plane {{ size {v(length, h)} }}', (0, 0, h / 2),
                      S.axis_angle([[0, 0, 1], [1, 0, 0], [0, 1, 0]]), False),
                shape(mat((.20, .24, .29), .7), f'Plane {{ size {v(length, .12)} }}', (.004, 0, .06),
                      S.axis_angle([[0, 0, 1], [1, 0, 0], [0, 1, 0]]), False),
                shape(mat((.15, .42, .45), .7), f'Plane {{ size {v(length, .07)} }}', (.004, 0, 1.12),
                      S.axis_angle([[0, 0, 1], [1, 0, 0], [0, 1, 0]]), False)]
        out.append(solid(f'wall {name}', wall, (*at, 0), yaw,
                         f'Pose {{ translation {v(-.05, 0, h / 2)} children [ {box(.1, length, h)} ] }}'))
    up = S.axis_angle([[0, 0, 1], [1, 0, 0], [0, 1, 0]])
    poster = lambda k, x, y, yaw: solid(f'poster {k} {x:.1f} {y:.1f}', [
        shape(DARK, 'Plane { size 0.74 1.02 }', (.008, 0, 1.72), up, False),
        shape(tex(f'poster_{k}', rough=.6), 'Plane { size 0.70 0.98 }', (.0135, 0, 1.72), up, False)], (x, y, 0), yaw)
    e = .001
    out += [poster(1, x0 + e, cy + .55 * d / 2, 0), poster(2, x0 + e, cy - .45 * d / 2, 0),
            poster(3, x1 - e, cy + .50 * d / 2, math.pi), poster(4, x1 - e, cy - .50 * d / 2, math.pi),
            poster(5, cx - .22 * w, y1 - e, -math.pi / 2), poster(6, cx + .30 * w, y1 - e, -math.pi / 2),
            poster(4, cx - .30 * w, y0 + e, math.pi / 2), poster(1, cx + .10 * w, y0 + e, math.pi / 2)]

    def bench(name, x, y, yaw, items):
        legs = [shape(STEEL, box(.04, .04, .72), (sx * .74, sy * .24, .36)) for sx in (1, -1) for sy in (1, -1)]
        return solid(name, [shape(tex('wood', 1, 1, .5), box(1.6, .58, .035), (0, 0, .735)), *legs, *items], (x, y, 0), yaw,
                     f'Pose {{ translation 0 0 0.38 children [ {box(1.6, .58, .76)} ] }}')
    monitor = [shape(DARK, box(.50, .03, .30), (-.35, .12, 1.02)), shape(DARK, box(.18, .16, .015), (-.35, .12, .76)),
               shape(DARK, box(.04, .03, .14), (-.35, .13, .83)),
               shape(mat((.05, .12, .2), .2, 0, 'emissiveColor 0.05 0.16 0.26'), box(.47, .002, .27), (-.35, .104, 1.02))]
    tools = [shape(mat((.72, .16, .12), .5), box(.34, .20, .18), (.40, .05, .845)),
             shape(mat((.15, .32, .58), .5), box(.22, .26, .10), (.02, -.02, .805))]

    def shelf(name, x, y, yaw):
        parts = [shape(STEEL, box(.03, .03, 1.7), (sx * .43, sy * .15, .85)) for sx in (1, -1) for sy in (1, -1)]
        parts += [shape(mat((.45, .47, .50), .5, .6), box(.9, .34, .02), (0, 0, z)) for z in (.15, .65, 1.15, 1.65)]
        parts += [shape(tex('carton'), box(.30, .26, .24), (-.24, 0, .28)), shape(mat((.86, .62, .14), .6), box(.26, .24, .20), (.2, 0, .26)),
                  shape(mat((.16, .44, .46), .6), box(.34, .24, .22), (-.2, 0, .77)), shape(tex('carton'), box(.24, .24, .30), (.24, 0, .81)),
                  shape(mat((.62, .17, .15), .6), box(.22, .22, .18), (-.28, 0, 1.25)), shape(mat((.24, .28, .52), .6), box(.40, .24, .26), (.16, 0, 1.29))]
        return solid(name, parts, (x, y, 0), yaw, f'Pose {{ translation 0 0 0.85 children [ {box(.92, .36, 1.7)} ] }}')
    door = [shape(mat((.33, .36, .40), .6), 'Plane { size 1.0 2.08 }', (.008, 0, 1.04), up, False),
            shape(mat((.55, .40, .26), .6), 'Plane { size 0.90 2.0 }', (.014, 0, 1.0), up, False),
            shape(STEEL, box(.05, .12, .02), (.05, .36, 1.02), shadow=False)]
    out += [bench('bench 1', cx + .02 * w, y1 - .33, 0, monitor + tools), bench('bench 2', cx - .40 * w, y1 - .33, 0, tools),
            shelf('shelf 1', cx + .43 * w, y1 - .22, 0), shelf('shelf 2', cx + .36 * w, y0 + .22, math.pi),
            solid('door', door, (cx - .08 * w, y0 + .001, 0), math.pi / 2),
            solid('cabinet', [shape(mat((.62, .66, .68), .45, .3), box(.8, .40, 1.2), (0, 0, .6)),
                              *(shape(DARK, box(.12, .012, .015), (0, .204, z)) for z in (.3, .6, .9))],
                  (cx + .25 * w, y1 - .22, 0), math.pi, f'Pose {{ translation 0 0 0.6 children [ {box(.8, .4, 1.2)} ] }}'),
            # one-sided, seen from below only: overhead and outside views look through it
            shape(tex('ceiling', w / 2.4, d / 2.4, .9), f'Plane {{ size {v(w, d)} }}', (cx, cy, h), (1, 0, 0, math.pi), False)]
    return out


def obstacle(i, o):
    (x, y), (sx, sy, sz), yaw = o['at'], o['size'], math.radians(o['yaw'])
    if o['type'] == 'drum':
        parts = [shape(mat((.16, .36, .62), .45, .2), cyl(sx / 2, sz), (0, 0, sz / 2))]
        parts += [shape(WHITE, cyl(sx / 2 + .004, .05), (0, 0, sz * f)) for f in (.28, .72)]
        bound = cyl(sx / 2, sz).replace(' subdivision 36', '')
    elif o['type'] == 'barrier':
        parts, bound = [shape(tex('hazard', 1, 1, .6), box(sx, sy, sz), (0, 0, sz / 2))], box(sx, sy, sz)
    else:
        parts, bound = [shape(tex('carton'), box(sx, sy, sz), (0, 0, sz / 2))], box(sx, sy, sz)
    return solid(f'obstacle {i}', parts, (x, y, 0), yaw, f'Pose {{ translation 0 0 {v(sz / 2)} children [ {bound} ] }}')


def target(a):
    red = mat((.80, .05, .05), .4)
    parts = [shape(red, box(.34, .24, .12), (0, 0, .12)), shape(red, cyl(.09, .26), (0, 0, .31)),
             f'Pose {{ translation 0 0 .47 children [ Shape {{ appearance {red} geometry Sphere {{ radius 0.10 subdivision 4 }} }} ] }}']
    parts += [shape(DARK, cyl(.055, .03), (sx * .11, sy * .135, .055), (1, 0, 0, 1.5708)) for sx in (1, -1) for sy in (1, -1)]
    return solid('target', parts, (*a['target']['path'][0], 0), 0,
                 f'Pose {{ translation 0 0 0.25 children [ {box(.34, .28, .5)} ] }}', 'DEF TARGET ')


def markings(a):
    x, y, s = a['safe_zone']
    t = .05
    ring = [(x, y - s / 2, s + t, t), (x, y + s / 2, s + t, t), (x - s / 2, y, t, s), (x + s / 2, y, t, s)]
    out = [shape(mat((.10, .52, .24), .8), quads(ring, .0015), shadow=False)]
    way = [shape(tex(f'waypoint_{k + 1}', rough=.8), 'Plane { size 0.24 0.24 }', (px, py, .0018), shadow=False)
           for k, (px, py) in enumerate(a['waypoints'])]
    return ['Pose { children [', *out, '] }', 'DEF DBG_WAYPOINTS Pose { children [', *way, '] }']


def overlays(a):
    """Analysis graphics. The controller hides every DBG_ node from the onboard camera and can switch each one off."""
    loc = a['localization']
    (x0, y0), w, h = loc['origin'], loc['width'], loc['height']
    glow = lambda c, tr=0.0: (f'PBRAppearance {{ baseColor {v(*c)} roughness 1 metalness 0 emissiveColor '
                              f'{v(*(k * .6 for k in c))} transparency {tr} }}')
    lines = [(x0 + i * .5, y0 + h / 2, .008, h) for i in range(int(w / .5) + 1)]
    lines += [(x0 + w / 2, y0 + i * .5, w, .008) for i in range(int(h / .5) + 1)]
    hidden = 'translation 0 0 -50'
    out = [f'DEF DBG_GRID Pose {{ {hidden} children [', shape(glow((.12, .30, .55)), quads(lines, .003), shadow=False), '] }']

    def axes(length, r):
        arrow = lambda c, rot, d: [shape(glow(c), cyl(r, length), tuple(k * length / 2 for k in d), rot, False),
                                   shape(glow(c), f'Cone {{ bottomRadius {v(2.6 * r)} height {v(7 * r)} }}',
                                         tuple(k * (length + 3 * r) for k in d), rot, False)]
        return (arrow((.85, .1, .1), (0, 1, 0, 1.5708), (1, 0, 0)) + arrow((.1, .65, .15), (1, 0, 0, -1.5708), (0, 1, 0))
                + arrow((.1, .25, .9), (0, 0, 1, 0), (0, 0, 1)))
    out += [f'DEF DBG_AXES Pose {{ {hidden} children [', *axes(.8, .012), '] }']
    for k in a['anchors']:
        out.append(f'DEF DBG_RANGE_{k} Pose {{ {hidden} children [ Shape {{ appearance DEF RANGE_{k}_MAT '
                   f'{glow((.95, .55, .08), .15)} geometry DEF RANGE_{k}_GEO Cylinder {{ radius 0.006 height 1 }} castShadows FALSE }} ] }}')
    cfg = S.robot()
    m, c = cfg['mounts'], cfg['camera']
    out += [f'DEF DBG_SENSORS Pose {{ {hidden} children [']
    for name in ('imu', 'tag'):
        out += [f'Pose {{ translation {v(*m[name])} children [', *axes(.07, .0016), '] }']
    d, k = .45, math.tan(math.radians(c['hfov_deg']) / 2)
    u, q = d * k, d * k * c['height'] / c['width']
    pts = f'0 0 0, {v(d, u, q)}, {v(d, -u, q)}, {v(d, -u, -q)}, {v(d, u, -q)}'
    out += [f'Pose {{ translation {v(*m["camera"])} rotation 0 1 0 {v(math.radians(c["pitch_deg"]))} children [ Shape {{ appearance '
            f'{glow((.15, .55, .85), .72)} geometry IndexedFaceSet {{ coord Coordinate {{ point [ {pts} ] }} coordIndex '
            '[ 0 1 2 -1 0 2 3 -1 0 3 4 -1 0 4 1 -1 2 1 0 -1 3 2 0 -1 4 3 0 -1 1 4 0 -1 ] } castShadows FALSE } ] }', '] }']
    return out


def build(name):
    a, r = S.arena(name), S.robot()
    m, c, p = r['mounts'], r['camera'], r['physics']
    x, y, yaw = a['start']
    span = max(a['room']['x'][1], 1.35 * a['room']['y'][1])
    eye, aim = (-.55 * span, -1.55 * span, 1.25 * span), (0, 0, 0)
    fields = [f'translation {v(x, y, 0)}', f'rotation 0 0 1 {v(math.radians(yaw))}', f'controllerArgs [ "{name}" ]',
              f'bodyMass {v(p["body_mass_kg"])}', f'motorMaxTorque {v(p["motor_max_torque_nm"])}',
              f'motorMaxSpeed {v(p["motor_max_speed_rad_s"])}', f'cameraPosition {v(*m["camera"])}',
              f'cameraRotation 0 1 0 {v(math.radians(c["pitch_deg"]))}', f'cameraFov {v(math.radians(c["hfov_deg"]))}',
              f'cameraWidth {c["width"]}', f'cameraHeight {c["height"]}', f'imuPosition {v(*m["imu"])}']
    lines = [
        '#VRML_SIM R2025a utf8', f'# Generated by scripts/build_worlds.py from configs/arenas/{name}.yaml and configs/robot.yaml.',
        'EXTERNPROTO "../protos/Raptor.proto"',
        f'WorldInfo {{ title "{a["title"]}" basicTimeStep {r["basic_time_step_ms"]} gravity {S.G} coordinateSystem "ENU" contactProperties [',
        f'  DEF WHEEL_CONTACT ContactProperties {{ material2 "wheel" coulombFriction [ {v(p["wheel_friction"])} ] bounce 0 softCFM 0.0001 }}',
        f'  ContactProperties {{ material2 "caster" coulombFriction [ {v(p["caster_friction"])} ] bounce 0 softCFM 0.0001 }}', '] }',
        f'Viewpoint {{ fieldOfView 0.8 position {v(*eye)} orientation {v(*S.look_at(eye, aim))} }}',
        'Background { skyColor [ 0.80 0.84 0.88 ] luminosity 0.9 }',
        'DirectionalLight { direction -0.35 0.45 -1 intensity 1.9 color 1 0.97 0.92 castShadows TRUE }',
        'DirectionalLight { direction 0.6 -0.5 -0.7 intensity 0.55 color 0.9 0.95 1 }',
        *room(a), *(anchor(k, xyz) for k, xyz in a['anchors'].items()), *markings(a),
        *(obstacle(i + 1, o) for i, o in enumerate(a['obstacles'])), target(a), *overlays(a),
        'DEF RAPTOR Raptor {', *('  ' + f for f in fields), '}',
        'DEF PHOTO_RIG Robot { translation 0 0 30 name "photo rig" controller "photo_rig" supervisor TRUE children [',
        '  DEF PHOTO_CAMERA Camera { name "photo" width 2560 height 1440 fieldOfView 0.8 near 0.02 far 80 antiAliasing TRUE',
        '    zoom Zoom { minFieldOfView 0.1 maxFieldOfView 1.6 } } ] }']
    return '\n'.join(lines) + '\n'


def main():
    from make_textures import main as textures
    if not CHECK:
        textures()
        for name in S.ARENAS:
            S.world_path(name).write_text(build(name), encoding='utf-8', newline='\n')
            print('wrote', S.world_path(name))
        return 0
    stale = [n for n in S.ARENAS if not S.world_path(n).is_file() or S.world_path(n).read_text(encoding='utf-8') != build(n)]
    print('stale worlds: ' + ', '.join(stale) if stale else 'worlds match their configuration')
    return 1 if stale else 0


if __name__ == '__main__':
    sys.exit(main())
