"""The state messages the browser receives. This is the contract between estimators and the map.

Every message is one JSON object with ``schema`` and ``type``. Lengths are metres, angles are
radians counter-clockwise from +x, and the frame is the arena (+x right, +y up). ``t`` is seconds
on the server's monotonic clock: when the data arrived, not when it was sent. The browser
calculates the age of the data from it, so it must not be the wall clock.

``arena`` - first message of a connection: session, mode (live, replay, demo), x_min, x_max,
    y_min, y_max, tag_id, set_id, tag_z, stale_after_s, and
    anchors [{id, state (measured, disabled, todo), x, y, z}].

``status`` - twice a second: link (waiting, up, down, ended), link_text, warnings [text],
    range_method, calibration {available, error, warnings}, recording, and
    sources {name: {rate_hz, last_t}}.

``pose`` - one estimate from one source:
    source      'uwb' today. Later also, say, 'wheel', 'vo' or 'fused'. The map draws every source
                it receives under its own name and colour, so a new estimator only publishes this.
    t, time_utc when the data arrived; time_utc is the host wall clock and may be null
    status      'FIX' (use it), 'DEGRADED' (use with care) or 'NO_FIX'
    pose        {x, y, heading}, or null when status is NO_FIX. heading is null for UWB.
                Positions outside the arena are passed on as they are, with in_bounds false.
    in_bounds, reason, flags, residual_rms
    details     depends on the source. For 'uwb': sequence, device_timestamp_ms, range_method,
                solver, and anchors {id: {status, raw, used, calibration, model_id, excluded,
                residual, floor_radius, ok_fraction}}. ``used`` is the range given to the solver,
                null if it was left out. ``floor_radius`` is that range projected to the floor.
"""
SCHEMA = 'raptor-map-state/1'
STATUSES = ('FIX', 'DEGRADED', 'NO_FIX')


def pose_message(source, t, status, x=None, y=None, heading=None, time_utc=None, in_bounds=None, reason=None,
                 flags=(), residual_rms=None, details=None):
    if status not in STATUSES:
        raise ValueError(f'pose status must be one of {STATUSES}')
    has_position = x is not None and y is not None
    if has_position == (status == 'NO_FIX'):
        raise ValueError('a pose needs x and y, and NO_FIX must not have them')
    return {'schema': SCHEMA, 'type': 'pose', 'source': source, 't': round(t, 4), 'time_utc': time_utc, 'status': status,
            'pose': {'x': x, 'y': y, 'heading': heading} if has_position else None, 'in_bounds': in_bounds,
            'reason': reason, 'flags': list(flags), 'residual_rms': residual_rms, 'details': details or {}}


def arena_message(config, session, mode, stale_after_s):
    anchors = [{'id': a.anchor_id, 'state': 'measured' if a.enabled else 'disabled', 'x': a.x, 'y': a.y, 'z': a.z}
               for a in config.anchors.values()]
    anchors += [{'id': i, 'state': 'todo', 'x': None, 'y': None, 'z': None} for i in config.unmeasured]
    return {'schema': SCHEMA, 'type': 'arena', 'session': session, 'mode': mode, 'stale_after_s': stale_after_s,
            'x_min': config.origin[0], 'x_max': config.origin[0] + config.width,
            'y_min': config.origin[1], 'y_max': config.origin[1] + config.height,
            'tag_id': config.tag_id, 'set_id': config.set_id, 'tag_z': config.tag_z,
            'anchors': sorted(anchors, key=lambda a: a['id'])}
