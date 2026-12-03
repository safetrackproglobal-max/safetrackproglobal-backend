"""Lifting engineering: load chart, CAD-style rigging diagram (elevation), overload behaviour, dropped-load energy,
hazard library and risk scoring, lifting permit types, document templates and safety instructions.

Pure Python. lift_calc.evaluate() calls into this module, so the page, the approval gate and the PDF use the same
numbers and the same drawing geometry. Diagram units are metres; x runs from the slew centre (or the left support)
towards the load, y is height above the ground or deck.
"""
import math

G = 9.81


def _f(v, d=None):
    try:
        x = float(v)
        return x if math.isfinite(x) else d
    except (TypeError, ValueError):
        return d


def _d(x):
    return x if isinstance(x, dict) else {}


def _r(x, n=2):
    return None if x is None else round(x, n)


# ─────────────────────────────────────────────────────────────── load chart
def clean_chart(rows):
    """[{radius_m, capacity_t}] sorted by radius; junk rows dropped."""
    out = []
    for r in (rows or [])[:80] if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        rad, cap = _f(r.get('radius_m')), _f(r.get('capacity_t'))
        if rad is not None and cap is not None and rad > 0 and cap > 0:
            out.append({'radius_m': rad, 'capacity_t': cap})
    out.sort(key=lambda r: r['radius_m'])
    return out


def capacity_from_chart(chart, radius):
    """Load charts are read at the next LARGER radius listed (never interpolated upwards). None = off the chart."""
    radius = _f(radius)
    if not chart or radius is None:
        return None
    for row in chart:
        if row['radius_m'] >= radius - 1e-9:
            return row['capacity_t']
    return None


# ─────────────────────────────────────────────────────────────── rigging diagram
MACHINE_FAMILY = {
    'mobile_crane': 'boom', 'crawler_crane': 'boom', 'loader_crane': 'boom', 'offshore_crane': 'boom', 'port_crane': 'boom',
    'excavator': 'boom', 'tower_crane': 'tower', 'overhead_crane': 'overhead', 'telehandler': 'telehandler',
    'forklift': 'forklift', 'hoist': 'hoist', 'jacking': 'jacking', 'vacuum': 'hoist',
}
PIVOT_H = {'mobile_crane': 2.8, 'crawler_crane': 2.6, 'loader_crane': 2.4, 'offshore_crane': 7.0, 'port_crane': 9.0, 'excavator': 2.0}
TAIL = {'mobile_crane': 5.0, 'crawler_crane': 5.5, 'loader_crane': 3.0, 'offshore_crane': 4.0, 'port_crane': 8.0, 'excavator': 3.0}


def _pt_seg(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    qx, qy = ax + t * dx, ay + t * dy
    return math.hypot(px - qx, py - qy), (qx, qy)


def rigging_geometry(data, load_t=None, capacity_t=None, util_pct=None, mad_m=None):
    """Side view of the lift. Returns {'prims', 'bounds', 'values', 'warnings', 'assumed'}.
    prims: line / poly / rect / circle / text / dim / arc / hatch, each with a 'layer'."""
    data = _d(data)
    crane, rig, load, site = _d(data.get('crane')), _d(data.get('rigging')), _d(data.get('load')), _d(data.get('site'))
    et = data.get('equipment_type') or 'mobile_crane'
    fam = MACHINE_FAMILY.get(et, 'boom')
    dims = _d(load.get('dims'))
    prims, warnings, assumed, values = [], [], [], {}

    def P(kind, layer, **k):
        prims.append(dict(kind=kind, layer=layer, **k))

    def dim(x1, y1, x2, y2, text, off=0.0):
        P('dim', 'dim', x1=_r(x1, 3), y1=_r(y1, 3), x2=_r(x2, 3), y2=_r(y2, 3), off=off, text=text)

    def text(x, y, t, size=0.55, anchor='start', layer='label', **k):
        P('text', layer, x=_r(x, 3), y=_r(y, 3), text=t, size=size, anchor=anchor, **k)

    Ll = _f(dims.get('l')) or None
    Lh = _f(dims.get('h')) or None
    if not Ll:
        Ll = 3.0
        assumed.append('load length 3 m')
    if not Lh:
        Lh = 1.5
        assumed.append('load height 1.5 m')
    R = _f(crane.get('radius_m')) or _f(crane.get('pick_radius_m'))
    if not R:
        R = 10.0 if fam in ('boom', 'tower') else 4.0
        if fam in ('boom', 'tower', 'telehandler'):
            assumed.append('radius 10 m')
    lift_h = _f(crane.get('lift_height_m'))
    if lift_h is None:
        lift_h = 1.0
    cfg = rig.get('config') or ('single' if fam in ('forklift', 'jacking') else 'two_leg')
    angle = _f(rig.get('angle_deg'))
    if angle is None:
        angle = 0.0 if cfg in ('single', 'choke') else 30.0
    spreader = bool(rig.get('spreader'))
    uses_slings = fam not in ('forklift', 'jacking') and not (fam == 'telehandler' and not rig.get('config')) and et != 'vacuum'

    # rigging stack height above the load (hook point down to the load top)
    a = 0.0 if cfg in ('single', 'choke') else max(0.4, min(Ll * 0.8, Ll - 0.2))
    tan = math.tan(math.radians(min(max(angle, 0.0), 75.0)))
    if not uses_slings:
        stack, sling_len = 0.0, None
    elif spreader and a > 0:
        hs_top = (a / 2) / tan if tan > 1e-6 else 2.0
        stack = hs_top + 0.35 + 1.2
        sling_len = math.hypot(a / 2, hs_top)
    elif a > 0:
        hs = (a / 2) / tan if tan > 1e-6 else 2.0
        stack = hs
        sling_len = math.hypot(a / 2, hs)
    else:
        stack, sling_len = 1.8, 1.8
    if et == 'vacuum':
        stack = 0.6
    block_h = 0.9 if fam in ('boom', 'tower', 'overhead', 'hoist') or uses_slings else 0.0
    hook_needed = lift_h + Lh + stack           # hook point height needed to hold the load at lift_h
    values['sling_length_m'] = _r(sling_len, 2)

    # ── machine ──
    hook_x = R
    max_hook = None
    tip = None
    ground_y = 0.0
    xmin, xmax = -3.0, R + Ll / 2 + 3
    if fam == 'boom':
        py = PIVOT_H.get(et, 2.8)
        if et == 'offshore_crane':
            deck = 0.0
            P('rect', 'crane', x=-1.0, y=0.0, w=2.0, h=py - 0.8, fill='steel')            # pedestal
            P('line', 'ground', x1=-8, y1=-6, x2=R + Ll + 6, y2=-6, style='sea')
            text(R + Ll / 2 + 1, -5.6, 'Sea level', size=0.5)
            P('rect', 'crane', x=-2.5, y=py - 0.8, w=4.0, h=2.0, fill='body')              # house
        elif et == 'port_crane':
            P('rect', 'crane', x=-3.0, y=0.0, w=1.0, h=py - 1, fill='steel')
            P('rect', 'crane', x=2.0, y=0.0, w=1.0, h=py - 1, fill='steel')
            P('rect', 'crane', x=-3.5, y=py - 1, w=7.0, h=2.2, fill='body')
        elif et == 'crawler_crane' or et == 'excavator':
            P('rect', 'crane', x=-3.6, y=0.0, w=7.2, h=1.2, fill='track', rx=0.6)
            for cx in (-2.8, -1.4, 0.0, 1.4, 2.8):
                P('circle', 'crane', cx=cx, cy=0.6, r=0.42, fill='wheel')
            P('rect', 'crane', x=-3.2, y=1.2, w=4.6, h=1.6, fill='body')
            P('rect', 'crane', x=0.4, y=1.4, w=1.2, h=1.5, fill='cab')
        else:  # mobile / loader
            P('rect', 'crane', x=-5.8, y=0.9, w=10.4, h=1.2, fill='body')                 # carrier
            P('rect', 'crane', x=3.0, y=2.1, w=1.6, h=1.4, fill='cab')                    # carrier cab
            for cx in (-4.6, -3.2, 0.8, 2.3):
                P('circle', 'crane', cx=cx, cy=0.55, r=0.55, fill='wheel')
            P('rect', 'crane', x=-3.6, y=2.1, w=4.2, h=1.3, fill='body')                  # superstructure
            P('rect', 'crane', x=0.7, y=2.1, w=1.1, h=1.5, fill='cab')                    # crane cab
            spread = _f(crane.get('outrigger_spread_m')) or 7.0
            mat = _f(_d(data.get('ground')).get('mat_l_m')) or 1.2
            for sx in (-spread / 2, spread / 2):
                P('line', 'crane', x1=sx * 0.7, y1=1.4, x2=sx, y2=1.4, w=0.25)
                P('line', 'crane', x1=sx, y1=1.4, x2=sx, y2=0.18, w=0.25)
                P('rect', 'ground', x=sx - mat / 2, y=0.0, w=mat, h=0.18, fill='mat')
            text(spread / 2 + mat / 2 + 0.2, 0.25, f'Mat {mat:g} m', size=0.42, layer='dim')
            xmin = min(xmin, -spread / 2 - mat)
        if et not in ('offshore_crane', 'port_crane'):
            P('rect', 'crane', x=-TAIL.get(et, 5.0), y=py - 0.6, w=1.6, h=1.5, fill='counterweight')   # counterweight
        L = _f(crane.get('boom_m'))
        if not L:
            L = math.hypot(R, max(hook_needed + block_h + 2.0 - py, 3.0))
            assumed.append(f'boom length {L:.1f} m (shortest that reaches)')
        if R > L:
            warnings.append(('stop', f'Radius {R:.1f} m is longer than the boom ({L:.1f} m): the crane cannot reach.'))
            R = hook_x = L * 0.97
        th = math.acos(max(-1.0, min(1.0, R / L)))
        tip = (R, py + L * math.sin(th))
        bw = 0.45
        nx, ny = -math.sin(th) * bw, math.cos(th) * bw
        P('poly', 'boom', points=[[0 + nx, py + ny], [tip[0] + nx, tip[1] + ny], [tip[0] - nx, tip[1] - ny], [0 - nx, py - ny]], closed=True, fill='boom')
        for i in range(1, 10):                                                           # lattice
            t1, t2 = (i - 1) / 9, i / 9
            P('line', 'boom', x1=t1 * tip[0] + (nx if i % 2 else -nx), y1=py + t1 * (tip[1] - py) + (ny if i % 2 else -ny),
              x2=t2 * tip[0] + (-nx if i % 2 else nx), y2=py + t2 * (tip[1] - py) + (-ny if i % 2 else ny), w=0.04)
        P('circle', 'boom', cx=0, cy=py, r=0.3, fill='pin')
        P('circle', 'boom', cx=tip[0], cy=tip[1], r=0.35, fill='pin')
        values['boom_angle_deg'] = _r(math.degrees(th), 1)
        values['boom_m'] = _r(L, 1)
        ar = min(4.5, L * 0.3)
        P('arc', 'dim', cx=0, cy=py, r=ar, a1=0, a2=math.degrees(th))
        text(ar + 0.4, py + max(0.6, ar * math.sin(th / 2)) + 0.8, f'Boom angle {math.degrees(th):.1f}°', size=0.5, layer='dim')
        text(tip[0] * 0.45 - 1.0, py + (tip[1] - py) * 0.45 + 1.0, f'Boom {L:.1f} m', size=0.55, layer='dim', rot=-math.degrees(th))
        max_hook = tip[1] - 1.2 - block_h
        values['tip_height_m'] = _r(tip[1], 2)
        xmin = min(xmin, -TAIL.get(et, 5.0) - 1)
    elif fam == 'tower':
        J = _f(crane.get('boom_m')) or max(R + 6, 30.0)
        H = _f(crane.get('tower_height_m')) or max(hook_needed + block_h + 6, 20.0)
        if R > J:
            warnings.append(('stop', f'Radius {R:.1f} m is beyond the jib ({J:.1f} m).'))
            R = hook_x = J * 0.97
        P('rect', 'ground', x=-3.0, y=-1.5, w=6.0, h=1.5, fill='concrete')
        P('rect', 'crane', x=-1.0, y=0.0, w=2.0, h=H, fill='mast')
        n = max(4, int(H / 2.5))
        for i in range(n):
            y1, y2 = H * i / n, H * (i + 1) / n
            P('line', 'crane', x1=-1.0, y1=y1, x2=1.0, y2=y2, w=0.05)
        P('rect', 'boom', x=0.0, y=H, w=J, h=1.2, fill='boom')
        P('rect', 'boom', x=-0.3 * J, y=H, w=0.3 * J, h=1.2, fill='boom')
        P('rect', 'crane', x=-0.3 * J, y=H - 2.0, w=3.0, h=2.0, fill='counterweight')
        P('poly', 'crane', points=[[0, H + 1.2], [0, H + 7.0]], closed=False)
        P('line', 'crane', x1=0, y1=H + 7.0, x2=0.6 * J, y2=H + 1.2, w=0.06)
        P('line', 'crane', x1=0, y1=H + 7.0, x2=-0.3 * J, y2=H + 1.2, w=0.06)
        P('rect', 'crane', x=0.8, y=H + 1.2, w=2.2, h=2.2, fill='cab')
        P('rect', 'rope', x=R - 0.6, y=H - 0.5, w=1.2, h=0.5, fill='steel')              # trolley
        tip = (R, H - 0.5)
        max_hook = H - 2.0 - block_h
        values['tower_height_m'] = _r(H, 1)
        values['jib_m'] = _r(J, 1)
        text(J * 0.5, H + 1.7, f'Jib {J:.1f} m', size=0.6, layer='dim', anchor='middle')
        dim(-1.6, 0, -1.6, H, f'Height under hook {H:.1f} m')
        xmin, xmax = min(xmin, -0.3 * J - 1), max(xmax, J + 1)
    elif fam == 'overhead':
        span = _f(crane.get('span_m')) or max(R * 2, 16.0)
        Hr = _f(crane.get('runway_height_m')) or max(hook_needed + block_h + 2.5, 8.0)
        hook_x = R = min(max(R, 1.0), span - 1.0)
        for cx in (0.0, span):
            P('rect', 'crane', x=cx - 0.4, y=0.0, w=0.8, h=Hr, fill='steel')
        P('rect', 'boom', x=-0.4, y=Hr, w=span + 0.8, h=0.9, fill='boom')
        P('rect', 'rope', x=R - 0.8, y=Hr - 0.7, w=1.6, h=0.7, fill='steel')
        tip = (R, Hr - 0.7)
        max_hook = Hr - 1.6 - block_h
        text(span / 2, Hr + 1.3, f'Bridge span {span:.1f} m', size=0.55, layer='dim', anchor='middle')
        xmin, xmax = -1.5, max(xmax, span + 1.5)
    elif fam == 'telehandler':
        P('rect', 'crane', x=-3.2, y=0.6, w=5.0, h=1.3, fill='body')
        P('rect', 'crane', x=-1.2, y=1.9, w=1.3, h=1.6, fill='cab')
        for cx in (-2.4, 1.0):
            P('circle', 'crane', cx=cx, cy=0.6, r=0.6, fill='wheel')
        pv = (-2.6, 2.4)
        reach = R - pv[0]
        L = _f(crane.get('boom_m'))
        if L and L > reach:
            th = math.acos(reach / L)
        else:
            th = math.radians(40)
            L = reach / math.cos(th)
            assumed.append('boom angle 40°')
        tip = (R, pv[1] + L * math.sin(th))
        P('line', 'boom', x1=pv[0], y1=pv[1], x2=tip[0], y2=tip[1], w=0.5)
        values['boom_angle_deg'] = _r(math.degrees(th), 1)
        if uses_slings:
            max_hook = tip[1] - 0.6 - block_h
        else:  # forks / carriage at the boom head
            P('line', 'rigging', x1=R - Ll / 2, y1=tip[1] - 0.5, x2=R + Ll / 2, y2=tip[1] - 0.5, w=0.12)
            lift_h = tip[1] - 0.5
            max_hook = None
        values['tip_height_m'] = _r(tip[1], 2)
    elif fam == 'forklift':
        P('rect', 'crane', x=-3.0, y=0.4, w=2.8, h=1.4, fill='body')
        P('rect', 'crane', x=-2.6, y=1.8, w=1.6, h=1.4, fill='cab')
        P('rect', 'crane', x=-3.4, y=0.6, w=0.6, h=1.4, fill='counterweight')
        for cx in (-2.4, -0.7):
            P('circle', 'crane', cx=cx, cy=0.4, r=0.4, fill='wheel')
        mh = max(lift_h + Lh + 1.0, 3.0)
        P('rect', 'crane', x=-0.15, y=0.0, w=0.3, h=mh, fill='mast')
        P('line', 'rigging', x1=0.15, y1=lift_h, x2=0.15 + Ll, y2=lift_h, w=0.1)
        hook_x = R = 0.15 + Ll / 2
        text(0.15 + Ll / 2, lift_h - 0.6, f'Load centre {Ll / 2:.2f} m', size=0.42, layer='dim', anchor='middle')
        tip = None
        xmin, xmax = -4.0, Ll + 2.0
    elif fam in ('hoist', 'jacking'):
        Hb = _f(crane.get('beam_height_m')) or (max(hook_needed + block_h + 1.5, 4.5) if fam == 'hoist' else lift_h + Lh + 1)
        hook_x = R = 0.0
        if fam == 'hoist':
            for cx in (-4.0, 4.0):
                P('line', 'crane', x1=cx, y1=0.0, x2=cx * 0.6, y2=Hb, w=0.25)
            P('rect', 'boom', x=-4.5, y=Hb, w=9.0, h=0.5, fill='boom')
            P('rect', 'rope', x=-0.35, y=Hb - 0.9, w=0.7, h=0.9, fill='steel')
            tip = (0.0, Hb - 0.9)
            max_hook = Hb - 1.2 - block_h
            text(4.6, Hb + 0.2, 'Beam / gantry', size=0.5)
            xmin, xmax = -5.5, 5.5 + Ll / 2
        else:
            for cx in (-Ll / 2 + 0.3, Ll / 2 - 0.3):
                P('rect', 'rigging', x=cx - 0.3, y=0.0, w=0.6, h=lift_h, fill='jack')
            text(Ll / 2 + 0.4, lift_h / 2, 'Jacks and packing', size=0.45)
            tip = None
            xmin, xmax = -Ll / 2 - 2, Ll / 2 + 3

    # ── hook, rigging and load ──
    hook_y = None
    if fam not in ('forklift', 'jacking') and (uses_slings or et == 'vacuum'):
        hook_y = hook_needed
        if max_hook is not None and hook_needed > max_hook + 1e-6:
            warnings.append(('stop', f'Not enough hook height: the hook must reach {hook_needed:.1f} m but this set-up allows {max_hook:.1f} m. '
                                     'Risk of two-blocking: use a longer boom or jib, shorter rigging, or lift the load less high.'))
            hook_y = max_hook
            lift_h = hook_y - stack - Lh
        if tip is not None:
            P('line', 'rope', x1=hook_x, y1=tip[1], x2=hook_x, y2=hook_y + block_h, w=0.06, style='rope')
        P('rect', 'rigging', x=hook_x - 0.35, y=hook_y, w=0.7, h=block_h, fill='block')
        P('circle', 'rigging', cx=hook_x, cy=hook_y, r=0.14, fill='pin')
        values['hook_height_m'] = _r(hook_y + block_h, 2)
    load_top = lift_h + Lh
    lx = hook_x - Ll / 2
    if fam == 'telehandler' and not uses_slings:
        lx = R - Ll / 2
    # slings
    if hook_y is not None and uses_slings:
        if spreader and a > 0:
            sp_y = load_top + 1.2
            P('rect', 'rigging', x=hook_x - a / 2 - 0.2, y=sp_y, w=a + 0.4, h=0.35, fill='beam')
            for sx in (-a / 2, a / 2):
                P('line', 'rigging', x1=hook_x, y1=hook_y, x2=hook_x + sx, y2=sp_y + 0.35, w=0.06, style='sling')
                P('line', 'rigging', x1=hook_x + sx, y1=sp_y, x2=hook_x + sx, y2=load_top, w=0.06, style='sling')
            text(hook_x + a / 2 + 0.4, sp_y + 0.1, 'Spreader beam', size=0.45)
        elif a > 0:
            for sx in (-a / 2, a / 2):
                P('line', 'rigging', x1=hook_x, y1=hook_y, x2=hook_x + sx, y2=load_top, w=0.06, style='sling')
                P('circle', 'rigging', cx=hook_x + sx, cy=load_top, r=0.12, fill='pin')
        else:
            P('line', 'rigging', x1=hook_x, y1=hook_y, x2=hook_x, y2=load_top, w=0.06, style='sling')
        if a > 0 and angle > 0:
            P('arc', 'dim', cx=hook_x, cy=hook_y, r=1.0, a1=-90 - angle, a2=-90)
            text(hook_x + 0.5, hook_y - 1.3, f'{angle:.0f}° from vertical', size=0.45, layer='dim')
            if sling_len:
                text(hook_x - a / 4 - 0.4, (hook_y + load_top) / 2, f'Sling {sling_len:.2f} m', size=0.42, layer='dim', anchor='end')
    if et == 'vacuum' and hook_y is not None:
        P('rect', 'rigging', x=hook_x - Ll * 0.35, y=load_top, w=Ll * 0.7, h=0.25, fill='beam')
        P('line', 'rigging', x1=hook_x, y1=hook_y, x2=hook_x, y2=load_top + 0.25, w=0.06)
    # load
    P('rect', 'load', x=lx, y=lift_h, w=Ll, h=Lh, fill='load')
    wtxt = f'{load_t:.2f} t' if load_t else 'LOAD'
    text(lx + Ll / 2, lift_h + Lh / 2 - 0.2, wtxt, size=0.7, anchor='middle', layer='load', bold=True)
    values['load_bottom_m'] = _r(lift_h, 2)
    # drop zone under the load and exclusion zone on the ground
    if lift_h > 0.05:
        P('rect', 'zone', x=lx, y=0.0, w=Ll, h=lift_h, fill='dropzone')
    margin = _f(site.get('exclusion_m'))
    if margin is None:
        margin = 3.0
    zx0 = min(xmin + 0.5, lx - margin)
    zx1 = max(lx + Ll + margin, (tip[0] if tip else hook_x) + margin)
    P('hatch', 'zone', x=zx0, y=-0.6, w=zx1 - zx0, h=0.6)
    text((zx0 + zx1) / 2, -1.3, f'EXCLUSION ZONE  {zx1 - zx0:.1f} m (keep clear of the load and slew path)', size=0.5, anchor='middle', layer='zone')
    xmin, xmax = min(xmin, zx0), max(xmax, zx1)
    # ground
    P('line', 'ground', x1=xmin - 1, y1=0, x2=xmax + 1, y2=0, w=0.08)
    # dimensions
    if fam in ('boom', 'tower', 'telehandler'):
        dim(0, -2.4, hook_x, -2.4, f'Radius {hook_x:.1f} m')
    dim(lx, lift_h - 0.45, lx + Ll, lift_h - 0.45, f'{Ll:.2f} m')
    dim(lx + Ll + 0.6, lift_h, lx + Ll + 0.6, load_top, f'{Lh:.2f} m')
    if lift_h > 0.3:
        dim(lx - 0.8, 0, lx - 0.8, lift_h, f'Lift {lift_h:.1f} m')
    if hook_y is not None:
        dim(lx + Ll + 2.0, 0, lx + Ll + 2.0, hook_y + block_h, f'Hook {hook_y + block_h:.1f} m')
    if tip is not None and fam in ('boom', 'telehandler'):
        dim(lx + Ll + 3.6, 0, lx + Ll + 3.6, tip[1], f'Tip {tip[1]:.1f} m')
        xmax = max(xmax, lx + Ll + 5)
    # capacity tag
    if capacity_t:
        tag = f'Capacity {capacity_t:.2f} t at {hook_x:.1f} m' + (f'  ·  {util_pct:.0f}% used' if util_pct is not None else '')
        tx, ty = ((tip[0], tip[1] + 1.2) if tip else (hook_x, load_top + 3))
        text(tx, ty, tag, size=0.6, anchor='middle', layer='warn' if (util_pct or 0) > 100 else 'cap', bold=True)
    # power line
    pl_x, pl_h = _f(site.get('power_line_x_m')), _f(site.get('power_line_height_m'))
    if site.get('power_line') and pl_x is not None and pl_h is not None:
        P('line', 'power', x1=pl_x - 0.0, y1=0, x2=pl_x, y2=pl_h - 0.4, w=0.18)
        P('circle', 'power', cx=pl_x, cy=pl_h, r=0.25, fill='power')
        if mad_m:
            P('circle', 'power', cx=pl_x, cy=pl_h, r=mad_m, fill='none', style='dashed')
            text(pl_x, pl_h + mad_m + 0.4, f'Minimum approach {mad_m:.2f} m', size=0.45, anchor='middle', layer='power')
        segs = []
        if tip is not None and fam == 'boom':
            segs.append((0, PIVOT_H.get(et, 2.8), tip[0], tip[1]))
        if tip is not None and hook_y is not None:
            segs.append((hook_x, tip[1], hook_x, hook_y))
        segs += [(lx, lift_h, lx + Ll, lift_h), (lx, load_top, lx + Ll, load_top), (lx, lift_h, lx, load_top), (lx + Ll, lift_h, lx + Ll, load_top)]
        if hook_y is not None and a > 0:
            segs += [(hook_x, hook_y, hook_x - a / 2, load_top), (hook_x, hook_y, hook_x + a / 2, load_top)]
        best = min((_pt_seg(pl_x, pl_h, *s) for s in segs), key=lambda z: z[0])
        values['power_clearance_m'] = _r(best[0], 2)
        P('line', 'warn' if (mad_m and best[0] < mad_m) else 'dim', x1=pl_x, y1=pl_h, x2=best[1][0], y2=best[1][1], w=0.05, style='dashed')
        text((pl_x + best[1][0]) / 2 + 0.2, (pl_h + best[1][1]) / 2, f'{best[0]:.1f} m', size=0.5, layer='warn' if (mad_m and best[0] < mad_m) else 'dim', bold=True)
        text(pl_x + 0.4, pl_h + 0.3, f"{_f(site.get('voltage_kv')) or '?'} kV line", size=0.5, layer='power')
        xmin, xmax = min(xmin, pl_x - (mad_m or 1) - 1), max(xmax, pl_x + (mad_m or 1) + 1)
    values['max_hook_height_m'] = _r(max_hook + block_h, 2) if max_hook is not None else None
    ys = [0.0, -3.0]
    for p in prims:
        for k in ('y', 'y1', 'y2', 'cy'):
            if p.get(k) is not None:
                ys.append(p[k] + (p.get('h') or 0) + (p.get('r') or 0) if k in ('y', 'cy') else p[k])
        for q in p.get('points') or []:
            ys.append(q[1])
    bounds = {'minx': _r(xmin - 1.5, 2), 'maxx': _r(xmax + 1.5, 2), 'miny': _r(min(ys) - 1.0, 2), 'maxy': _r(max(ys) + 1.5, 2)}
    return {'prims': prims, 'bounds': bounds, 'values': values, 'warnings': warnings, 'assumed': assumed, 'family': fam}


# ─────────────────────────────────────────────────────────────── overload + dropped load
def drop_energy(mass_t, height_m):
    m, h = _f(mass_t), _f(height_m)
    if not m or not h or m <= 0 or h <= 0:
        return None
    e = m * 1000 * G * h
    v_car = math.sqrt(2 * e / 1500.0) * 3.6
    v_impact = math.sqrt(2 * G * h) * 3.6
    return {'kj': _r(e / 1000, 1), 'height_m': _r(h, 2), 'impact_kmh': _r(v_impact, 1), 'car_kmh': _r(v_car, 0),
            'text': f'If the load falls from {h:.1f} m it hits the ground at about {v_impact:.0f} km/h with {e / 1000:.0f} kJ, '
                    f'like a 1.5 t car crashing at {v_car:.0f} km/h. Nobody may stand under or near it.'}


def overload_effects(equipment_type, util, util2=None, radius=None, boom=None, ground_kpa=None, allow_kpa=None, sling_over=False, rcl=True):
    """What to expect if the lift goes ahead at this load. Empty below 90 %."""
    fam = MACHINE_FAMILY.get(equipment_type or '', 'boom')
    u = max([x for x in (util, util2) if x is not None], default=None)
    out = []
    if u is not None and u > 100:
        over = u - 100
        out.append({'level': 'stop', 'title': f'{over:.0f} % over the rated capacity',
                    'text': 'The lift must not go ahead. Use a bigger machine, a shorter radius, a different configuration or split the load.'})
        if rcl and fam in ('boom', 'tower', 'telehandler'):
            out.append({'level': 'stop', 'title': 'Rated capacity limiter will cut out',
                        'text': 'The limiter should stop hoist-up, boom-down and boom-out motions. Never bypass, re-set or override it to finish a lift.'})
        long_radius = radius is not None and boom and radius > 0.5 * boom
        if fam == 'boom':
            if long_radius:
                out.append({'level': 'stop', 'title': 'Tipping over (stability limit)',
                            'text': 'At long radius the chart is set by stability. The outriggers or tracks on the counterweight side unload first, '
                                    'then lift off, and the crane falls towards the load.'})
            else:
                out.append({'level': 'stop', 'title': 'Structural failure (strength limit)',
                            'text': 'At short radius the chart is set by strength. The boom, jib, hoist rope or hook can buckle or break, often with no warning.'})
        elif fam == 'tower':
            out.append({'level': 'stop', 'title': 'Jib or mast collapse',
                        'text': 'The load-moment and maximum-load limiters trip. If overridden, the jib or mast can fail; tower crane collapses kill people below and around.'})
        elif fam == 'overhead':
            out.append({'level': 'stop', 'title': 'Hoist or girder failure',
                        'text': 'The overload device should trip. The hoist brake can slip, the rope or hook can fail and the bridge girder over-deflects.'})
        elif fam == 'telehandler':
            out.append({'level': 'stop', 'title': 'Forward tip-over',
                        'text': 'The longitudinal load moment indicator should cut out. The rear wheels lift and the machine tips forward, dropping the load.'})
        elif fam == 'forklift':
            out.append({'level': 'stop', 'title': 'Forklift tips forward',
                        'text': 'The rear wheels lift, the truck tips forward and the load falls. Never add counterweight or put people on the back.'})
        elif fam == 'hoist':
            out.append({'level': 'stop', 'title': 'Suspension point or chain failure',
                        'text': 'The brake can slip, the chain or hook can fail, or the beam / anchor point can give way.'})
        if ground_kpa and allow_kpa and fam in ('boom', 'telehandler'):
            out.append({'level': 'warn', 'title': 'Ground can give way',
                        'text': f'Outrigger loads rise with the load moment. Under the mats it is already {ground_kpa:.0f} kPa against {allow_kpa:.0f} kPa allowed.'})
    elif u is not None and u > 90:
        out.append({'level': 'warn', 'title': 'Very close to the limit',
                    'text': 'Small errors push this over 100 %: a weight that was guessed, the load swinging out to a longer radius, wind on the load '
                            'or a snatch when the load leaves the ground. Confirm the weight and keep the radius under control.'})
    if sling_over:
        out.append({'level': 'stop', 'title': 'Slings or shackles overloaded',
                    'text': 'A sling, shackle or fitting can break and the load falls. Use higher-rated gear or a smaller sling angle.'})
    return out


# ─────────────────────────────────────────────────────────────── hazards and risk
# Each hazard: (key, hazard, what can happen, likelihood, severity, controls, when)
# when: 'all', an equipment family, a method, or a site flag.
HAZARD_LIBRARY = [
    ('drop', 'Load falls (sling, fitting or hook failure)', 'Fatal crushing injuries, damage to plant', 3, 5,
     ['Certified, inspected slings and shackles of the right WLL', 'Sling angles within the plan', 'Nobody under the load; exclusion zone',
      'Trial lift 100-300 mm and hold'], 'all'),
    ('overturn', 'Crane overturns', 'Fatal injuries to crew and public; collapse onto structures', 2, 5,
     ['Load chart checked at the largest radius', 'Rated capacity limiter tested', 'Outriggers fully set on mats as planned',
      'Ground checked by a competent person'], 'boom'),
    ('ground', 'Ground or mats give way', 'Crane tips; load drops', 2, 5,
     ['Ground bearing check; mats sized to the outrigger load', 'Keep away from excavations, drains and voids'], 'ground'),
    ('swing', 'Struck by a swinging or rotating load', 'Serious injuries, people knocked from height', 3, 4,
     ['Tag lines', 'Slow, smooth movements', 'Clear the load path; signaller in control'], 'all'),
    ('crush', 'Crushing during landing or between load and structure', 'Crush injuries to hands, feet and body', 3, 4,
     ['Hands-off landing with push sticks or tag lines', 'Packers placed before landing', 'Never stand between the load and a fixed object'], 'all'),
    ('pinch', 'Hands trapped in rigging when the slings tighten', 'Finger and hand injuries', 3, 3,
     ['Hands clear before taking the weight', 'Rigger signals only when everyone is clear'], 'all'),
    ('twoblock', 'Two-blocking (hook block pulled into the boom tip)', 'Rope parts and the load falls', 2, 5,
     ['Anti-two-block device working', 'Enough hook height in the plan'], 'boom'),
    ('wind', 'Wind gusts move the load or the crane', 'Loss of control of the load; crane damage', 3, 4,
     ['Wind measured at the crane before and during the lift', 'Stop at the plan limit; lower limit for large flat loads'], 'all'),
    ('power', 'Contact with or arcing from overhead power lines', 'Electrocution of riggers and anyone touching the crane', 2, 5,
     ['Line isolated by the owner, or physical limits and a spotter', 'Minimum approach distance kept by every part of the crane and load'], 'power_line'),
    ('people', 'Load passes over people or occupied areas', 'Multiple fatalities if the load falls', 2, 5,
     ['Clear and barrier the area under the load path', 'Change the path or the time of the lift'], 'over_people'),
    ('blind', 'Operator cannot see the load', 'Load strikes people or plant', 3, 4,
     ['Dedicated signaller with radio contact', 'Agreed signals and a stop signal'], 'blind_lift'),
    ('tandem', 'Unequal load share in a two-crane lift', 'One crane overloads; both can fail', 2, 5,
     ['Load share calculated from the centre of gravity', 'Each crane at or below 75 %', 'One person directs both cranes'], 'tandem'),
    ('basket', 'People in a basket fall or are struck', 'Fatal fall or crush', 2, 5,
     ['Basket rated and proof-tested', 'Harness clipped to the anchor', 'Total load at most 50 % of capacity', 'Rescue plan ready'], 'personnel'),
    ('plant', 'Load strikes live plant or pressurised equipment', 'Release of hazardous substances, fire', 2, 5,
     ['Isolate or protect the plant', 'Lift path away from live equipment'], 'over_live_plant'),
    ('public', 'Members of the public enter the lift area', 'Injury to the public', 2, 5, ['Barriers and banksmen at access points', 'Road or path closure'], 'public_area'),
    ('night', 'Poor visibility at night', 'Loss of sight of the load', 3, 4, ['Area lighting on the whole load path', 'High-visibility clothing'], 'night'),
    ('water', 'Fall into water / vessel motion during the lift', 'Drowning; load swings with the vessel', 2, 5,
     ['Sea state within the crane limits', 'Life jackets and rescue boat'], 'over_water'),
    ('overlap', 'Collision with another crane', 'Structural damage, dropped loads', 2, 5, ['Zoning / anti-collision system', 'Crane operators coordinate by radio'], 'cranes_overlap'),
    ('forktip', 'Forklift or telehandler tips forward or sideways', 'Operator crushed; load drops', 2, 5,
     ['Use the capacity chart for the attachment', 'Travel with the load low; firm, level ground', 'Seat belt worn'], 'mobile_plant'),
    ('hoistanchor', 'Hoist suspension point fails', 'Load and hoist fall', 2, 5, ['Beam or anchor rated and marked', 'Engineer check for temporary anchors'], 'hoist'),
]

RISK_BANDS = ((4, 'low'), (9, 'medium'), (16, 'high'), (25, 'extreme'))


def risk_band(score):
    for top, name in RISK_BANDS:
        if score <= top:
            return name
    return 'extreme'


def suggest_hazards(data):
    data = _d(data)
    et = data.get('equipment_type') or ''
    fam = MACHINE_FAMILY.get(et, 'boom')
    site = _d(data.get('site'))
    method = data.get('lift_method') or 'single'
    ground_types = ('mobile_crane', 'crawler_crane', 'loader_crane', 'telehandler', 'excavator')
    out = []
    for key, hz, cons, L, S, controls, when in HAZARD_LIBRARY:
        ok = (when == 'all' or when == fam or (when == 'ground' and et in ground_types) or (when == method)
              or (when == 'mobile_plant' and fam in ('telehandler', 'forklift')) or bool(site.get(when)))
        if ok:
            out.append({'key': key, 'hazard': hz, 'consequence': cons, 'l': L, 's': S, 'controls': controls,
                        'lr': max(1, L - 2) if S >= 5 else max(1, L - 1), 'sr': S})
    return out


def hazard_summary(hazards):
    rows = []
    for h in hazards or []:
        if not isinstance(h, dict):
            continue
        L, S = int(_f(h.get('l'), 0) or 0), int(_f(h.get('s'), 0) or 0)
        Lr, Sr = int(_f(h.get('lr'), L) or L), int(_f(h.get('sr'), S) or S)
        if not (1 <= L <= 5 and 1 <= S <= 5):
            continue
        Lr, Sr = min(max(Lr, 1), 5), min(max(Sr, 1), 5)
        rows.append({'hazard': str(h.get('hazard') or '')[:200], 'initial': L * S, 'residual': Lr * Sr,
                     'initial_band': risk_band(L * S), 'residual_band': risk_band(Lr * Sr), 'controls': len(h.get('controls') or [])})
    worst = max(rows, key=lambda r: r['residual'], default=None)
    return {'count': len(rows), 'rows': rows, 'worst': worst}


# ─────────────────────────────────────────────────────────────── permits
# key: (label, when it is needed, conditions [(key, text, critical)])
PERMIT_TYPES = {
    'general': ('General lifting permit', 'Routine lifts where the company requires a permit', [
        ('plan', 'Lift plan approved and attached', True), ('competent', 'Operator, rigger and signaller are trained and authorised', True),
        ('gear', 'Crane and lifting gear certificates in date', True), ('zone', 'Exclusion zone set up', True), ('weather', 'Weather checked and within limits', True)]),
    'complex': ('Complex lift permit', 'Lifts over 75 % capacity, estimated weights, poor ground, night or public areas', [
        ('plan', 'Complex lift plan approved by the appointed person', True), ('ground', 'Ground conditions checked by a competent person', True),
        ('trial', 'Trial lift planned (100-300 mm hold)', True), ('comms', 'Dedicated radio channel agreed', True), ('zone', 'Exclusion zone and sentries in place', True)]),
    'critical': ('Critical / heavy lift permit', 'Over 90 % capacity, over people, near power lines or blind lifts', [
        ('engineered', 'Engineered lift plan and calculations checked by a second competent person', True),
        ('meeting', 'Pre-lift meeting held with everyone involved', True), ('rcl', 'Rated capacity limiter tested and set for this duty', True),
        ('weather', 'Weather forecast for the whole lift window within limits', True), ('emergency', 'Emergency and rescue arrangements briefed', True),
        ('supervisor', 'Lift supervisor present for the whole lift', True)]),
    'tandem': ('Tandem (multi-crane) lift permit', 'Two or more cranes on one load', [
        ('share', 'Load share per crane calculated; each at or below 75 %', True), ('director', 'One lift director controls both cranes', True),
        ('speeds', 'Hoist and travel speeds agreed and rehearsed', True), ('comms', 'Both operators on the same radio channel', True)]),
    'personnel': ('Personnel lifting (man-riding) permit', 'Lifting people in a basket or platform', [
        ('noalt', 'No safer way (MEWP, scaffold) is practical', True), ('basket', 'Basket rated, inspected and proof-tested', True),
        ('trial', 'Trial lift done with a test weight', True), ('harness', 'Harnesses clipped to the anchor point', True),
        ('limit', 'Total load at most 50 % of rated capacity', True), ('rescue', 'Rescue plan ready and briefed', True), ('free', 'Free-fall disabled on the hoist', True)]),
    'power_line': ('Work near overhead power lines permit', 'Any part of the crane or load can come within twice the minimum distance', [
        ('owner', 'Line owner contacted; isolation or written clearance', True), ('limits', 'Physical limits / range limiter set', True),
        ('spotter', 'Dedicated spotter in place', True), ('tags', 'Non-conductive tag lines used', True)]),
    'live_plant': ('Lift over live plant permit', 'Load path crosses live or pressurised equipment', [
        ('isolation', 'Plant isolated or protected (protection frame / shutdown)', True), ('area', 'Area authority has signed the permit', True),
        ('gas', 'Gas test done where flammables are possible', False)]),
    'marine': ('Offshore / marine lift permit', 'Lifts on or between vessels and installations', [
        ('sea', 'Sea state and vessel motion within the crane limits', True), ('deck', 'Deck set-down area clear and rated', True),
        ('comms', 'Radio contact between crane, deck and vessel', True), ('rescue', 'Man-overboard arrangements in place', True)]),
    'tower_erection': ('Tower crane erection / climbing / dismantling permit', 'Erecting, climbing, jumping or dismantling a tower crane', [
        ('method', "Maker's procedure and method statement on site", True), ('assist', 'Assist crane planned and approved', True),
        ('wind', 'Wind below the erection limit', True), ('zone', 'Wide exclusion zone in place', True)]),
    'overhead_maint': ('Overhead crane maintenance permit', 'Working on or near an overhead crane runway', [
        ('isolate', 'Crane isolated and locked out (LOTO)', True), ('stops', 'Runway stops or blocks fitted', True),
        ('height', 'Safe access and fall protection for work at height', True), ('others', 'Other cranes on the runway stopped', True)]),
}


def suggest_permits(data, category):
    data = _d(data)
    site = _d(data.get('site'))
    et = data.get('equipment_type') or ''
    method = data.get('lift_method') or 'single'
    out = ['critical' if category == 'critical' else 'complex' if category == 'complex' else 'general']
    if method == 'tandem':
        out.append('tandem')
    if method == 'personnel':
        out.append('personnel')
    if site.get('power_line'):
        out.append('power_line')
    if site.get('over_live_plant'):
        out.append('live_plant')
    if site.get('over_water') or et == 'offshore_crane':
        out.append('marine')
    return out


# ─────────────────────────────────────────────────────────────── document templates
DOC_TEMPLATES = {
    'lift_plan': ('Lift plan', 'Full plan with checks, people and approval'),
    'rigging_plan': ('Rigging plan and diagram', 'Side-view diagram, rigging gear and sling calculations'),
    'method_statement': ('Method statement', 'Scope, sequence, people, equipment, hazards and emergency'),
    'risk_assessment': ('Risk assessment', 'Hazards scored before and after controls'),
    'briefing': ('Lift briefing / toolbox record', 'Key points and signatures of everyone briefed'),
    'preuse': ('Pre-use inspection checklist', 'Daily check for the machine type'),
    'accessories': ('Lifting accessories register', 'Slings, shackles and beams with certificates'),
    'thorough_exam': ('Thorough examination record', 'Fields for the periodic thorough examination report'),
    'hand_signals': ('Hand signal chart', 'Standard crane hand signals'),
    'rescue_plan': ('Rescue plan', 'For people lifts and rigging at height'),
    'wind_log': ('Wind monitoring log', 'Readings before and during the lift'),
}

PREUSE = {
    'boom': ['Rated capacity limiter / LMI tested', 'Anti-two-block works', 'Hoist and boom brakes hold', 'Wire ropes: no broken wires, kinks or crushing',
             'Hook safety latch works; hook not opened or twisted', 'Outrigger beams, jacks and pads undamaged', 'Tyres / tracks in good order',
             'Load chart in the cab for this configuration', 'Fire extinguisher, horn and lights work', 'No leaks; fluid levels correct'],
    'tower': ['Load-moment and maximum-load limiters tested', 'Slew, trolley and hoist limits work', 'Anemometer reads', 'Brakes hold',
              'Ropes and sheaves in good order', 'Access ladders and guardrails secure', 'Zoning / anti-collision active', 'Base and ties checked'],
    'overhead': ['Upper limit switch stops the hook', 'Travel limits and end stops', 'Pendant / remote buttons and emergency stop', 'Brakes hold the load',
                 'Rope / chain and hook in good order', 'Warning horn and lights', 'Runway clear'],
    'telehandler': ['Load moment indicator tested', 'Correct attachment and its chart', 'Tyres and pressures', 'Brakes and steering', 'Seat belt', 'No leaks'],
    'forklift': ['Forks: no cracks or bends; locks in place', 'Mast chains and hydraulics', 'Brakes, steering and horn', 'Seat belt', 'Data plate legible'],
    'hoist': ['Chain / rope: no damage or stretch', 'Hook latch works', 'Brake holds on test', 'Suspension point rated and marked', 'Trolley moves freely'],
    'jacking': ['Jacks and pumps inspected and in date', 'Packing timbers sound', 'Gauges work', 'Lock rings / safety nuts free'],
}

HAND_SIGNALS = [
    ('Hoist (raise)', 'Forearm vertical, forefinger pointing up, move hand in small horizontal circles.'),
    ('Lower', 'Arm extended downward, forefinger pointing down, move hand in small horizontal circles.'),
    ('Stop', 'Arm extended, palm down, move arm back and forth horizontally.'),
    ('Emergency stop', 'Both arms extended, palms down, move arms back and forth horizontally.'),
    ('Slew / swing', 'Arm extended, point with finger in the direction of swing.'),
    ('Boom up (raise boom)', 'Arm extended, fingers closed, thumb pointing upward.'),
    ('Boom down (lower boom)', 'Arm extended, fingers closed, thumb pointing downward.'),
    ('Extend telescopic boom', 'Both fists in front of the body, thumbs pointing outward.'),
    ('Retract telescopic boom', 'Both fists in front of the body, thumbs pointing toward each other.'),
    ('Travel', 'Arm extended forward, hand open and slightly raised, make a pushing motion in the direction of travel.'),
    ('Dog everything (pause)', 'Clasp hands in front of the body.'),
    ('Use main hoist', 'Tap fist on head, then use the normal signals.'),
    ('Use whip line (auxiliary)', 'Tap elbow with one hand, then use the normal signals.'),
    ('Move slowly', 'Use one hand to give a motion signal and place the other hand motionless next to it.'),
]

GOLDEN_RULES = [
    'Never stand or walk under a suspended load.',
    'No lift without a plan; complex and critical lifts need an approved plan and a permit.',
    'Know the weight. If it is estimated, add a margin and treat the lift as complex.',
    'Only trained, authorised people operate, rig and signal. One signaller at a time.',
    'Check the crane and every piece of lifting gear before use; do not use anything out of date or damaged.',
    'Read the load chart at the largest radius of the lift, for the exact configuration.',
    'Set up on firm, level ground with outriggers fully out on mats as planned.',
    'Keep the minimum distance from power lines with every part of the crane and load.',
    'Stop when the wind reaches the limit for this lift, or when visibility, lightning or anything unexpected makes it unsafe.',
    'Make a trial lift: raise 100-300 mm, hold, check balance, brakes and rigging.',
    'Use tag lines to control the load; never use hands to steady a load at height.',
    'Never bypass the rated capacity limiter or other safety devices.',
    'Anyone can stop the lift. Stop work is everyone\'s right and duty.',
]

MACHINE_INSTRUCTIONS = {
    'boom': ['Outriggers fully extended and pinned as the chart requires', 'Check the crane is level before every lift',
             'Watch the radius grow as the boom deflects and the load swings out', 'Keep the counterweight swing area barriered'],
    'tower': ['Leave the crane in free slew when unattended', 'Follow the zoning and anti-collision settings', 'Respect the in-service wind limit on the anemometer'],
    'overhead': ['Lift vertically: no side pulls or dragging loads', 'Keep the load low when travelling', 'Never ride the hook or the load'],
    'telehandler': ['Use the chart for the fitted attachment and boom angle', 'Travel with the boom retracted and the load low', 'Never lift people unless the machine and basket are rated for it'],
    'forklift': ['Load against the carriage, centre within the load-centre limit', 'Tilt back and keep the load low when travelling', 'Never lift people on the forks'],
    'hoist': ['Use only a marked, rated suspension point', 'Keep the chain straight; no side loading', 'Never leave a load hanging unattended'],
    'jacking': ['Lift in small steps and pack as you go', 'Keep everyone out from under the load between steps', 'Monitor level and pressure throughout'],
}
