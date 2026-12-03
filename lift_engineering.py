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
    'luffing_tower_crane': 'tower', 'self_erecting_tower_crane': 'tower', 'pick_and_carry_crane': 'boom', 'spider_crane': 'boom',
    'derrick_crane': 'boom', 'floating_crane': 'boom', 'gantry_crane': 'overhead',
}
PIVOT_H = {'mobile_crane': 2.8, 'crawler_crane': 2.6, 'loader_crane': 2.4, 'offshore_crane': 7.0, 'port_crane': 9.0, 'excavator': 2.0,
           'pick_and_carry_crane': 2.0, 'spider_crane': 1.3, 'derrick_crane': 1.2, 'floating_crane': 4.5}
TAIL = {'mobile_crane': 5.0, 'crawler_crane': 5.5, 'loader_crane': 3.0, 'offshore_crane': 4.0, 'port_crane': 8.0, 'excavator': 3.0,
        'pick_and_carry_crane': 4.0, 'spider_crane': 1.8, 'derrick_crane': 2.5, 'floating_crane': 6.0}
NO_CWT = ('offshore_crane', 'port_crane', 'derrick_crane')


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
    boom_base = None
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
        elif et == 'floating_crane':
            P('poly', 'crane', points=[[-9.0, -1.2], [9.0, -1.2], [10.5, py - 1.6], [-10.5, py - 1.6]], closed=True, fill='steel')   # hull
            P('line', 'ground', x1=-14, y1=0, x2=R + Ll + 8, y2=0, style='sea')
            text(-13.5, 0.3, 'Water line', size=0.45)
            P('rect', 'crane', x=-3.0, y=py - 1.6, w=5.0, h=1.6, fill='body')
            P('rect', 'crane', x=0.6, y=py - 1.4, w=1.2, h=1.5, fill='cab')
            values['deck_height_m'] = _r(py - 1.6, 2)
            xmin = min(xmin, -11.5)
        elif et == 'derrick_crane':
            M = max(_f(crane.get('mast_m')) or 0.0, 8.0)
            P('rect', 'ground', x=-1.5, y=-0.6, w=3.0, h=0.6, fill='concrete')
            P('rect', 'crane', x=-0.3, y=0.0, w=0.6, h=M, fill='mast')
            for gx in (-M * 0.9, -M * 0.45):
                P('line', 'crane', x1=0, y1=M, x2=gx, y2=0.0, w=0.05, style='rope')
                P('rect', 'ground', x=gx - 0.4, y=-0.5, w=0.8, h=0.5, fill='concrete')
            text(-M * 0.9, 0.5, 'Guy anchor', size=0.42)
            P('rect', 'crane', x=-2.2, y=0.0, w=1.6, h=1.3, fill='body')                   # hoist house
            values['mast_m'] = _r(M, 1)
            xmin = min(xmin, -M - 1.5)
        elif et == 'spider_crane':
            P('rect', 'crane', x=-1.3, y=0.0, w=2.6, h=0.5, fill='track', rx=0.25)
            P('rect', 'crane', x=-1.0, y=0.5, w=2.0, h=0.8, fill='body')
            spread = _f(crane.get('outrigger_spread_m')) or 4.5
            for sx in (-spread / 2, spread / 2):
                P('line', 'crane', x1=sx * 0.3, y1=0.9, x2=sx * 0.8, y2=1.5, w=0.14)
                P('line', 'crane', x1=sx * 0.8, y1=1.5, x2=sx, y2=0.12, w=0.14)
                P('rect', 'ground', x=sx - 0.3, y=0.0, w=0.6, h=0.12, fill='mat')
            text(spread / 2 + 0.4, 0.2, 'Outrigger pads', size=0.4, layer='dim')
            xmin = min(xmin, -spread / 2 - 1)
        elif et == 'pick_and_carry_crane':
            P('rect', 'crane', x=-5.0, y=0.9, w=4.6, h=1.3, fill='body')                   # rear frame (engine)
            P('rect', 'crane', x=0.2, y=0.9, w=3.6, h=1.0, fill='body')                    # front frame (boom)
            P('circle', 'crane', cx=-0.1, cy=1.5, r=0.32, fill='pin')                      # articulation joint
            P('rect', 'crane', x=-1.9, y=2.2, w=1.4, h=1.5, fill='cab')
            for cx in (-3.9, -2.4, 2.0):
                P('circle', 'crane', cx=cx, cy=0.6, r=0.6, fill='wheel')
            text(-0.1, 0.05, 'Articulation', size=0.38, anchor='middle', layer='dim')
            text(-5.0, 2.6, 'No outriggers: capacity on tyres', size=0.42)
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
        if et not in NO_CWT:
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
        boom_base = (0.0, py)
        if et == 'derrick_crane':
            M = values.get('mast_m') or 8.0
            P('line', 'crane', x1=0, y1=M, x2=tip[0], y2=tip[1], w=0.05, style='rope')        # topping lift
        values['boom_angle_deg'] = _r(math.degrees(th), 1)
        values['boom_m'] = _r(L, 1)
        ar = min(4.5, L * 0.3)
        P('arc', 'dim', cx=0, cy=py, r=ar, a1=0, a2=math.degrees(th))
        text(ar + 0.4, py + max(0.6, ar * math.sin(th / 2)) + 0.8, f'Boom angle {math.degrees(th):.1f}°', size=0.5, layer='dim')
        text(tip[0] * 0.45 - 1.0, py + (tip[1] - py) * 0.45 + 1.0, f'Boom {L:.1f} m', size=0.55, layer='dim', rot=-math.degrees(th))
        max_hook = tip[1] - 1.2 - block_h
        values['tip_height_m'] = _r(tip[1], 2)
        xmin = min(xmin, -TAIL.get(et, 5.0) - 1)
    elif fam == 'tower' and et == 'luffing_tower_crane':
        J = _f(crane.get('boom_m')) or max(R * 1.15, 30.0)
        H = _f(crane.get('tower_height_m')) or max(hook_needed + block_h + 4, 20.0)
        if R > J:
            warnings.append(('stop', f'Radius {R:.1f} m is beyond the jib ({J:.1f} m).'))
            R = hook_x = J * 0.97
        P('rect', 'ground', x=-3.0, y=-1.5, w=6.0, h=1.5, fill='concrete')
        P('rect', 'crane', x=-1.0, y=0.0, w=2.0, h=H, fill='mast')
        n = max(4, int(H / 2.5))
        for i in range(n):
            P('line', 'crane', x1=-1.0, y1=H * i / n, x2=1.0, y2=H * (i + 1) / n, w=0.05)
        py = H + 1.5
        P('rect', 'crane', x=-2.0, y=H, w=4.0, h=1.5, fill='body')                          # slewing platform
        P('rect', 'crane', x=-7.5, y=H, w=5.5, h=1.0, fill='boom')                         # counter-jib
        P('rect', 'crane', x=-7.5, y=H - 1.8, w=2.6, h=1.8, fill='counterweight')
        P('poly', 'crane', points=[[-1.0, py], [0.0, py + 6.0], [1.0, py]], closed=False)  # A-frame
        P('rect', 'crane', x=1.2, y=H + 0.2, w=1.6, h=1.8, fill='cab')
        th = math.acos(max(-1.0, min(1.0, R / J)))
        tip = (R, py + J * math.sin(th))
        bw = 0.5
        nx, ny = -math.sin(th) * bw, math.cos(th) * bw
        P('poly', 'boom', points=[[nx, py + ny], [tip[0] + nx, tip[1] + ny], [tip[0] - nx, tip[1] - ny], [-nx, py - ny]], closed=True, fill='boom')
        for i in range(1, 12):
            t1, t2 = (i - 1) / 11, i / 11
            P('line', 'boom', x1=t1 * tip[0] + (nx if i % 2 else -nx), y1=py + t1 * (tip[1] - py) + (ny if i % 2 else -ny),
              x2=t2 * tip[0] + (-nx if i % 2 else nx), y2=py + t2 * (tip[1] - py) + (-ny if i % 2 else ny), w=0.04)
        P('line', 'crane', x1=0.0, y1=py + 6.0, x2=tip[0], y2=tip[1], w=0.05, style='rope')   # luffing ropes
        P('circle', 'boom', cx=0, cy=py, r=0.3, fill='pin')
        P('circle', 'boom', cx=tip[0], cy=tip[1], r=0.35, fill='pin')
        boom_base = (0.0, py)
        max_hook = tip[1] - 1.2 - block_h
        values.update(tower_height_m=_r(H, 1), jib_m=_r(J, 1), boom_m=_r(J, 1), jib_angle_deg=_r(math.degrees(th), 1),
                      boom_angle_deg=_r(math.degrees(th), 1), tip_height_m=_r(tip[1], 2))
        ar = min(5.0, J * 0.25)
        P('arc', 'dim', cx=0, cy=py, r=ar, a1=0, a2=math.degrees(th))
        text(ar + 0.5, py + 1.0, f'Jib angle {math.degrees(th):.1f}°', size=0.5, layer='dim')
        text(tip[0] * 0.5 + 1.0, py + (tip[1] - py) * 0.5 - 0.6, f'Luffing jib {J:.1f} m', size=0.6, layer='dim', rot=-math.degrees(th))
        dim(-2.6, 0, -2.6, H, f'Tower {H:.1f} m')
        xmin, xmax = min(xmin, -9.0), max(xmax, R + 2)
    elif fam == 'tower' and et == 'self_erecting_tower_crane':
        J = _f(crane.get('boom_m')) or max(R + 3, 26.0)
        H = _f(crane.get('tower_height_m')) or max(hook_needed + block_h + 3, 16.0)
        if R > J:
            warnings.append(('stop', f'Radius {R:.1f} m is beyond the jib ({J:.1f} m).'))
            R = hook_x = J * 0.97
        spread = _f(crane.get('outrigger_spread_m')) or 4.5
        P('rect', 'crane', x=-spread / 2, y=0.5, w=spread, h=0.6, fill='steel')              # base chassis
        for sx in (-spread / 2, spread / 2):
            P('rect', 'ground', x=sx - 0.5, y=0.0, w=1.0, h=0.18, fill='mat')
            P('line', 'crane', x1=sx, y1=0.5, x2=sx, y2=0.18, w=0.2)
        P('rect', 'crane', x=-1.6, y=1.1, w=1.4, h=1.4, fill='counterweight')               # base ballast
        P('rect', 'crane', x=-0.6, y=1.1, w=1.2, h=H - 1.1, fill='mast')
        for i in range(max(4, int(H / 2.0))):
            n = max(4, int(H / 2.0))
            P('line', 'crane', x1=-0.6, y1=1.1 + (H - 1.1) * i / n, x2=0.6, y2=1.1 + (H - 1.1) * (i + 1) / n, w=0.04)
        P('rect', 'boom', x=0.0, y=H, w=J, h=0.9, fill='boom')
        P('line', 'crane', x1=0, y1=H + 3.5, x2=0, y2=H + 0.9, w=0.12)
        P('line', 'crane', x1=0, y1=H + 3.5, x2=0.55 * J, y2=H + 0.9, w=0.05, style='rope')
        P('line', 'crane', x1=0, y1=H + 3.5, x2=-3.0, y2=H + 0.5, w=0.05, style='rope')
        P('rect', 'rope', x=R - 0.5, y=H - 0.45, w=1.0, h=0.45, fill='steel')
        tip = (R, H - 0.45)
        max_hook = H - 1.6 - block_h
        values.update(tower_height_m=_r(H, 1), jib_m=_r(J, 1))
        text(J * 0.5, H + 1.4, f'Jib {J:.1f} m (operated from the ground)', size=0.55, layer='dim', anchor='middle')
        dim(-spread / 2 - 1.0, 0, -spread / 2 - 1.0, H, f'Height under hook {H:.1f} m')
        xmin, xmax = min(xmin, -spread / 2 - 2.5), max(xmax, J + 1)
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
        text(span / 2, Hr + 1.3, f"{'Gantry' if et == 'gantry_crane' else 'Bridge'} span {span:.1f} m", size=0.55, layer='dim', anchor='middle')
        if et == 'gantry_crane':
            for cx in (0.0, span):
                P('rect', 'crane', x=cx - 0.9, y=0.0, w=1.8, h=0.6, fill='track')
                P('circle', 'crane', cx=cx - 0.45, cy=0.3, r=0.28, fill='wheel')
                P('circle', 'crane', cx=cx + 0.45, cy=0.3, r=0.28, fill='wheel')
            text(span + 1.0, 0.25, 'Rail clamps / storm pins', size=0.42)
        values.update(span_m=_r(span, 1), runway_height_m=_r(Hr, 1))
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
        if tip is not None and boom_base is not None:
            segs.append((boom_base[0], boom_base[1], tip[0], tip[1]))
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
    # user measurements and notes from the CAD view (layer 'note'; the app draws its own, PDFs draw these)
    for n in (data.get('diagram_notes') or [])[:60] if isinstance(data.get('diagram_notes'), list) else []:
        if not isinstance(n, dict):
            continue
        if n.get('kind') == 'measure':
            c = [_f(n.get(k)) for k in ('x1', 'y1', 'x2', 'y2')]
            if None in c or any(abs(v) > 5000 for v in c):
                continue
            P('dim', 'note', x1=_r(c[0], 3), y1=_r(c[1], 3), x2=_r(c[2], 3), y2=_r(c[3], 3), off=0.0, text=f'{math.hypot(c[2] - c[0], c[3] - c[1]):.2f} m')
            xmin, xmax = min(xmin, c[0], c[2]), max(xmax, c[0], c[2])
        elif n.get('kind') == 'note':
            x, y, t = _f(n.get('x')), _f(n.get('y')), str(n.get('text') or '')[:120]
            if x is None or y is None or not t.strip() or abs(x) > 5000 or abs(y) > 5000:
                continue
            text(x, y, t, size=0.5, layer='note')
            xmin, xmax = min(xmin, x), max(xmax, x + len(t) * 0.3)
    ys = [0.0, -3.0]
    for p in prims:
        for k in ('y', 'y1', 'y2', 'cy'):
            if p.get(k) is not None:
                ys.append(p[k] + (p.get('h') or 0) + (p.get('r') or 0) if k in ('y', 'cy') else p[k])
        for q in p.get('points') or []:
            ys.append(q[1])
    bounds = {'minx': _r(xmin - 1.5, 2), 'maxx': _r(xmax + 1.5, 2), 'miny': _r(min(ys) - 1.0, 2), 'maxy': _r(max(ys) + 1.5, 2)}
    Lw = _f(dims.get('w')) or min(Ll, 2.0)
    scene = {
        'type': et, 'family': fam, 'radius_m': _r(hook_x, 2), 'tip': [_r(tip[0], 2), _r(tip[1], 2)] if tip else None,
        'boom_base': [_r(boom_base[0], 2), _r(boom_base[1], 2)] if boom_base else None,
        'hook_y': _r(hook_y, 2) if hook_y is not None else None, 'block_h': block_h,
        'load': {'l': _r(Ll, 2), 'w': _r(Lw, 2), 'h': _r(Lh, 2), 'bottom': _r(lift_h, 2), 'x': _r(lx + Ll / 2, 2), 't': _r(load_t, 2) if load_t else None},
        'slings': {'spread': _r(a, 2), 'spreader': spreader, 'legs': 0 if not uses_slings else (1 if a <= 0 else (4 if cfg in ('four_leg', 'three_leg') else 2)),
                   'angle_deg': _r(angle, 1)},
        'exclusion_m': _r(margin, 2), 'tail_m': TAIL.get(et), 'outrigger_spread_m': _f(crane.get('outrigger_spread_m')),
        'power': {'x': pl_x, 'h': pl_h, 'mad': mad_m} if (site.get('power_line') and pl_x is not None and pl_h is not None) else None,
        'capacity_t': _r(capacity_t, 2) if capacity_t else None, 'util_pct': _r(util_pct, 1) if util_pct is not None else None, 'values': values,
    }
    return {'prims': prims, 'bounds': bounds, 'values': values, 'warnings': warnings, 'assumed': assumed, 'family': fam, 'scene': scene}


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
    ('pc_slope', 'Pick-and-carry crane tips over on a slope, when articulated or when the load swings', 'Crane overturns onto the crew; load drops', 3, 5,
     ["Derate with the maker's side-slope and articulation charts", 'Carry the load low on the shortest boom, at walking pace',
      'Keep the load uphill; travel up or down slopes, not across', 'Tag lines to stop the load swinging'], 'pick_and_carry_crane'),
    ('weathervane', 'Tower crane cannot weathervane when out of service', 'Jib or crane collapses in high wind', 2, 5,
     ['Slew brake released (free slew) whenever the crane is left', "Luffing jib parked at the maker's out-of-service radius",
      'Anemometer at jib height checked; stop at the in-service limit'], 'tower'),
    ('barge', 'Barge list, trim and motion change the radius and side-load the boom', 'Boom failure, load swings, vessel instability', 3, 5,
     ["Sea state and list/trim within the maker's chart", 'Ballast plan for the lift', 'Tag lines and radio contact with the vessel'], 'floating_crane'),
    ('guy', 'Derrick guy rope or anchor fails', 'Mast and boom collapse', 2, 5,
     ['Guy anchors designed by an engineer and proof-loaded', 'Guys inspected and tensioned before the lift'], 'derrick_crane'),
    ('runaway', 'Gantry crane driven along its rails by wind', 'Crane runs away and hits the rail end or other cranes', 2, 5,
     ['Rail clamps / storm pins set when out of service', 'Wind alarm working; stop at the limit', 'End stops and buffers in place'], 'gantry_crane'),
    ('slab', 'Spider crane pads overload a floor, slab or ramp', 'Floor fails; crane tips', 2, 5,
     ['Engineer check of the floor under each pad', 'Spreader pads sized to the pad load', 'Keep off edges, ducts and voids'], 'spider_crane'),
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
    ground_types = ('mobile_crane', 'crawler_crane', 'loader_crane', 'telehandler', 'excavator', 'pick_and_carry_crane', 'spider_crane',
                    'self_erecting_tower_crane')
    out = []
    for key, hz, cons, L, S, controls, when in HAZARD_LIBRARY:
        ok = (when == 'all' or when == fam or when == et or (when == 'ground' and et in ground_types) or (when == method)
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
    if site.get('over_water') or et in ('offshore_crane', 'floating_crane'):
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

# ─────────────────────────────────────────────────────────────── type-specific rules
# Sources (checked 2026-12-03):
#   CPA TCIG TIN 038 - tower cranes normally have a max in-service design wind of 20 m/s (45 mph); UK industry review:
#     take tower cranes out of service at 16.5 m/s (38 mph) unless the maker says otherwise.
#   HSE safety bulletin - luffing jib tower cranes: free slew when unattended; park the jib at the maker's out-of-service radius.
#   WorkSafe Victoria / SafeWork NSW - pick-and-carry cranes: standard charts only for near-level ground and minor articulation;
#     derate for side slope and articulation; carry the load low, short boom, walking pace, load uphill; tag lines.
#   ISO 12480-1 / regulator guides - multi-crane lifts at most 75 % of each crane's capacity (already in lift_calc).
TOWER_DESIGN_WIND_MS = 20.0
TOWER_UK_OOS_MS = 16.5

STANDARDS = {
    'mobile_crane': ['ASME B30.5', 'BS 7121-3', 'EN 13000', 'ISO 12480-1'],
    'crawler_crane': ['ASME B30.5', 'BS 7121-3', 'EN 13000'],
    'loader_crane': ['BS 7121-4', 'EN 12999', 'ASME B30.22'],
    'pick_and_carry_crane': ['ASME B30.5', 'AS 1418.5', 'Safe Work Australia mobile crane guide'],
    'spider_crane': ['EN 13000', 'BS 7121-3', 'ASME B30.5'],
    'tower_crane': ['ASME B30.3', 'BS 7121-5', 'EN 14439', 'CPA TCIG guidance'],
    'luffing_tower_crane': ['ASME B30.3', 'BS 7121-5', 'EN 14439', 'HSE luffing jib bulletin'],
    'self_erecting_tower_crane': ['ASME B30.29', 'BS 7121-5', 'EN 14439'],
    'derrick_crane': ['ASME B30.6', 'BS 7121-1'],
    'floating_crane': ['ASME B30.8', 'BS 7121-11', 'DNV-ST-0378'],
    'offshore_crane': ['API RP 2D', 'EN 13852-1', 'BS 7121-11'],
    'port_crane': ['EN 13001', 'ILO Code of practice: safety in ports'],
    'overhead_crane': ['ASME B30.2', 'ASME B30.17', 'BS 7121-1'],
    'gantry_crane': ['ASME B30.2', 'EN 15011', 'BS 7121-1'],
    'telehandler': ['ANSI/ITSDF B56.6', 'EN 1459', 'BS 7121-1'],
    'forklift': ['ANSI/ITSDF B56.1', 'ISO 3691-1'],
    'excavator': ['EN 474-5', 'BS 7121-1'],
    'hoist': ['ASME B30.16', 'ASME B30.21', 'EN 13157'],
    'jacking': ['ASME B30.1'],
    'vacuum': ['ASME B30.20', 'EN 13155'],
}
COMMON_STANDARDS = ['LOLER 1998 (UK)', 'OSHA 29 CFR 1926 Subpart CC', 'ASME B30.9 slings', 'ASME B30.26 rigging hardware', 'EN 13414 / EN 1492 slings']

TYPE_INSTRUCTIONS = {
    'luffing_tower_crane': ["Park the jib at the maker's out-of-service radius before leaving the crane", 'Release the slew brake (free slew) when unattended',
                            'Watch the radius: luffing in increases capacity, luffing out reduces it fast'],
    'self_erecting_tower_crane': ['Base on firm, level ground with the outriggers on pads', 'Remote operator keeps sight of the load or uses a signaller',
                                  'Fit the base ballast exactly as the maker specifies'],
    'pick_and_carry_crane': ["Use the side-slope and articulation derating chart, not only the standard chart", 'Carry the load low on the shortest boom, at walking pace',
                             'Keep the load uphill; drive up or down slopes, never across', 'Tag lines on every carried load'],
    'spider_crane': ['Pads on spreader plates sized for the floor', 'Engineer check of slabs, ramps and suspended floors', 'Level the crane before every lift'],
    'derrick_crane': ['Guy anchors and ropes inspected and tensioned', 'Never side-load the boom', 'Engineer-approved set-up for every new position'],
    'floating_crane': ["Keep list and trim inside the maker's chart; ballast for the lift", 'Radio contact with the vessel master', 'Stop if the sea state rises above the limit'],
    'gantry_crane': ['Rail clamps / storm pins on when out of service', 'Travel path and rails clear', 'Wind alarm tested at the start of the shift'],
}


def type_rules(data):
    """Rules for the chosen machine type. Returns (checks, complex_reasons, missing); checks are (key, level, text, ref)."""
    data = _d(data)
    et = data.get('equipment_type') or ''
    fam = MACHINE_FAMILY.get(et, 'boom')
    crane, wind, site = _d(data.get('crane')), _d(data.get('wind')), _d(data.get('site'))
    out, cx, miss = [], [], []
    vmax = _f(wind.get('crane_limit_ms'))
    if fam == 'tower':
        if vmax and vmax > TOWER_DESIGN_WIND_MS:
            out.append(('tower_wind', 'warn', f'In-service wind limit {vmax:g} m/s is above the usual tower crane design value '
                                              f'({TOWER_DESIGN_WIND_MS:g} m/s). Check it in the crane manual.', 'CPA TCIG TIN 038'))
        elif vmax and vmax > TOWER_UK_OOS_MS:
            out.append(('tower_wind', 'info', f'UK industry guidance takes tower cranes out of service at {TOWER_UK_OOS_MS:g} m/s (38 mph) '
                                              'unless the maker allows more.', 'CPA TCIG TIN 038'))
        out.append(('anemometer', 'info', 'Use the anemometer at jib height: wind there is stronger than the ground forecast.', None))
        if site.get('cranes_overlap') and not crane.get('anti_collision'):
            out.append(('anticollision', 'warn', 'Tower cranes overlap: confirm the zoning / anti-collision system is set for this lift.', 'BS 7121-5'))
    if et == 'luffing_tower_crane':
        if not _f(crane.get('oos_radius_m')):
            miss.append("Out-of-service jib radius (from the maker)")
        out.append(('weathervane', 'info', "When unattended: slew brake released and the jib parked at the maker's out-of-service radius.",
                    'HSE luffing jib bulletin'))
    if et == 'pick_and_carry_crane':
        side, fore, art = _f(crane.get('side_slope_deg')), _f(crane.get('fore_aft_slope_deg')), _f(crane.get('articulation_deg'))
        if side is None:
            miss.append('Side slope where the crane works')
        derated = bool(crane.get('derate_chart'))
        if ((side or 0) > 0 or (fore or 0) > 0 or (art or 0) > 0) and not derated:
            out.append(('pc_derate', 'stop', "The standard chart is for level ground and a straight frame. Derate with the maker's side-slope "
                                             'and articulation charts and tick that it is done.', 'WorkSafe Victoria / SafeWork NSW'))
        elif derated:
            out.append(('pc_derate', 'ok', "Capacity derated with the maker's slope and articulation charts.", None))
        if (side or 0) > 0:
            cx.append(f'Pick-and-carry crane on a {side:g}° side slope')
        if crane.get('travel_with_load'):
            cx.append('Crane travels with the load suspended')
            out.append(('pc_travel', 'info', 'Travel with the load: shortest boom, load low, walking pace, load uphill, tag lines.', 'SafeWork NSW'))
    if et == 'floating_crane':
        cx.append('Crane on a floating vessel')
        if not _f(crane.get('list_limit_deg')):
            miss.append("Allowed list / trim from the maker's chart")
        out.append(('float', 'info', 'Capacity depends on list, trim and sea state: use the floating-crane chart, not a land chart.', 'BS 7121-11'))
    if et == 'derrick_crane':
        cx.append('Derrick set-up (guyed or stiff-leg)')
        out.append(('guys', 'info', 'Guy anchors and ropes need an engineer-approved design for each position.', 'ASME B30.6'))
    if et == 'gantry_crane':
        out.append(('railclamp', 'info', 'Outdoor gantry: rail clamps or storm pins on when out of service; wind alarm working.', 'EN 15011'))
    if et == 'spider_crane' and site.get('suspended_floor'):
        cx.append('Spider crane on a suspended floor or slab')
        out.append(('slab', 'warn', 'Suspended floor: an engineer must confirm the slab takes each pad load.', None))
    if et == 'self_erecting_tower_crane':
        out.append(('se_remote', 'info', 'Ground or remote control: the operator needs a clear view of the load or a signaller.', 'ASME B30.29'))
    return out, cx, miss


# ─────────────────────────────────────────────────────────────── plan templates
# Starting points only: method steps, likely hazards, site flags and rigging set-up for common lifts. Weights,
# capacities and radii always come from the job. Hazard keys refer to HAZARD_LIBRARY.
_STD_PREP = ['Confirm the lift plan, crane and rigging with the crew at the briefing.', 'Check the crane and every lifting accessory (pre-use check, certificates).',
             'Set up the crane as planned (outriggers or tracks on the planned mats, level).', 'Set up the exclusion zone and the communication method.']
_STD_LIFT = ['Fit the rigging as planned; check sling angles and that pins are secured.', 'Trial lift 100-300 mm: hold, check balance, brakes and rigging.',
             'Lift, slew and land slowly under the control of one signaller; tag lines on the load.', 'Land on packers, take the weight off the rigging, then unhook.']
_STD_END = ['Stow the rigging, make the crane safe, remove the exclusion zone, record any problems.']

PLAN_TEMPLATES = {
    'steel_erection': ('Steel beam / column erection', 'construction', 'mobile_crane', 'single',
                       'Erecting structural steel with a mobile crane: lifting points, connection at height, tag lines.',
                       {'rigging': {'config': 'two_leg', 'angle_deg': 30}, 'site': {'exclusion_m': 3}},
                       _STD_PREP + ['Check the connection points and that the steel erectors\' access (MEWP / harness anchors) is ready.'] + _STD_LIFT[:3] +
                       ['Hold the member while the erectors make at least the minimum bolted connection; do not release the hook before then.'] + _STD_END,
                       ['drop', 'swing', 'crush', 'pinch', 'wind', 'overturn', 'ground', 'twoblock']),
    'tower_daily': ('Tower crane routine lifts (daily plan)', 'construction', 'tower_crane', 'single',
                    'Routine lifts of materials with a tower crane: one generic plan for the day with the usual loads and set-down areas.',
                    {'rigging': {'config': 'four_leg', 'angle_deg': 30}, 'site': {'exclusion_m': 3, 'cranes_overlap': False}},
                    ['Operator checks the crane at the start of the shift (limits, brakes, anemometer).', 'Confirm the zoning / anti-collision settings and the day\'s lift areas.']
                    + _STD_LIFT + ['Leave the crane in free slew with the hook raised at the end of the shift.'],
                    ['drop', 'swing', 'wind', 'weathervane', 'overlap', 'people', 'blind']),
    'precast_panel': ('Precast concrete panel installation', 'construction', 'mobile_crane', 'single',
                      'Lifting precast panels from the delivery trailer to the frame: large wind area, cast-in lifting anchors, temporary props.',
                      {'rigging': {'config': 'two_leg', 'angle_deg': 15, 'spreader': True}, 'site': {'exclusion_m': 5}, 'crane': {'load_orientation': 'tagline', 'load_angle_deg': 90}},
                      _STD_PREP + ['Check the cast-in anchors are the type and rating on the panel drawing; use the matching lifting clutches.'] + _STD_LIFT[:3] +
                      ['Fix the temporary props before releasing the hook.'] + _STD_END,
                      ['drop', 'wind', 'swing', 'crush', 'overturn', 'ground']),
    'rooftop_hvac': ('Rooftop HVAC / chiller lift (city street)', 'construction', 'mobile_crane', 'single',
                     'Lifting plant onto a roof from the street: road closure, public nearby, roof load and landing frame.',
                     {'rigging': {'config': 'four_leg', 'angle_deg': 30, 'spreader': True}, 'site': {'public_area': True, 'blind_lift': True, 'exclusion_m': 5}},
                     ['Confirm the road / footpath closure permit and the traffic management are in place.'] + _STD_PREP +
                     ['Confirm the roof or landing frame takes the load (structural engineer).', 'Signaller on the roof with radio contact to the operator (blind lift).'] + _STD_LIFT + _STD_END,
                     ['drop', 'public', 'blind', 'people', 'swing', 'crush', 'wind', 'overturn', 'ground']),
    'over_live_plant': ('Lift over live plant (oil and gas / process)', 'oil_gas', 'mobile_crane', 'single',
                        'Lifting in a running plant: area authority permit, isolation or protection of plant under the path, gas testing.',
                        {'rigging': {'config': 'four_leg', 'angle_deg': 30}, 'site': {'over_live_plant': True, 'exclusion_m': 5}},
                        ['Agree the lift with the area authority; work permit and gas test in place.', 'Isolate, protect or shut down the plant under the load path.'] + _STD_PREP + _STD_LIFT + _STD_END,
                        ['drop', 'plant', 'swing', 'wind', 'overturn', 'ground', 'people']),
    'offshore_container': ('Offshore container / basket transfer', 'offshore', 'offshore_crane', 'single',
                           'Supply vessel to platform transfers: sea state, deck crew, tag lines with hooks, landing area.',
                           {'rigging': {'config': 'four_leg', 'angle_deg': 30}, 'site': {'over_water': True, 'exclusion_m': 3}},
                           ['Check sea state and vessel motion against the crane chart (dynamic factor).', 'Radio contact: crane, deck and vessel bridge.'] + _STD_LIFT +
                           ['Deck crew stand clear in a safe haven until the load lands.'] + _STD_END,
                           ['drop', 'water', 'swing', 'crush', 'wind']),
    'personnel_basket': ('Personnel basket (man-riding) lift', 'construction', 'mobile_crane', 'personnel',
                         'Lifting people in a rated basket where no safer way (MEWP, scaffold) is practical.',
                         {'rigging': {'config': 'four_leg', 'angle_deg': 30}, 'site': {'exclusion_m': 3}},
                         ['Show why a MEWP or scaffold cannot be used.', 'Inspect the basket; proof / trial lift with a test weight.', 'Free-fall disabled; anti-two-block working.']
                         + _STD_PREP + ['Occupants in harnesses clipped to the basket anchor.', 'Lift slowly with constant radio contact with the occupants.', 'Rescue plan briefed and the rescue kit ready.'] + _STD_END,
                         ['basket', 'drop', 'wind', 'twoblock', 'swing']),
    'tandem_vessel': ('Tandem lift: vessel / column upending', 'oil_gas', 'crawler_crane', 'tandem',
                      'Two cranes upending a vessel or column: load share, tailing crane, synchronised movements.',
                      {'rigging': {'config': 'two_leg', 'angle_deg': 0, 'spreader': True}, 'site': {'exclusion_m': 10}},
                      ['Engineered lift plan with the load share at every stage of the upend.', 'One lift director controls both cranes on one radio channel.'] + _STD_PREP + _STD_LIFT + _STD_END,
                      ['tandem', 'drop', 'overturn', 'ground', 'wind', 'swing']),
    'forklift_telehandler': ('Forklift / telehandler material handling', 'warehouse', 'telehandler', 'single',
                             'Moving and placing materials with a telehandler or forklift: attachment chart, travel route, pedestrians.',
                             {'site': {'exclusion_m': 3}},
                             ['Check the attachment and use its own capacity chart.', 'Walk the travel route: firm, level, clear of pedestrians and overhead lines.',
                              'Travel with the load low and the boom retracted.', 'Place the load, lower the forks, park on level ground.'],
                             ['forktip', 'people', 'drop', 'crush']),
    'maintenance_hoist': ('Chain hoist for machine maintenance', 'manufacturing', 'hoist', 'single',
                          'Lifting machine parts during maintenance with a chain hoist or beam trolley: rated suspension point, isolation.',
                          {'rigging': {'config': 'single', 'angle_deg': 0}, 'site': {'exclusion_m': 2}},
                          ['Isolate and lock out the machine.', 'Confirm the beam or anchor point is marked with its rating.', 'Check the hoist, chain and hook latch.']
                          + _STD_LIFT + ['Never leave a load hanging; land it before breaks.'],
                          ['hoistanchor', 'drop', 'crush', 'pinch']),
    'port_heavy_item': ('Port / ship heavy item transfer', 'ports', 'port_crane', 'single',
                        'Lifting heavy or project cargo between quay and ship: lashing, ship movement, quay loading.',
                        {'rigging': {'config': 'four_leg', 'angle_deg': 30, 'spreader': True}, 'site': {'over_water': True, 'exclusion_m': 5}},
                        ['Check the quay surface loading and the ship\'s stability with the master.', 'Remove lashings only when the crane has the weight.'] + _STD_PREP + _STD_LIFT + _STD_END,
                        ['drop', 'water', 'swing', 'crush', 'wind', 'ground']),
    'mining_component': ('Mining equipment component change', 'mining', 'crawler_crane', 'single',
                         'Changing a large component (bucket, motor, track frame) on mobile mining equipment in the workshop or field.',
                         {'rigging': {'config': 'four_leg', 'angle_deg': 30}, 'site': {'exclusion_m': 5}},
                         ['Isolate the machine (TARP / lock-out); block and chock it.', 'Confirm the component weight from the maker\'s data and the lifting points.'] + _STD_PREP + _STD_LIFT + _STD_END,
                         ['drop', 'crush', 'pinch', 'ground', 'overturn']),
}


def template_data(key):
    """Plan data for a built-in template: method, hazards (full rows) and the set-up defaults."""
    t = PLAN_TEMPLATES.get(key)
    if not t:
        return None
    label, industry, et, method, desc, defaults, steps, hz_keys = t
    lib = {h[0]: h for h in HAZARD_LIBRARY}
    hazards = []
    for k in hz_keys:
        h = lib.get(k)
        if h:
            key, hz, cons, L, S, controls, _when = h
            hazards.append({'key': key, 'hazard': hz, 'consequence': cons, 'l': L, 's': S, 'controls': list(controls),
                            'lr': max(1, L - 2) if S >= 5 else max(1, L - 1), 'sr': S})
    data = {k: dict(v) if isinstance(v, dict) else v for k, v in defaults.items()}
    data['method'] = '\n'.join(f'{i + 1}. {s}' for i, s in enumerate(steps))
    data['hazards'] = hazards
    return {'key': key, 'label': label, 'industry': industry, 'equipment_type': et, 'lift_method': method, 'description': desc, 'data': data}
