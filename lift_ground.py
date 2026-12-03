"""Ground engineering estimates for a lift: outrigger loads (4-point rigid base), crawler track pressure,
mat sizing and underground hazards near the pads. Pure Python, used by lift_calc.evaluate.

ESTIMATES. The crane maker's outrigger / track loads (planning software or tables) always come first; these
numbers are for a first check and to compare against them.

Outriggers (mobile / loader / spider / self-erecting): the base is taken as rigid and the four pads at the corners of
base (along the carrier) x spread (across). Vertical load V = crane + counterweight + total lifted; the moment from
the load and the counterweight about the slew centre is shared linearly:
    P_i = V/4 + M_fwd * x_i / B^2 + M_side * y_i / S^2
If one pad would go negative it lifts off: the load is shared by the other three (solved exactly). If the resultant
is outside the base the crane tips.
Tracks (crawler): load split between the tracks by the side moment; along each track a trapezoidal (or, beyond the
middle third, triangular) pressure.
Mats: area = pad load / allowable bearing pressure, rounded up to common sizes. Very large mats on small pads
only work if they are stiff enough: an engineer should check them.
Underground: the 45 degree (1:1) rule - keep the edge of the mat at least as far from a trench, void, drain, basement
or buried service as it is deep. Inside that zone: stop; within 1 m more: check.
"""
import math

G = 9.81
MAT_SIZES = (0.6, 0.8, 1.0, 1.2, 1.5, 1.8, 2.0, 2.4, 3.0, 3.6, 4.0)
UNDERGROUND_KINDS = {'drain': 'Drain / culvert', 'void': 'Void / cellar', 'trench': 'Trench / excavation', 'service_pipe': 'Buried pipe',
                     'service_cable': 'Buried cable', 'basement': 'Basement', 'backfill': 'Backfilled ground', 'tank': 'Buried tank'}
OUTRIGGER_TYPES = ('mobile_crane', 'loader_crane', 'spider_crane', 'self_erecting_tower_crane', 'telehandler', 'excavator')
TRACK_TYPES = ('crawler_crane',)
BASE_DEFAULT = {'mobile_crane': 6.5, 'loader_crane': 4.5, 'spider_crane': 4.0, 'self_erecting_tower_crane': 4.5, 'telehandler': 3.0, 'excavator': 3.5}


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


def _solve3(A, b):
    """3x3 linear solve (Cramer). None if singular."""
    def det(m):
        return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    d = det(A)
    if abs(d) < 1e-12:
        return None
    out = []
    for i in range(3):
        m = [row[:] for row in A]
        for r in range(3):
            m[r][i] = b[r]
        out.append(det(m) / d)
    return out


LEGS = (('Front right', 1, 1), ('Front left', 1, -1), ('Rear left', -1, -1), ('Rear right', -1, 1))   # (name, sx fwd, sy right)


def outrigger_loads(V, Mf, Ms, B, S):
    """Pad loads (t) for a vertical load V (t) with moments Mf (t*m, positive towards the front) and Ms (towards the right).
    Returns (loads[4], state) where state is 'ok', 'three_legs' or 'tips'."""
    ex, ey = Mf / V, Ms / V
    if abs(ex) > B / 2 + 1e-9 or abs(ey) > S / 2 + 1e-9:          # resultant outside the rectangle of pads
        return None, 'tips'
    xs = [sx * B / 2 for _, sx, _ in LEGS]
    ys = [sy * S / 2 for _, _, sy in LEGS]
    P = [V / 4 + Mf * x / (B * B) + Ms * y / (S * S) for x, y in zip(xs, ys)]
    if min(P) >= -1e-9:
        return [max(0.0, p) for p in P], 'ok'
    # the lightest pad lifts off: share between the other three (sum of forces and both moments)
    k = P.index(min(P))
    idx = [i for i in range(4) if i != k]
    A = [[1, 1, 1], [xs[i] for i in idx], [ys[i] for i in idx]]
    sol = _solve3([A[0], A[1], A[2]], [V, Mf, Ms])
    if sol is None or min(sol) < -1e-9:
        return None, 'tips'
    out = [0.0] * 4
    for i, v in zip(idx, sol):
        out[i] = v
    return out, 'three_legs'


def track_pressure(V, Mf, Ms, L, gauge, w):
    """Max bearing pressure under crawler tracks (kPa) and the load on the heavier track (t)."""
    ex = Mf / V
    T_right = V / 2 + Ms / gauge
    T_left = V / 2 - Ms / gauge
    if T_left < 0 or T_right < 0 or abs(ex) >= L / 2:
        return None, None, 'tips'
    T = max(T_left, T_right)
    if abs(ex) <= L / 6:
        p = T / (w * L) * (1 + 6 * abs(ex) / L)
    else:
        contact = 3 * (L / 2 - abs(ex))
        p = 2 * T / (w * contact)
    return p * G, T, 'ok'


def suggest_mat(load_t, allow_kpa, pad_m=None):
    """Smallest common square mat for one pad load against the allowable bearing pressure."""
    if not load_t or not allow_kpa:
        return None
    area = load_t * G / allow_kpa
    side = math.sqrt(area)
    pick = next((m for m in MAT_SIZES if m >= side - 1e-9), None)
    out = {'area_m2': _r(area, 2), 'min_side_m': _r(side, 2), 'mat_m': pick,
           'pressure_kpa': _r(load_t * G / (pick * pick), 0) if pick else None}
    notes = []
    if pick is None:
        notes.append('Larger than common mats: needs an engineered platform or a grillage.')
    if pick and pad_m and pick > 3 * pad_m:
        notes.append(f'A {pick:g} m mat on a {pad_m:g} m pad only spreads the load if it is stiff enough (steel or engineered): ask an engineer.')
    out['notes'] = notes
    return out


def _rect_dist(px, py, half, x, y, w, h):
    """Distance from a square of half-size `half` centred at (px,py) to a rectangle (0 when they overlap)."""
    dx = max(x - (px + half), 0.0, (px - half) - (x + w))
    dy = max(y - (py + half), 0.0, (py - half) - (y + h))
    return math.hypot(dx, dy)


def evaluate(data, et, gross_t, path_frames=None, radius=None, heading=None, pick_b=None):
    """Returns the ground dict or None when there is not enough input."""
    crane = data.get('crane') if isinstance(data.get('crane'), dict) else {}
    ground = data.get('ground') if isinstance(data.get('ground'), dict) else {}
    drawing = data.get('drawing') if isinstance(data.get('drawing'), dict) else {}
    Wc = _f(crane.get('crane_mass_t'))
    Wcw = _f(crane.get('counterweight_t')) or 0.0
    rc = _f(crane.get('cwt_radius_m'))
    allow = _f(ground.get('allowable_kpa'))
    pad = _f(crane.get('pad_m')) or 0.6
    out = {'method': None, 'inputs_missing': [], 'checks': []}
    if et not in OUTRIGGER_TYPES + TRACK_TYPES:
        return None
    if Wc is None:
        out['inputs_missing'].append('Crane mass without counterweight (for the outrigger estimate)')
    if Wcw and rc is None:
        out['inputs_missing'].append('Counterweight radius (centre of slew to the counterweight)')
    # slew angles to check: every frame of the lift path, else all round at the planned radius
    cases = []
    if path_frames:
        for f in path_frames:
            if heading is not None and f.get('bearing') is not None:
                cases.append(((f['bearing'] - heading) % 360, f.get('r') or radius, f.get('bearing')))
    if not cases and radius:
        cases = [(a, radius, None) for a in range(0, 360, 10)]
    if Wc is None or not gross_t or not cases or (Wcw and rc is None):
        return out
    V = Wc + Wcw + gross_t

    def moments(phi_deg, R):
        c, s = math.cos(math.radians(phi_deg)), math.sin(math.radians(phi_deg))
        m = gross_t * R - Wcw * (rc or 0.0)
        return m * c, m * s
    if et in OUTRIGGER_TYPES:
        B = _f(crane.get('outrigger_base_m')) or BASE_DEFAULT.get(et, 6.0)
        S = _f(crane.get('outrigger_spread_m')) or 7.0
        out.update(method='outriggers', base_m=B, spread_m=S, pad_m=pad, assumed=[] if _f(crane.get('outrigger_base_m')) else [f'outrigger base {B:g} m'])
        worst, curve = None, []
        for phi, R, b in cases:
            Mf, Ms = moments(phi, R)
            loads, state = outrigger_loads(V, Mf, Ms, B, S)
            if loads is None:
                out['checks'].append(('stop', f"The crane would tip at {phi:.0f}° from the front (radius {R:.1f} m): the load and counterweight act outside the outrigger base."))
                worst = {'state': 'tips', 'phi': phi, 'bearing': b}
                break
            mx = max(loads)
            curve.append([_r(phi, 1), _r(mx, 2)])
            if worst is None or mx > worst['max_t']:
                worst = {'state': state, 'phi': _r(phi, 1), 'bearing': b, 'radius_m': _r(R, 2), 'loads': [_r(x, 2) for x in loads],
                         'max_t': mx, 'leg': LEGS[loads.index(mx)][0]}
            if state == 'three_legs':
                out.setdefault('three_legs_at', _r(phi, 1))
        out['curve'] = curve
        # all round at the largest radius of the lift, for the chart (the lift's own slew is `curve`)
        Rmax = max(c[1] for c in cases)
        allr = []
        for a in range(0, 361, 5):
            Mf, Ms = moments(a, Rmax)
            loads, st = outrigger_loads(V, Mf, Ms, B, S)
            allr.append([a, _r(max(loads), 2) if loads else None])
        out['curve_all'] = allr
        if worst and worst.get('state') != 'tips':
            out.update(worst=worst, max_t=_r(worst['max_t'], 2), legs=[{'name': n, 'fwd': sx * B / 2, 'right': sy * S / 2} for n, sx, sy in LEGS])
            if out.get('three_legs_at') is not None:
                out['checks'].append(('warn', f"At {out['three_legs_at']:.0f}° from the front one pad unloads (the crane stands on three): use the maker's outrigger loads."))
            out['mat'] = suggest_mat(worst['max_t'], allow, pad)
            ml, mw = _f(ground.get('mat_l_m')), _f(ground.get('mat_w_m'))
            if ml and mw and allow:
                q = worst['max_t'] * G / (ml * mw)
                out['mat_pressure_kpa'] = _r(q, 0)
                lvl = 'stop' if q > allow else 'warn' if q > 0.8 * allow else 'ok'
                out['checks'].append((lvl, f"Estimated worst pad load {worst['max_t']:.1f} t ({worst['leg'].lower()}, {worst['phi']:.0f}° from the front): "
                                           f"{q:.0f} kPa under a {ml:g} x {mw:g} m mat against {allow:.0f} kPa allowable."))
            elif out['mat'] and out['mat'].get('mat_m'):
                out['checks'].append(('info', f"Estimated worst pad load {worst['max_t']:.1f} t: a {out['mat']['mat_m']:g} m square mat keeps it under {allow:.0f} kPa."))
    else:
        L = _f(crane.get('track_length_m'))
        gauge = _f(crane.get('track_gauge_m'))
        w = _f(crane.get('track_width_m'))
        if None in (L, gauge, w):
            out['inputs_missing'].append('Track length, gauge (centre to centre) and shoe width')
            return out
        out.update(method='tracks', track_length_m=L, track_gauge_m=gauge, track_width_m=w)
        worst, curve = None, []
        for phi, R, b in cases:
            Mf, Ms = moments(phi, R)
            p, T, state = track_pressure(V, Mf, Ms, L, gauge, w)
            if p is None:
                out['checks'].append(('stop', f"The crane would tip at {phi:.0f}° from the front: the resultant is outside the tracks."))
                worst = {'state': 'tips'}
                break
            curve.append([_r(phi, 1), _r(p, 0)])
            if worst is None or p > worst['kpa']:
                worst = {'state': state, 'phi': _r(phi, 1), 'bearing': b, 'kpa': p, 'track_t': _r(T, 2)}
        out['curve'] = curve
        Rmax = max(c[1] for c in cases)
        allr = []
        for a in range(0, 361, 5):
            Mf, Ms = moments(a, Rmax)
            p_, _, _ = track_pressure(V, Mf, Ms, L, gauge, w)
            allr.append([a, _r(p_, 0) if p_ is not None else None])
        out['curve_all'] = allr
        if worst and worst.get('state') != 'tips':
            out.update(worst=dict(worst, kpa=_r(worst['kpa'], 0)), max_kpa=_r(worst['kpa'], 0))
            if allow:
                lvl = 'stop' if worst['kpa'] > allow else 'warn' if worst['kpa'] > 0.8 * allow else 'ok'
                out['checks'].append((lvl, f"Estimated peak track pressure {worst['kpa']:.0f} kPa at {worst['phi']:.0f}° from the front against {allow:.0f} kPa allowable."))
    out['estimate'] = True
    return out


def pads_in_plan(crane_xy, heading, B, S):
    """Plan-view positions of the four pads (drawing coords, y down)."""
    cx, cy = crane_xy
    h = math.radians(heading or 0.0)
    fx, fy = math.sin(h), -math.cos(h)          # forward
    rx, ry = math.cos(h), math.sin(h)           # right
    return [(n, cx + sx * B / 2 * fx + sy * S / 2 * rx, cy + sx * B / 2 * fy + sy * S / 2 * ry) for n, sx, sy in LEGS]


def underground(drawing, crane_xy, heading, B, S, mat_half, track=None):
    """Underground features near the pads / tracks. Returns (items, checks)."""
    shapes = [s for s in (drawing.get('shapes') or []) if isinstance(s, dict) and s.get('type') == 'underground']
    items, checks = [], []
    if not shapes or crane_xy is None:
        return items, checks
    if track:
        L, gauge, w = track
        supports = []
        for side in (-1, 1):
            for t in (-0.5, -0.25, 0.0, 0.25, 0.5):          # points along each track
                supports.append((f"{'Left' if side < 0 else 'Right'} track", t * L, side * gauge / 2, w / 2))
    else:
        supports = [(n, sx * B / 2, sy * S / 2, mat_half) for n, sx, sy in LEGS]
    cx, cy = crane_xy
    h = math.radians(heading or 0.0)
    fx, fy, rx, ry = math.sin(h), -math.cos(h), math.cos(h), math.sin(h)
    for s in shapes:
        x, y, w, hh = (_f(s.get(k)) for k in ('x', 'y', 'w', 'h'))
        if None in (x, y, w, hh):
            continue
        depth = _f(s.get('depth_m'))
        label = (s.get('label') or UNDERGROUND_KINDS.get(s.get('kind'), 'Underground feature'))[:60]
        best = None
        for name, a, b, half in supports:
            px, py = cx + a * fx + b * rx, cy + a * fy + b * ry
            d = _rect_dist(px, py, half, x, y, w, hh)
            if best is None or d < best[0]:
                best = (d, name)
        item = {'label': label, 'kind': s.get('kind'), 'depth_m': depth, 'distance_m': _r(best[0], 2), 'nearest': best[1]}
        items.append(item)
        if depth is None:
            if best[0] < 3.0:
                checks.append(('warn', f'{label} is {best[0]:.1f} m from the {best[1].lower()}: enter its depth to check the 45° zone.'))
            continue
        need = depth
        if best[0] < need:
            checks.append(('stop', f'{label} ({depth:g} m deep) is {best[0]:.1f} m from the {best[1].lower()}: inside the 45° zone of influence (keep at least {need:.1f} m). Move the crane or bridge the feature.'))
        elif best[0] < need + 1.0:
            checks.append(('warn', f'{label} ({depth:g} m deep) is {best[0]:.1f} m from the {best[1].lower()}: just outside the 45° zone. Check the ground there.'))
    return items, checks
