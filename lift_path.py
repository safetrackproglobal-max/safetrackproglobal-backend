"""Lift path: hoist at the pick, slew (with the radius changing) and lower at the set-down, sampled frame by frame,
with clash checks against what is drawn on the plan view. Pure Python, used by lift_calc.evaluate.

Plan-view coordinates are metres, x to the right and y DOWN the drawing; bearings: 0 = up the drawing, clockwise.
The load is treated as a circle of half its diagonal in plan (it can turn on the hook) and as its real height in elevation.

Checks (each frame):
  - obstacles drawn with a height: the load must clear them by the minimum clearance (default 1 m), sideways or above;
    the boom / jib must pass above them;
  - power lines drawn with a height and the plan voltage: minimum approach distance (OSHA 1926.1408 Table A) to the
    load and to the boom / jib;
  - other cranes on the drawing: the load passing through their slew circle;
  - barriered (exclusion) areas on the drawing: the load leaving them;
  - hook height: the hook must reach the travel height plus the load and rigging below it.
"""
import math

HOIST_FRAMES, LOWER_FRAMES, SLEW_STEP_DEG = 12, 12, 2.0
DEFAULT_CLEARANCE = 1.0


def _f(v):
    try:
        if v is None or v == '' or isinstance(v, bool):
            return None
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _r(x, n=2):
    return None if x is None else round(x, n)


def _dist_pt_rect(px, py, x, y, w, h):
    """Distance from a point to an axis-aligned rectangle (0 inside)."""
    dx = max(x - px, 0.0, px - (x + w))
    dy = max(y - py, 0.0, py - (y + h))
    return math.hypot(dx, dy)


def _dist_pt_seg(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _pts(s):
    out = []
    for a in s.get('points') or []:
        if isinstance(a, dict):
            x, y = _f(a.get('x')), _f(a.get('y'))
            if x is not None and y is not None:
                out.append((x, y))
    return out


def build(data, geo, pick_b, down_b, pick_r, down_r, direction='short', mad_m=None):
    """Returns the lift path dict, or None when the radius is unknown."""
    crane = data.get('crane') if isinstance(data.get('crane'), dict) else {}
    site = data.get('site') if isinstance(data.get('site'), dict) else {}
    drawing = data.get('drawing') if isinstance(data.get('drawing'), dict) else {}
    shapes = [s for s in (drawing.get('shapes') or []) if isinstance(s, dict)]
    sc = (geo or {}).get('scene') or {}
    vals = (geo or {}).get('values') or {}
    load = sc.get('load') or {}
    if pick_r is None and down_r is None:
        return None
    pick_r = pick_r if pick_r is not None else down_r
    down_r = down_r if down_r is not None else pick_r
    if pick_b is None and down_b is None:
        pick_b = down_b = 90.0
    pick_b = pick_b if pick_b is not None else down_b
    down_b = down_b if down_b is not None else pick_b
    cw = (down_b - pick_b) % 360
    span = cw if direction == 'cw' else -((pick_b - down_b) % 360) if direction == 'ccw' else (cw if cw <= 180 else cw - 360)
    if abs(span) < 1e-9:
        span = 0.0

    Ll, Lw, Lh = _f(load.get('l')) or 2.0, _f(load.get('w')) or 1.5, _f(load.get('h')) or 1.0
    rl = math.hypot(Ll, Lw) / 2
    clear = _f(crane.get('min_clearance_m'))
    clear = DEFAULT_CLEARANCE if clear is None else max(0.0, min(clear, 10.0))
    pick_h = _f(crane.get('pick_height_m')) or 0.0
    down_h = _f(crane.get('setdown_height_m')) or 0.0
    hook_y, block_h = _f(sc.get('hook_y')), _f(sc.get('block_h')) or 0.0
    stack = (hook_y - ((_f(load.get('bottom')) or 0.0) + Lh)) if hook_y is not None else 0.0     # rigging height above the load
    max_hook = _f(vals.get('max_hook_height_m'))

    cranes = [s for s in shapes if s.get('type') == 'crane' and _f(s.get('x')) is not None and _f(s.get('y')) is not None]
    cx, cy = (_f(cranes[0]['x']), _f(cranes[0]['y'])) if cranes else (0.0, 0.0)
    others = [(s.get('label') or f'Crane {i + 2}', _f(s['x']), _f(s['y']), _f(s.get('radius_m'))) for i, s in enumerate(cranes[1:])]
    obstacles = []
    for s in shapes:
        if s.get('type') == 'obstacle' and None not in (_f(s.get('x')), _f(s.get('y')), _f(s.get('w')), _f(s.get('h'))):
            obstacles.append({'label': (s.get('label') or 'Obstacle')[:60], 'x': _f(s['x']), 'y': _f(s['y']), 'w': _f(s['w']), 'h': _f(s['h']),
                              'height': _f(s.get('height_m'))})
    zones = [(_f(s['x']), _f(s['y']), _f(s['w']), _f(s['h'])) for s in shapes if s.get('type') == 'exclusion'
             and None not in (_f(s.get('x')), _f(s.get('y')), _f(s.get('w')), _f(s.get('h')))]
    kv = _f(site.get('voltage_kv'))
    lines = []
    for s in shapes:
        if s.get('type') == 'powerline':
            ps = _pts(s)
            h = _f(s.get('height_m')) or _f(site.get('power_line_height_m'))
            lines += [(a, b, h, (s.get('label') or 'Power line')[:60]) for a, b in zip(ps, ps[1:])]

    # suggested travel height: above every obstacle the slew crosses, plus the clearance
    sugg = max(pick_h, down_h)
    travel = _f(crane.get('travel_height_m'))
    frames = []

    def add(phase, o, r, bottom):
        b = (pick_b + o) % 360
        x = cx + r * math.sin(math.radians(b))
        y = cy - r * math.cos(math.radians(b))
        frames.append({'phase': phase, 'o': _r(o, 2), 'bearing': _r(b, 1), 'r': _r(r, 2), 'bottom': _r(bottom, 2), 'x': _r(x, 2), 'y': _r(y, 2)})

    n_slew = max(1, int(abs(span) / SLEW_STEP_DEG)) if span else 1
    # first pass on the slew only, to find the obstacles crossed
    for i in range(n_slew + 1):
        t = i / n_slew
        b = (pick_b + span * t) % 360
        r = pick_r + (down_r - pick_r) * t
        x, y = cx + r * math.sin(math.radians(b)), cy - r * math.cos(math.radians(b))
        for ob in obstacles:
            if ob['height'] is not None and _dist_pt_rect(x, y, ob['x'], ob['y'], ob['w'], ob['h']) < rl + clear:
                sugg = max(sugg, ob['height'] + clear)
    if travel is None:
        travel = max(sugg, pick_h + 0.5, down_h + 0.5)
    for i in range(HOIST_FRAMES + 1):
        add('hoist', 0.0, pick_r, pick_h + (travel - pick_h) * i / HOIST_FRAMES)
    for i in range(1, n_slew + 1):
        t = i / n_slew
        add('slew', span * t, pick_r + (down_r - pick_r) * t, travel)
    for i in range(1, LOWER_FRAMES + 1):
        add('lower', span, down_r, travel + (down_h - travel) * i / LOWER_FRAMES)

    # boom geometry for the boom / jib checks
    base = sc.get('boom_base')
    boom_L = _f(vals.get('boom_m'))
    fam = sc.get('family')
    tower_h = _f(vals.get('tower_height_m'))

    def boom_pts(f):
        """Points along the boom / jib in plan + height, for one frame."""
        b = math.radians(f['bearing'])
        out = []
        if fam == 'tower' and base is None and tower_h is not None:       # trolley jib: horizontal at the top of the tower
            jib = _f(vals.get('jib_m')) or f['r']
            for k in range(11):
                d = jib * k / 10
                out.append((cx + d * math.sin(b), cy - d * math.cos(b), tower_h + 0.6))
        elif base and boom_L:
            py = base[1]
            r = min(f['r'], boom_L * 0.999)
            th = math.acos(max(-1.0, min(1.0, r / boom_L)))
            for k in range(11):
                d = boom_L * k / 10
                out.append((cx + d * math.cos(th) * math.sin(b), cy - d * math.cos(th) * math.cos(b), py + d * math.sin(th)))
        return out

    clashes = {}

    def hit(key, kind, what, level, f, clearance, need, text):
        c = clashes.get(key)
        if c is None or (clearance is not None and (c['clearance_m'] is None or clearance < c['clearance_m'])):
            clashes[key] = {'kind': kind, 'what': what, 'level': level, 'frame': f['i'], 'phase': f['phase'], 'bearing': f['bearing'],
                            'clearance_m': _r(clearance, 2), 'required_m': _r(need, 2), 'text': text}
        clashes[key].setdefault('frames', [])
        clashes[key]['frames'].append(f['i'])
        if level == 'stop':
            clashes[key]['level'] = 'stop'

    min_obst, min_power = None, None
    for i, f in enumerate(frames):
        f['i'] = i
        bottom, top = f['bottom'], f['bottom'] + Lh
        f['clash'] = None
        # obstacles
        for k, ob in enumerate(obstacles):
            dh = _dist_pt_rect(f['x'], f['y'], ob['x'], ob['y'], ob['w'], ob['h']) - rl
            if ob['height'] is None:
                if dh < 0:
                    hit(f'obh{k}', 'obstacle', ob['label'], 'warn', f, None, None, f"The load passes over {ob['label']}: enter its height to check the clearance.")
                continue
            dv = bottom - ob['height']
            clearance = dv if dh < 0 else (dh if dv < 0 else max(dh, dv))
            if min_obst is None or clearance < min_obst:
                min_obst = clearance
            if dh < 0 and dv < 0:
                hit(f'ob{k}', 'obstacle', ob['label'], 'stop', f, clearance, clear, f"The load hits {ob['label']} ({ob['height']:g} m high) during the {f['phase']}.")
                f['clash'] = 'stop'
            elif clearance < clear:
                hit(f'ob{k}', 'obstacle', ob['label'], 'warn', f, clearance, clear,
                    f"The load passes {clearance:.1f} m from {ob['label']} during the {f['phase']} (keep at least {clear:g} m).")
                f['clash'] = f['clash'] or 'warn'
            for bx, by, bz in boom_pts(f):
                if _dist_pt_rect(bx, by, ob['x'], ob['y'], ob['w'], ob['h']) < 0.5 and bz < ob['height'] + 0.5:
                    hit(f'bo{k}', 'boom', ob['label'], 'stop', f, bz - ob['height'], 0.5, f"The boom / jib hits {ob['label']} at bearing {f['bearing']:.0f}°.")
                    f['clash'] = 'stop'
                    break
        # power lines
        if lines and mad_m:
            for k, (a, b2, h, lab) in enumerate(lines):
                if h is None:
                    hit(f'plh{k}', 'power', lab, 'warn', f, None, mad_m, f'{lab}: enter its height to check the distance to the load and the boom.')
                    continue
                dh = max(0.0, _dist_pt_seg(f['x'], f['y'], a[0], a[1], b2[0], b2[1]) - rl)
                dv = 0.0 if bottom <= h <= top + stack else min(abs(h - bottom), abs(h - (top + stack)))
                d = math.hypot(dh, dv)
                for bx, by, bz in boom_pts(f):
                    d = min(d, math.hypot(_dist_pt_seg(bx, by, a[0], a[1], b2[0], b2[1]), bz - h))
                if min_power is None or d < min_power:
                    min_power = d
                if d < mad_m:
                    hit(f'pl{k}', 'power', lab, 'stop', f, d, mad_m, f'{d:.1f} m from {lab} during the {f["phase"]}: inside the {mad_m:g} m minimum approach distance.')
                    f['clash'] = 'stop'
                elif d < 2 * mad_m:
                    hit(f'pl{k}', 'power', lab, 'warn', f, d, mad_m, f'{d:.1f} m from {lab} during the {f["phase"]} (minimum {mad_m:g} m): spotter needed.')
                    f['clash'] = f['clash'] or 'warn'
        elif lines and not mad_m and i == 0:
            hit('plv', 'power', 'Power line', 'warn', f, None, None, 'A power line is drawn: enter its voltage to check the minimum approach distance.')
        # other cranes
        for k, (lab, ox, oy, orad) in enumerate(others):
            if orad and math.hypot(f['x'] - ox, f['y'] - oy) < orad + rl:
                hit(f'cr{k}', 'crane', lab, 'warn', f, None, None, f'The load passes through the slew area of {lab}: agree the sequence and use anti-collision / a signaller.')
                f['clash'] = f['clash'] or 'warn'
        # barriered area
        if zones and not any(_dist_pt_rect(f['x'], f['y'], *z) == 0 for z in zones):
            hit('zone', 'zone', 'Barriered area', 'warn', f, None, None, 'The load leaves the barriered (exclusion) area drawn on the plan: extend the barriers.')
            f['clash'] = f['clash'] or 'warn'
        # hook height
        if max_hook is not None and f['phase'] != 'lower' and bottom + Lh + stack + block_h > max_hook + 1e-6:
            hit('hook', 'hook', 'Hook height', 'stop', f, max_hook - (bottom + Lh + stack + block_h), 0,
                f'The hook cannot lift the load to {bottom:.1f} m: maximum hook height {max_hook:.1f} m (two-blocking risk). Longer boom, shorter rigging or lower travel height.')
            f['clash'] = 'stop'

    out = sorted(clashes.values(), key=lambda c: (c['level'] != 'stop', c['frame']))
    for c in out:
        fr = c.pop('frames')
        c['first_frame'], c['last_frame'] = min(fr), max(fr)
    return {
        'frames': frames, 'clashes': out, 'span_deg': _r(span, 1), 'direction': 'cw' if span >= 0 else 'ccw',
        'pick_bearing': _r(pick_b, 1), 'setdown_bearing': _r(down_b, 1), 'origin': [_r(cx, 2), _r(cy, 2)],
        'travel_height_m': _r(travel, 2), 'suggested_travel_height_m': _r(max(sugg, pick_h + 0.5, down_h + 0.5), 2),
        'pick_height_m': _r(pick_h, 2), 'setdown_height_m': _r(down_h, 2), 'clearance_m': clear,
        'min_obstacle_clearance_m': _r(min_obst, 2), 'min_power_distance_m': _r(min_power, 2),
        'obstacles': obstacles, 'powerlines': [{'a': list(a), 'b': list(b), 'height': h, 'label': lab} for a, b, h, lab in lines],
        'others': [{'label': lab, 'x': ox, 'y': oy, 'radius_m': orad} for lab, ox, oy, orad in others],
        'load_radius_m': _r(rl, 2), 'mad_m': mad_m,
    }
