"""Rigging and multi-pick engineering for lift plans (2026-12-25, from the market check).

- offcentre(): sling leg loads and lengths when the centre of gravity is not in the middle of the lift points. The hook
  hangs straight above the CoG (statics), so each leg's length for a level load and its tension follow from the
  geometry. 2 legs and 3 legs are statically determinate. 4 legs are not: as EN 13414-1 / ASME B30.9 practice assumes,
  any three legs may end up carrying the load, so each leg is given the worst tension over every three-leg set that can
  hold the load (and the two diagonal pairs when the CoG lies on a diagonal).
- spreader(): spreader beam (two top slings to the hook, vertical drops) or lifting beam (one top lug): end loads by
  the lever rule, top sling tensions, beam compression or bending moment.
- pick_schedule(): many picks with one crane set-up, each checked against the chart at its own radius.
- tailing(): upending a vessel / column with a main and a tail crane: how the weight moves between the cranes as the
  item turns from lying to standing, with vertical hook lines.

Units: metres, tonnes (force in tonnes, as the load charts). These are planning calculations; the rigging plan of a
competent person and the gear makers' data come first.
"""
import math
from itertools import combinations

G = 9.80665


def _f(v, d=None):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return d
    return x if math.isfinite(x) else d


def _r(x, n=2):
    return None if x is None else round(x, n)


def _solve(A, b):
    """Gaussian elimination with partial pivoting; None when singular."""
    n = len(b)
    M = [list(A[i]) + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-9:
            return None
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c:
                k = M[r][c] / M[c][c]
                for j in range(c, n + 1):
                    M[r][j] -= k * M[c][j]
    return [M[i][n] / M[i][i] for i in range(n)]


def _pt(p):
    if isinstance(p, dict):
        return _f(p.get('x'), 0.0), _f(p.get('y'), 0.0), _f(p.get('z'), 0.0)
    p = list(p) + [0, 0, 0]
    return _f(p[0], 0.0), _f(p[1], 0.0), _f(p[2], 0.0)


def _inside_hull(px, py, pts):
    """CoG inside (or on) the convex polygon of the lift points in plan; points given in any order."""
    if len(pts) < 3:
        return False
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    ring = sorted(pts, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
    sign = 0
    for i in range(len(ring)):
        ax, ay = ring[i][0], ring[i][1]
        bx, by = ring[(i + 1) % len(ring)][0], ring[(i + 1) % len(ring)][1]
        cr = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
        if abs(cr) < 1e-9:
            continue
        s = 1 if cr > 0 else -1
        if sign and s != sign:
            return False
        sign = s
    return True


def offcentre(points, cog, load_t, hook_height_m, wll_leg_t=None, labels=None):
    """points: 2-4 lift points [{x, y, z}] in metres (z: height of the lift point, same datum as the CoG);
    cog: {x, y, z}; hook_height_m: height of the hook above the highest lift point. Returns legs and checks."""
    pts = [_pt(p) for p in (points or [])][:4]
    W = _f(load_t)
    H = _f(hook_height_m)
    out = {'legs': [], 'checks': [], 'hook': None, 'method': None}
    chk = out['checks']
    if len(pts) < 2:
        chk.append({'level': 'stop', 'text': 'Give at least two lift points.'})
        return out
    if not W or W <= 0 or not H or H <= 0:
        chk.append({'level': 'stop', 'text': 'Give the load weight and the hook height above the lift points.'})
        return out
    gx, gy, gz = _pt(cog or {})
    top = max(p[2] for p in pts)
    hook = (gx, gy, top + H)
    out['hook'] = {'x': _r(gx, 3), 'y': _r(gy, 3), 'z': _r(hook[2], 3)}
    legs = []
    for i, (x, y, z) in enumerate(pts):
        dx, dy, dz = hook[0] - x, hook[1] - y, hook[2] - z
        L = math.sqrt(dx * dx + dy * dy + dz * dz)
        legs.append({'i': i, 'label': (labels[i] if labels and i < len(labels) else f'Leg {i + 1}'), 'p': (x, y, z),
                     'u': (dx / L, dy / L, dz / L), 'length_m': L, 'angle_deg': math.degrees(math.acos(max(-1, min(1, dz / L))))})
    flat = [(p[0], p[1]) for p in pts]
    if len(pts) == 2:
        # CoG must lie on the line between the two points (in plan), or the load turns until it does
        (ax, ay), (bx, by) = flat
        lx, ly = bx - ax, by - ay
        ll = math.hypot(lx, ly)
        if ll < 1e-6:
            chk.append({'level': 'stop', 'text': 'The two lift points are at the same place.'})
            return out
        off = abs(lx * (gy - ay) - ly * (gx - ax)) / ll
        t = ((gx - ax) * lx + (gy - ay) * ly) / (ll * ll)
        if not (0 <= t <= 1):
            chk.append({'level': 'stop', 'text': 'The centre of gravity is outside the two lift points: the load will tip over. Move the lift points.'})
            return out
        if off > 0.02 * ll:
            chk.append({'level': 'warn', 'text': f'The centre of gravity is {off:.2f} m off the line between the lift points: the load will roll until it hangs under the hook. Add a third point or a spreader.'})
        u1, u2 = legs[0]['u'], legs[1]['u']
        h = (lx / ll, ly / ll)
        A = [[u1[0] * h[0] + u1[1] * h[1], u2[0] * h[0] + u2[1] * h[1]], [u1[2], u2[2]]]
        T = _solve(A, [0.0, W])
        out['method'] = 'two legs (statically determinate)'
        if T is None:
            chk.append({'level': 'stop', 'text': 'The sling geometry cannot hold the load (legs in line).'})
            return out
        for lg, t_ in zip(legs, T):
            lg['tension_t'] = t_
    else:
        if not _inside_hull(gx, gy, flat):
            chk.append({'level': 'stop', 'text': 'The centre of gravity is outside the lift points in plan: the load will tip. Move the lift points.'})
            return out
        sets = list(combinations(range(len(pts)), 3)) if len(pts) == 4 else [(0, 1, 2)]
        worst = [0.0] * len(pts)
        n_ok = 0
        for s in sets:
            A = [[legs[j]['u'][k] for j in s] for k in range(3)]
            T = _solve(A, [0.0, 0.0, W])
            if T is None or min(T) < -1e-6:
                continue
            n_ok += 1
            for j, t_ in zip(s, T):
                worst[j] = max(worst[j], t_)
        if len(pts) == 4:
            for a, b in ((0, 2), (1, 3), (0, 1), (0, 3), (1, 2), (2, 3)):   # CoG on a diagonal: two legs can take it all
                (ax, ay), (bx, by) = flat[a], flat[b]
                lx, ly = bx - ax, by - ay
                ll = math.hypot(lx, ly)
                if ll < 1e-6 or abs(lx * (gy - ay) - ly * (gx - ax)) / ll > 1e-3:
                    continue
                h = (lx / ll, ly / ll)
                ua, ub = legs[a]['u'], legs[b]['u']
                T = _solve([[ua[0] * h[0] + ua[1] * h[1], ub[0] * h[0] + ub[1] * h[1]], [ua[2], ub[2]]], [0.0, W])
                if T and min(T) >= -1e-6:
                    n_ok += 1
                    worst[a], worst[b] = max(worst[a], T[0]), max(worst[b], T[1])
            out['method'] = 'four legs: each leg rated for the worst case of any three (or two diagonal) legs carrying the load'
        else:
            out['method'] = 'three legs (statically determinate)'
        if not n_ok:
            chk.append({'level': 'stop', 'text': 'No sling set can hold the load in this geometry.'})
            return out
        for lg, t_ in zip(legs, worst):
            lg['tension_t'] = t_
    wll = _f(wll_leg_t)
    for lg in legs:
        t_ = lg['tension_t']
        lg['pct_wll'] = _r(100 * t_ / wll, 1) if wll else None
        if lg['angle_deg'] > 60:
            chk.append({'level': 'stop', 'text': f"{lg['label']}: {lg['angle_deg']:.0f}° from vertical is more than 60°. Use longer slings or a spreader."})
        elif lg['angle_deg'] > 45:
            chk.append({'level': 'warn', 'text': f"{lg['label']}: {lg['angle_deg']:.0f}° from vertical: over 45° the leg rating falls (EN 13414-1 mode factor)."})
        if wll and t_ > wll:
            chk.append({'level': 'stop', 'text': f"{lg['label']} takes {t_:.2f} t, more than its WLL of {wll:g} t."})
        elif wll and t_ > 0.9 * wll:
            chk.append({'level': 'warn', 'text': f"{lg['label']} takes {t_:.2f} t, over 90 % of its WLL of {wll:g} t."})
    lens = [lg['length_m'] for lg in legs]
    if max(lens) - min(lens) > 0.01:
        chk.append({'level': 'info', 'text': f'Slings of different lengths are needed for the load to hang level (from {min(lens):.2f} m to {max(lens):.2f} m, eye to eye incl. fittings), or use adjustable legs / chain blocks.'})
    if not any(c['level'] == 'stop' for c in chk):
        chk.append({'level': 'ok', 'text': f"Highest leg load {max(lg['tension_t'] for lg in legs):.2f} t."})
    out['legs'] = [{'label': lg['label'], 'length_m': _r(lg['length_m'], 3), 'angle_deg': _r(lg['angle_deg'], 1),
                    'tension_t': _r(lg['tension_t'], 3), 'vertical_t': _r(lg['tension_t'] * lg['u'][2], 3), 'pct_wll': lg['pct_wll'],
                    'point': {'x': lg['p'][0], 'y': lg['p'][1], 'z': lg['p'][2]}} for lg in legs]
    return out


def spreader(load_t, beam_m, cog_from_end1_m, kind='spreader', top_angle_deg=None, beam_wll_t=None, beam_weight_t=0.0, top_wll_t=None):
    """Spreader beam (kind='spreader': two top slings to the hook) or lifting beam (kind='lifting': one top lug above
    the CoG). End 1 is at 0, end 2 at beam_m; drops below the ends are vertical."""
    W, Lb, a = _f(load_t), _f(beam_m), _f(cog_from_end1_m)
    bw = _f(beam_weight_t, 0.0) or 0.0
    chk = []
    if not W or not Lb or a is None or W <= 0 or Lb <= 0:
        return {'checks': [{'level': 'stop', 'text': 'Give the load, the beam length and where the CoG is along the beam.'}]}
    if not (0 < a < Lb):
        return {'checks': [{'level': 'stop', 'text': 'The centre of gravity must be between the two beam ends, or the load tips.'}]}
    F1, F2 = W * (Lb - a) / Lb, W * a / Lb
    out = {'end1_t': _r(F1, 3), 'end2_t': _r(F2, 3), 'kind': kind}
    if kind == 'lifting':
        M = F1 * a                                   # top lug above the CoG: largest moment at the lug
        out.update(lug_from_end1_m=_r(a, 3), bending_t_m=_r(M, 3), bending_kn_m=_r(M * G, 1), total_on_hook_t=_r(W + bw, 3))
        chk.append({'level': 'info', 'text': f"Put the top lug {a:.2f} m from end 1 (above the CoG). Largest bending moment about {M * G:.0f} kNm."})
    else:
        th = _f(top_angle_deg, 30.0)
        if not (0 < th < 89):
            th = 30.0
        # hook above the CoG: top slings meet there, so their horizontal pulls are equal
        H = max(a, Lb - a) / math.tan(math.radians(th))       # hook height above the beam for the steeper side at th
        t1, t2 = math.atan2(a, H), math.atan2(Lb - a, H)
        T1, T2 = F1 / math.cos(t1), F2 / math.cos(t2)
        C = F1 * math.tan(t1)
        out.update(hook_above_beam_m=_r(H, 3), top1_t=_r(T1, 3), top2_t=_r(T2, 3), top1_angle_deg=_r(math.degrees(t1), 1),
                   top2_angle_deg=_r(math.degrees(t2), 1), top1_len_m=_r(math.hypot(a, H), 3), top2_len_m=_r(math.hypot(Lb - a, H), 3),
                   compression_t=_r(C, 3), compression_kn=_r(C * G, 1), total_on_hook_t=_r(W + bw, 3))
        if abs(F1 - F2) > 0.02 * W:
            chk.append({'level': 'info', 'text': f'Top slings of different lengths ({math.hypot(a, H):.2f} m and {math.hypot(Lb - a, H):.2f} m) keep the beam level with the CoG off centre.'})
        tw = _f(top_wll_t)
        for n_, T_ in (('Top sling 1', T1), ('Top sling 2', T2)):
            if tw and T_ > tw:
                chk.append({'level': 'stop', 'text': f'{n_} takes {T_:.2f} t, more than its WLL {tw:g} t.'})
    bwll = _f(beam_wll_t)
    if bwll:
        if W > bwll:
            chk.append({'level': 'stop', 'text': f'The load {W:g} t is more than the beam WLL {bwll:g} t.'})
        elif max(F1, F2) > bwll / 2 and abs(F1 - F2) > 0.02 * W:
            chk.append({'level': 'warn', 'text': f'One end takes {max(F1, F2):.2f} t, more than half the beam WLL: check the maker allows unequal end loads.'})
        else:
            chk.append({'level': 'ok', 'text': f'Load {W:g} t within the beam WLL {bwll:g} t.'})
    chk.append({'level': 'info', 'text': 'Add the beam and its slings to the rigging weight in the capacity check.'})
    out['checks'] = chk
    return out


def pick_schedule(picks, capacity_at, hook_block_t=0.0, rigging_t=0.0, limit_pct=None):
    """picks: [{label, weight_t, radius_m, set_radius_m?, rigging_t?, estimated?}]; capacity_at(radius) -> (t, zone) or
    (None, reason). Each pick is checked at the larger of its pick and set-down radius."""
    hb, rg = _f(hook_block_t, 0.0) or 0.0, _f(rigging_t, 0.0) or 0.0
    lim = _f(limit_pct)
    rows = []
    for i, p in enumerate((picks or [])[:500]):
        w, r1 = _f(p.get('weight_t')), _f(p.get('radius_m'))
        r2 = _f(p.get('set_radius_m'))
        label = str(p.get('label') or f'Pick {i + 1}')[:80]
        if not w or w <= 0 or not r1 or r1 <= 0:
            rows.append({'n': i + 1, 'label': label, 'status': 'missing', 'note': 'Weight and radius needed.'})
            continue
        r = max(r1, r2 or 0)
        cont = 1.1 if p.get('estimated') else 1.0
        gross = w * cont + hb + (_f(p.get('rigging_t'), rg) if p.get('rigging_t') not in (None, '') else rg)
        cap, zone = capacity_at(r)
        row = {'n': i + 1, 'label': label, 'weight_t': w, 'radius_m': r, 'gross_t': _r(gross, 3), 'capacity_t': cap, 'zone': zone}
        if cap is None:
            row.update(status='stop', note=zone or 'Outside the chart.')
        else:
            u = 100 * gross / cap
            row['util_pct'] = _r(u, 1)
            row['category'] = 'critical' if u > 90 else 'complex' if u > 75 else 'routine'
            row['status'] = 'stop' if u > 100 or (lim and u > lim) else 'warn' if u > 90 else 'ok'
            if p.get('estimated'):
                row['note'] = '+10 % for an estimated weight.'
        rows.append(row)
    ok = [x for x in rows if x.get('util_pct') is not None]
    summ = {'picks': len(rows), 'stop': sum(1 for x in rows if x['status'] == 'stop'), 'warn': sum(1 for x in rows if x['status'] == 'warn'),
            'missing': sum(1 for x in rows if x['status'] == 'missing'),
            'max_util_pct': max((x['util_pct'] for x in ok), default=None),
            'heaviest_t': max((x['gross_t'] for x in ok), default=None),
            'governing': max(ok, key=lambda x: x['util_pct'])['label'] if ok else None,
            'total_t': _r(sum(x['weight_t'] for x in rows if x.get('weight_t')), 2)}
    return {'rows': rows, 'summary': summ}


def tailing(weight_t, length_m, cog_s_m, main_s_m, tail_s_m, cog_r_m=0.0, main_r_m=0.0, tail_r_m=0.0,
            main_cap_t=None, tail_cap_t=None, main_rig_t=0.0, tail_rig_t=0.0, step_deg=5):
    """Upend an item from lying (0°) to standing (90°). Positions along the axis s (from the base) and offsets r at right
    angles to it (positive = up when lying). Hook lines vertical. Horizontal position x = s cos θ - r sin θ."""
    W = _f(weight_t)
    Ls = _f(length_m)
    cs, ms, ts = _f(cog_s_m), _f(main_s_m), _f(tail_s_m)
    cr, mr, tr = _f(cog_r_m, 0.0) or 0.0, _f(main_r_m, 0.0) or 0.0, _f(tail_r_m, 0.0) or 0.0
    if not W or W <= 0 or None in (cs, ms, ts):
        return {'checks': [{'level': 'stop', 'text': 'Give the weight and where the CoG, main lug and tail lug are along the item.'}], 'rows': []}
    if Ls and not all(0 <= s <= Ls for s in (cs, ms, ts)):
        return {'checks': [{'level': 'stop', 'text': 'The CoG and lugs must be within the item length.'}], 'rows': []}
    if ms <= ts:
        return {'checks': [{'level': 'stop', 'text': 'The main crane lug should be further from the base than the tail lug.'}], 'rows': []}
    rows, chk = [], []
    stepd = max(1, min(15, int(_f(step_deg, 5) or 5)))
    tip_at = slack_at = None
    for d in list(range(0, 90, stepd)) + [90]:
        th = math.radians(d)
        xm = ms * math.cos(th) - mr * math.sin(th)
        xt = ts * math.cos(th) - tr * math.sin(th)
        xc = cs * math.cos(th) - cr * math.sin(th)
        span = xm - xt
        if abs(span) < 1e-6:
            main, tail = W, 0.0                       # lugs one above the other: the main crane holds it all
        else:
            main = W * (xc - xt) / span
            tail = W - main
        if tail < -1e-6 and tip_at is None:
            tip_at = d
        if main < -1e-6 and slack_at is None:
            slack_at = d
        rows.append({'angle_deg': d, 'main_t': _r(max(main, 0.0), 3), 'tail_t': _r(max(tail, 0.0), 3),
                     'main_pct': _r(100 * max(main, 0.0) / W, 1), 'tail_pct': _r(100 * max(tail, 0.0) / W, 1)})
    mx_main = max(rows, key=lambda x: x['main_t'])
    mx_tail = max(rows, key=lambda x: x['tail_t'])
    if tip_at is not None:
        chk.append({'level': 'stop', 'text': f'From about {tip_at}° the centre of gravity passes the main lug: the item would swing over and the tail rigging goes slack. Release the tail before that angle only with a controlled plan, or move the lugs.'})
    if slack_at is not None:
        chk.append({'level': 'stop', 'text': f'From about {slack_at}° the centre of gravity passes the tail lug: the main crane rigging goes slack and the item rotates on the tail. Put the tail lug on the side that faces up when lying, or move it.'})
    for who, peak, cap, rig in (('Main crane', mx_main['main_t'], _f(main_cap_t), _f(main_rig_t, 0.0) or 0.0),
                                ('Tail crane', mx_tail['tail_t'], _f(tail_cap_t), _f(tail_rig_t, 0.0) or 0.0)):
        if cap:
            g = peak + rig
            u = 100 * g / cap
            lvl = 'stop' if u > 100 else 'warn' if u > 75 else 'ok'
            chk.append({'level': lvl, 'text': f'{who}: highest {g:.2f} t (incl. rigging) = {u:.0f} % of {cap:g} t at its radius.'
                        + (' Tandem / tailing lifts are usually kept to 75 % of each crane.' if u > 75 else '')})
    chk.append({'level': 'info', 'text': f"The main crane takes {rows[0]['main_t']} t lying and {rows[-1]['main_t']} t standing; the tail crane peaks at {mx_tail['tail_t']} t at {mx_tail['angle_deg']}°."})
    chk.append({'level': 'info', 'text': 'Keep both hook lines vertical: the main crane hoists and the tail crane walks or slews in as the item turns. Side-pull is not covered.'})
    return {'rows': rows, 'checks': chk, 'max_main': mx_main, 'max_tail': mx_tail, 'tip_angle_deg': tip_at, 'slack_angle_deg': slack_at}
