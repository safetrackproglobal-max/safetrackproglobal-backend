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


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _seg_seg(p, q, r, s):
    """Distance between two segments (0 when they cross)."""
    d1, d2, d3, d4 = _cross(r, s, p), _cross(r, s, q), _cross(p, q, r), _cross(p, q, s)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)):
        return 0.0
    return min(_dist_pt_seg(p[0], p[1], r[0], r[1], s[0], s[1]), _dist_pt_seg(q[0], q[1], r[0], r[1], s[0], s[1]),
               _dist_pt_seg(r[0], r[1], p[0], p[1], q[0], q[1]), _dist_pt_seg(s[0], s[1], p[0], p[1], q[0], q[1]))


def _inside(pt, poly):
    """Point in a convex polygon (either winding)."""
    signs = [_cross(poly[i], poly[(i + 1) % len(poly)], pt) for i in range(len(poly))]
    return all(x >= -1e-9 for x in signs) or all(x <= 1e-9 for x in signs)


def _edges(poly):
    return [(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))]


def _poly_poly(P, Q):
    """Distance between two convex polygons; -0.01 when they overlap."""
    if any(_inside(p, Q) for p in P) or any(_inside(q, P) for q in Q):
        return -0.01
    d = min(_seg_seg(a, b, c, e) for a, b in _edges(P) for c, e in _edges(Q))
    return -0.01 if d == 0 else d


def _poly_seg(P, a, b):
    if _inside(a, P) or _inside(b, P):
        return 0.0
    return min(_seg_seg(c, e, a, b) for c, e in _edges(P))


def _poly_pt(P, pt):
    return 0.0 if _inside(pt, P) else min(_dist_pt_seg(pt[0], pt[1], c[0], c[1], e[0], e[1]) for c, e in _edges(P))


def _rect(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def _hull(points):
    """Convex hull (monotone chain) of plan points."""
    P = sorted(set((round(float(x), 3), round(float(y), 3)) for x, y in points))
    if len(P) <= 2:
        return P

    def cr(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for q in P:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], q) <= 0:
            lo.pop()
        lo.append(q)
    for q in reversed(P):
        while len(hi) >= 2 and cr(hi[-2], hi[-1], q) <= 0:
            hi.pop()
        hi.append(q)
    return lo[:-1] + hi[:-1]


def _footprint(x, y, L, W, ang_deg):
    """Load rectangle in plan: length L along bearing ang_deg (drawing y down), width W across."""
    a = math.radians(ang_deg)
    ux, uy = math.sin(a), -math.cos(a)
    vx, vy = math.cos(a), math.sin(a)
    return [(x + sx * L / 2 * ux + sy * W / 2 * vx, y + sx * L / 2 * uy + sy * W / 2 * vy) for sx, sy in ((1, 1), (1, -1), (-1, -1), (-1, 1))]


# Typical heights of common site obstacles (m). Estimates only: the plan asks for a site measurement.
OBSTACLE_PRESETS = {
    'container': ('Shipping container (standard)', 2.6), 'container_hc': ('Shipping container (high cube)', 2.9),
    'truck': ('Truck / trailer with load', 4.2), 'car': ('Car / van', 2.2), 'storey': ('Building, per storey', 3.2),
    'pipe_rack': ('Pipe rack (one level)', 6.0), 'tank': ('Storage tank', 10.0), 'scaffold_lift': ('Scaffold, per lift', 2.0),
    'fence': ('Site fence / hoarding', 2.4), 'tree': ('Tree (mature)', 12.0), 'light_pole': ('Lighting column', 10.0),
}


def _pts(s):
    out = []
    for a in s.get('points') or []:
        if isinstance(a, dict):
            x, y = _f(a.get('x')), _f(a.get('y'))
        elif isinstance(a, (list, tuple)) and len(a) >= 2:
            x, y = _f(a[0]), _f(a[1])
        else:
            continue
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
    # load orientation: 'free' (can turn: circle of half the diagonal), 'tagline' (held at an angle to the boom line),
    # 'fixed' (keeps the direction it had at the pick)
    orient = crane.get('load_orientation') if crane.get('load_orientation') in ('free', 'tagline', 'fixed') else 'free'
    rel = _f(crane.get('load_angle_deg')) or 0.0

    def foot(x, y, b):
        if orient == 'free':
            return None
        ang = (b + rel) if orient == 'tagline' else (pick_b + rel)
        return _footprint(x, y, Ll, Lw, ang)

    def d_rect(x, y, b, ob):
        P = foot(x, y, b)
        Q = ob.get('poly') or _rect(ob['x'], ob['y'], ob['w'], ob['h'])
        if P is None:
            return (_poly_pt(Q, (x, y)) if ob.get('poly') else _dist_pt_rect(x, y, ob['x'], ob['y'], ob['w'], ob['h'])) - rl
        return _poly_poly(P, Q)

    def d_seg(x, y, b, a, c):
        P = foot(x, y, b)
        return _dist_pt_seg(x, y, a[0], a[1], c[0], c[1]) - rl if P is None else _poly_seg(P, a, c)

    def d_pt(x, y, b, pt):
        P = foot(x, y, b)
        return math.hypot(x - pt[0], y - pt[1]) - rl if P is None else _poly_pt(P, pt)

    def in_zone(x, y, b, z):
        P = foot(x, y, b)
        pts = [(x, y)] if P is None else P
        return all(_dist_pt_rect(px, py, *z) == 0 for px, py in pts)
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
        if s.get('type') != 'obstacle':
            continue
        est = _f(s.get('height_m')) is not None and s.get('height_kind') == 'estimated'
        pts = _pts(s)
        if len(pts) >= 3:
            # outline (map building, CAD, 3D model footprint): checked on its convex hull, the conservative outline
            hull = _hull(pts)
            xs, ys = [q[0] for q in pts], [q[1] for q in pts]
            obstacles.append({'label': (s.get('label') or 'Obstacle')[:60], 'x': min(xs), 'y': min(ys), 'w': max(xs) - min(xs), 'h': max(ys) - min(ys),
                              'points': [list(q) for q in pts], 'poly': hull, 'height': _f(s.get('height_m')), 'estimated': est,
                              'source': s.get('source')})
        elif None not in (_f(s.get('x')), _f(s.get('y')), _f(s.get('w')), _f(s.get('h'))):
            obstacles.append({'label': (s.get('label') or 'Obstacle')[:60], 'x': _f(s['x']), 'y': _f(s['y']), 'w': _f(s['w']), 'h': _f(s['h']),
                              'height': _f(s.get('height_m')), 'estimated': est})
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
            if ob['height'] is not None and d_rect(x, y, b, ob) < clear:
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
    safe, line_need, first_at = {}, {}, {}
    for i, f in enumerate(frames):
        f['i'] = i
        bottom, top = f['bottom'], f['bottom'] + Lh
        f['clash'] = None
        # obstacles
        for k, ob in enumerate(obstacles):
            dh = d_rect(f['x'], f['y'], f['bearing'], ob)
            if ob['height'] is None or ob['estimated']:
                if dh < 0:
                    # highest the obstacle may be for the load to pass over it: becomes a site check
                    safe[k] = min(safe.get(k, 1e9), bottom - clear)
                    first_at.setdefault(('o', k), f)
                if ob['height'] is None:
                    if dh < 0 and bottom - clear <= 0:
                        hit(f'obh{k}', 'obstacle', ob['label'], 'stop', f, None, None, f"The load goes through {ob['label']} at ground level.")
                        f['clash'] = 'stop'
                    continue
            dv = bottom - ob['height']
            clearance = dv if dh < 0 else (dh if dv < 0 else max(dh, dv))
            if min_obst is None or clearance < min_obst:
                min_obst = clearance
            if dh < 0 and dv < 0:
                hit(f'ob{k}', 'obstacle', ob['label'], 'stop', f, clearance, clear, f"The load hits {ob['label']} ({ob['height']:g} m high{', estimated' if ob['estimated'] else ''}) during the {f['phase']}.")
                f['clash'] = 'stop'
            elif clearance < clear:
                hit(f'ob{k}', 'obstacle', ob['label'], 'warn', f, clearance, clear,
                    f"The load passes {clearance:.1f} m from {ob['label']} during the {f['phase']} (keep at least {clear:g} m).")
                f['clash'] = f['clash'] or 'warn'
            for bx, by, bz in boom_pts(f):
                if (_poly_pt(ob['poly'], (bx, by)) if ob.get('poly') else _dist_pt_rect(bx, by, ob['x'], ob['y'], ob['w'], ob['h'])) < 0.5 and bz < ob['height'] + 0.5:
                    hit(f'bo{k}', 'boom', ob['label'], 'stop', f, bz - ob['height'], 0.5, f"The boom / jib hits {ob['label']} at bearing {f['bearing']:.0f}°.")
                    f['clash'] = 'stop'
                    break
        # power lines
        if lines and mad_m:
            for k, (a, b2, h, lab) in enumerate(lines):
                dh = max(0.0, d_seg(f['x'], f['y'], f['bearing'], a, b2))
                if h is None:
                    if dh < mad_m:       # the line must be high enough above the load and rigging here
                        line_need[k] = max(line_need.get(k, 0.0), top + stack + math.sqrt(max(0.0, mad_m * mad_m - dh * dh)))
                        first_at.setdefault(('l', k), f)
                    continue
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
            if orad and d_pt(f['x'], f['y'], f['bearing'], (ox, oy)) < orad:
                hit(f'cr{k}', 'crane', lab, 'warn', f, None, None, f'The load passes through the slew area of {lab}: agree the sequence and use anti-collision / a signaller.')
                f['clash'] = f['clash'] or 'warn'
        # barriered area
        if zones and not any(in_zone(f['x'], f['y'], f['bearing'], z) for z in zones):
            hit('zone', 'zone', 'Barriered area', 'warn', f, None, None, 'The load leaves the barriered (exclusion) area drawn on the plan: extend the barriers.')
            f['clash'] = f['clash'] or 'warn'
        # hook height
        if max_hook is not None and f['phase'] != 'lower' and bottom + Lh + stack + block_h > max_hook + 1e-6:
            hit('hook', 'hook', 'Hook height', 'stop', f, max_hook - (bottom + Lh + stack + block_h), 0,
                f'The hook cannot lift the load to {bottom:.1f} m: maximum hook height {max_hook:.1f} m (two-blocking risk). Longer boom, shorter rigging or lower travel height.')
            f['clash'] = 'stop'

    # unknown or estimated heights -> concrete site checks (they go on the pre-lift checklist)
    confirm = []
    for k, lim in safe.items():
        ob = obstacles[k]
        if lim <= 0:
            continue
        if ob['height'] is None:
            confirm.append({'key': f'ob{k}', 'text': f"Confirm {ob['label']} is lower than {lim:.1f} m (the load passes over it)."})
            hit(f'obh{k}', 'obstacle', ob['label'], 'warn', first_at[('o', k)], None, None,
                f"{ob['label']} has no height: safe only if it is lower than {lim:.1f} m. Measure it or confirm on the day.")
        elif ob['height'] <= lim:
            confirm.append({'key': f'ob{k}', 'text': f"Measure {ob['label']}: estimated {ob['height']:g} m, it must be lower than {lim:.1f} m."})
    for k, need in line_need.items():
        lab = lines[k][3]
        confirm.append({'key': f'pl{k}', 'text': f'Confirm {lab} is higher than {need:.1f} m where the load passes (or keep the load further away).'})
        hit(f'plh{k}', 'power', lab, 'warn', first_at[('l', k)], None, mad_m, f'{lab} has no height: safe only if it is higher than {need:.1f} m where the load passes.')
    seen = set()
    confirm = [c for c in confirm if not (c['key'] in seen or seen.add(c['key']))]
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
        'load_radius_m': _r(rl, 2), 'mad_m': mad_m, 'confirm': confirm, 'orientation': orient, 'load_angle_deg': rel,
        'load_dims': [Ll, Lw, Lh],
    }
