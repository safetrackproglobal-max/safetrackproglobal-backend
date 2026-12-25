"""Lifting operations: calculations and rules (pure Python, no database).

One place for every number the lift plan shows, the approval gate uses and the PDF prints.
Sources (the plan shows them next to each check):
  - Sling assemblies: EN 13414-1 mode factors (uniform load method).
  - Wind on the load: EN 13000 / crane makers' formula, v_perm = v_max * sqrt(1.2 * m / (A * cw)).
  - Power lines: OSHA 29 CFR 1926.1408 Table A minimum clearances.
  - Lifting people: OSHA 29 CFR 1926.1431 - total load at most 50 % of the rated capacity.
  - Utilisation bands (75 % / 90 %) and the tandem limit (75 % each crane) are common company rules;
    they are written here as constants so a company can see exactly what the app applies.
Units: tonnes (t), metres (m), metres per second (m/s), kilopascals (kPa = kN/m2), kilovolts (kV).
"""
import math

import lift_engineering as E
import lift_charts as LC
import lift_path as LP
import lift_ground as LG

G = 9.81  # m/s2

EQUIPMENT_TYPES = {
    # key: (label, group, has_outriggers_or_tracks, has_rated_capacity_limiter)
    'mobile_crane': ('Mobile crane (all-terrain, truck, rough-terrain)', 'Cranes', True, True),
    'crawler_crane': ('Crawler crane', 'Cranes', True, True),
    'tower_crane': ('Tower crane: hammerhead or flat-top (trolley jib)', 'Tower cranes', False, True),
    'luffing_tower_crane': ('Tower crane: luffing jib', 'Tower cranes', False, True),
    'self_erecting_tower_crane': ('Self-erecting tower crane', 'Tower cranes', True, True),
    'loader_crane': ('Lorry loader / knuckle-boom crane', 'Cranes', True, True),
    'pick_and_carry_crane': ('Pick-and-carry crane (articulated, non-slewing)', 'Cranes', True, True),
    'spider_crane': ('Spider / mini crawler crane', 'Cranes', True, True),
    'derrick_crane': ('Derrick crane (guy or stiff-leg)', 'Cranes', False, True),
    'floating_crane': ('Floating crane / crane barge', 'Cranes', False, True),
    'overhead_crane': ('Overhead / bridge crane (indoor)', 'Cranes', False, False),
    'gantry_crane': ('Gantry / goliath crane (outdoor, on rails or tyres)', 'Cranes', False, True),
    'offshore_crane': ('Offshore pedestal crane', 'Cranes', False, True),
    'port_crane': ('Ship or port crane (ship-to-shore, mobile harbour, gantry)', 'Cranes', False, True),
    'telehandler': ('Telehandler (forks or hook)', 'Mobile plant', True, True),
    'forklift': ('Forklift / lift truck', 'Mobile plant', False, False),
    'excavator': ('Excavator used for lifting (object handling)', 'Mobile plant', True, True),
    'hoist': ('Hoist, chain block, lever hoist or beam trolley', 'Hoists and rigging', False, False),
    'jacking': ('Jacking, skidding or hydraulic gantry system', 'Hoists and rigging', False, False),
    'vacuum': ('Vacuum lifter', 'Hoists and rigging', False, False),
}

INDUSTRIES = {
    'construction': 'Construction',
    'oil_gas': 'Oil and gas (onshore)',
    'offshore': 'Offshore and marine',
    'ports': 'Ports and shipping',
    'manufacturing': 'Manufacturing',
    'warehouse': 'Warehouse and logistics',
    'mining': 'Mining and quarrying',
    'energy': 'Power and utilities',
    'other': 'Other',
}

# t/m3. Typical values; weigh or use the maker's figure when it matters.
MATERIALS = {
    'steel': ('Steel', 7.85), 'stainless': ('Stainless steel', 8.0), 'cast_iron': ('Cast iron', 7.2),
    'aluminium': ('Aluminium', 2.7), 'copper': ('Copper', 8.96), 'lead': ('Lead', 11.34),
    'concrete_rc': ('Reinforced concrete', 2.5), 'concrete': ('Plain concrete', 2.4), 'brick': ('Brick / blockwork', 1.9),
    'granite': ('Granite / stone', 2.7), 'glass': ('Glass', 2.5), 'hardwood': ('Hardwood', 0.9), 'softwood': ('Softwood', 0.6),
    'water': ('Water', 1.0), 'diesel': ('Diesel / oil', 0.85), 'sand': ('Sand (dry)', 1.6), 'soil': ('Soil (wet)', 1.9),
    'hdpe': ('Plastic (HDPE)', 0.96),
}

SHAPES = {
    'box': ('Box / block / plate', ('l', 'w', 'h')),
    'cylinder': ('Solid cylinder / bar', ('d', 'l')),
    'pipe': ('Pipe / tube', ('od', 't', 'l')),
    'sphere': ('Sphere', ('d',)),
    'beam': ('Section by kg per metre', ('kg_per_m', 'l')),
    'volume': ('Known volume', ('v',)),
}

# Presumed allowable bearing values (kPa), conservative ends of common published ranges.
# Only for a first look: a competent person's ground assessment or test overrides these.
GROUND_PRESETS = {
    'rock': ('Sound rock', 1000), 'dense_gravel': ('Dense gravel / dense sand and gravel', 600),
    'medium_sand': ('Medium dense sand', 200), 'loose_sand': ('Loose sand', 75), 'stiff_clay': ('Stiff clay', 150),
    'firm_clay': ('Firm clay', 75), 'soft_clay': ('Soft clay / made ground', 40), 'hardstanding': ('Engineered hardstanding (design value)', None),
}

# OSHA 1926.1408 Table A: (up to kV, minimum clearance m)
POWER_LINE_TABLE = ((50, 3.05), (200, 4.57), (350, 6.10), (500, 7.62), (750, 10.67), (1000, 13.72))

UTIL_COMPLEX = 75.0     # % of rated capacity: above this the lift is at least complex
UTIL_CRITICAL = 90.0    # above this the lift is critical
TANDEM_EACH_MAX = 75.0  # % for each crane in a tandem lift
PERSONNEL_MAX = 50.0    # % OSHA 1926.1431
ESTIMATE_CONTINGENCY = 10.0  # % added to an estimated weight
SAIL_STANDARD = 1.2     # m2 per tonne assumed by EN 13000 load charts


def _f(v, default=None):
    try:
        if v is None or v == '':
            return default
        x = float(v)
        return x if math.isfinite(x) else default
    except (TypeError, ValueError):
        return default


def _d(x):
    return x if isinstance(x, dict) else {}


def _r(x, n=2):
    return None if x is None else round(x, n)


def item_weight(item):
    """Weight in tonnes of one load part (all dimensions in metres). Returns (weight_t, volume_m3) or (None, None)."""
    qty = max(1, int(_f(item.get('qty'), 1) or 1))
    direct = _f(item.get('weight_t'))
    shape = item.get('shape') or ''
    d = _d(item.get('dims'))
    if shape == 'beam':
        kgm, l = _f(d.get('kg_per_m')), _f(d.get('l'))
        if kgm and l and kgm > 0 and l > 0:
            return kgm * l / 1000.0 * qty, None
        return (direct * qty if direct else None), None
    vol = None
    if shape == 'box':
        l, w, h = _f(d.get('l')), _f(d.get('w')), _f(d.get('h'))
        if all(x and x > 0 for x in (l, w, h)):
            vol = l * w * h
    elif shape == 'cylinder':
        dd, l = _f(d.get('d')), _f(d.get('l'))
        if dd and l and dd > 0 and l > 0:
            vol = math.pi / 4 * dd ** 2 * l
    elif shape == 'pipe':
        od, t, l = _f(d.get('od')), _f(d.get('t')), _f(d.get('l'))
        if od and t and l and od > 0 and l > 0 and 0 < t < od / 2:
            vol = math.pi / 4 * (od ** 2 - (od - 2 * t) ** 2) * l
    elif shape == 'sphere':
        dd = _f(d.get('d'))
        if dd and dd > 0:
            vol = math.pi / 6 * dd ** 3
    elif shape == 'volume':
        v = _f(d.get('v'))
        if v and v > 0:
            vol = v
    if vol is not None:
        density = _f(item.get('density')) or MATERIALS.get(item.get('material') or '', (None, None))[1]
        if density:
            return vol * density * qty, vol * qty
    return (direct * qty if direct else None), vol


def load_summary(load):
    """Net weight, centre of gravity and the parts list. CoG uses each part's x/y (m) from a datum."""
    items = [i for i in (_d(load).get('items') or []) if isinstance(i, dict)]
    parts, total, mx, my, cog_ok = [], 0.0, 0.0, 0.0, bool(items)
    for i in items:
        w, vol = item_weight(i)
        parts.append({'name': (i.get('name') or '')[:80], 'weight_t': _r(w, 3), 'volume_m3': _r(vol, 3)})
        if w:
            total += w
            x, y = _f(i.get('x')), _f(i.get('y'))
            if x is None or y is None:
                cog_ok = False
            else:
                mx += w * x
                my += w * y
    if total > 0:
        cog = {'x': _r(mx / total, 3), 'y': _r(my / total, 3)} if cog_ok else None
        return {'net_t': total, 'from_parts': True, 'parts': parts, 'cog': cog}
    return {'net_t': _f(load.get('weight_t')), 'from_parts': False, 'parts': parts, 'cog': None}


def min_power_clearance(kv):
    kv = _f(kv)
    if kv is None or kv <= 0:
        return None
    for top, m in POWER_LINE_TABLE:
        if kv <= top:
            return m
    return None  # over 1000 kV: the utility / a registered engineer sets the distance


def sling_mode_factor(config, angle_deg):
    """EN 13414-1 mode factor for the sling assembly; None when the angle is not allowed (over 60 deg from vertical)."""
    a = _f(angle_deg, 0.0) or 0.0
    if config == 'single':
        return 1.0
    if config == 'choke':
        return 0.8
    if a > 60:
        return None
    if config == 'two_leg':
        return 1.4 if a <= 45 else 1.0
    if config in ('three_leg', 'four_leg'):
        return 2.1 if a <= 45 else 1.5
    if config == 'basket':
        return 2.0 if a <= 7 else (1.4 if a <= 45 else 1.0)
    return 1.0


def permissible_wind(v_max, mass_t, area_m2, cw=1.2):
    """EN 13000: when the load catches more wind than 1.2 m2 per tonne, the allowed wind speed drops."""
    v_max, mass_t, area_m2, cw = _f(v_max), _f(mass_t), _f(area_m2), _f(cw, 1.2) or 1.2
    if not v_max or not mass_t or not area_m2 or mass_t <= 0 or area_m2 <= 0:
        return v_max, None
    ratio = area_m2 * cw / mass_t
    if ratio <= SAIL_STANDARD:
        return v_max, ratio
    return v_max * math.sqrt(SAIL_STANDARD * mass_t / (area_m2 * cw)), ratio


def _dist_point_seg(p, a, b):
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _seg_seg(a, b, c, d):
    def ccw(p, q, r):
        return (r[1] - p[1]) * (q[0] - p[0]) - (q[1] - p[1]) * (r[0] - p[0])
    d1, d2, d3, d4 = ccw(c, d, a), ccw(c, d, b), ccw(a, b, c), ccw(a, b, d)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)):
        return 0.0
    return min(_dist_point_seg(a, c, d), _dist_point_seg(b, c, d), _dist_point_seg(c, a, b), _dist_point_seg(d, a, b))


def drawing_measures(drawing):
    """Plan-view numbers from the drawing (metres): radius to pick / set-down for each crane and the closest
    approach of the load path (pick -> set-down, plus any drawn path) to a power line."""
    shapes = [s for s in (_d(drawing).get('shapes') or []) if isinstance(s, dict)]

    def pt(s):
        x, y = _f(s.get('x')), _f(s.get('y'))
        return (x, y) if x is not None and y is not None else None

    cranes = [(s.get('label') or f'Crane {n + 1}', pt(s)) for n, s in enumerate(x for x in shapes if x.get('type') == 'crane') if pt(s)]
    picks = [pt(s) for s in shapes if s.get('type') == 'pick' and pt(s)]
    downs = [pt(s) for s in shapes if s.get('type') == 'setdown' and pt(s)]
    out = {'radii': [], 'max_radius_m': None, 'power_line_clearance_m': None}
    crane_shapes = [s for s in shapes if s.get('type') == 'crane' and pt(s)]
    if crane_shapes:
        c0 = pt(crane_shapes[0])
        out['heading'] = _f(crane_shapes[0].get('heading_deg'))
        if picks:
            out['pick_bearing'] = _r(LC.bearing(c0, picks[0]), 1)
            out['pick_radius'] = _r(math.hypot(picks[0][0] - c0[0], picks[0][1] - c0[1]), 2)
        if downs:
            out['setdown_bearing'] = _r(LC.bearing(c0, downs[0]), 1)
            out['setdown_radius'] = _r(math.hypot(downs[0][0] - c0[0], downs[0][1] - c0[1]), 2)
    for label, c in cranes:
        for kind, pts in (('pick', picks), ('set-down', downs)):
            for p in pts:
                r = math.hypot(p[0] - c[0], p[1] - c[1])
                out['radii'].append({'crane': label[:40], 'to': kind, 'radius_m': _r(r, 2)})
    if out['radii']:
        # the governing radius is for the crane doing the lift (the first one drawn); others are shown for reference
        mine = [x['radius_m'] for x in out['radii'] if x['crane'] == cranes[0][0][:40]]
        out['max_radius_m'] = max(mine) if mine else None
    paths = []
    for p in picks:
        for q in downs:
            paths.append((p, q))
    for s in shapes:
        if s.get('type') == 'path':
            ps = [(_f(a.get('x')), _f(a.get('y'))) for a in (s.get('points') or []) if isinstance(a, dict)]
            ps = [a for a in ps if a[0] is not None and a[1] is not None]
            paths += list(zip(ps, ps[1:]))
    lines = []
    for s in shapes:
        if s.get('type') == 'powerline':
            ps = [(_f(a.get('x')), _f(a.get('y'))) for a in (s.get('points') or []) if isinstance(a, dict)]
            ps = [a for a in ps if a[0] is not None and a[1] is not None]
            lines += list(zip(ps, ps[1:]))
    if lines:
        targets = paths or [(p, p) for p in picks + downs]
        if targets:
            out['power_line_clearance_m'] = _r(min(_seg_seg(a, b, c, d) for a, b in targets for c, d in lines), 2)
    return out


def evaluate(data, cranes_state=None, accessories_state=None, people_state=None):
    """Everything the plan needs: totals, checks (ok / warn / stop), category with reasons, and what is missing.
    cranes_state / accessories_state: [(label, code, text)] from the equipment register (code 'ok' = safe to use)."""
    data = data if isinstance(data, dict) else {}
    load, rig, crane = _d(data.get('load')), _d(data.get('rigging')), _d(data.get('crane'))
    ground, wind, site, people = _d(data.get('ground')), _d(data.get('wind')), _d(data.get('site')), _d(data.get('people'))
    method = data.get('lift_method') or 'single'
    etype = data.get('equipment_type') or ''
    checks, complex_r, critical_r, missing = [], [], [], []

    def check(key, level, text, ref=None):
        checks.append({'key': key, 'level': level, 'text': text, 'ref': ref})

    # ── load ──
    ls = load_summary(load)
    net = ls['net_t']
    source = load.get('weight_source') or ''
    cont = _f(load.get('contingency_pct'))
    if source == 'estimated':
        if cont is None:
            cont = ESTIMATE_CONTINGENCY
        if cont < ESTIMATE_CONTINGENCY:
            check('contingency', 'warn', f'The weight is estimated: add at least {ESTIMATE_CONTINGENCY:.0f} % (now {cont:.0f} %).')
        complex_r.append('Load weight is estimated, not confirmed')
    cont = cont or 0.0
    if not net or net <= 0:
        missing.append('Load weight')
    if not source:
        missing.append('Where the load weight comes from')
    load_t = (net or 0.0) * (1 + cont / 100.0)
    hook = _f(rig.get('hook_block_t'), 0.0) or 0.0
    rigging_t = _f(rig.get('rigging_t'), 0.0) or 0.0
    gross = load_t + hook + rigging_t
    if load.get('cog_known') is False:
        complex_r.append('Centre of gravity not known')
        check('cog', 'warn', 'Centre of gravity is not known: plan a trial lift a few centimetres off the ground and check the load hangs level.')

    # ── capacity ──
    radius = _f(crane.get('radius_m'))
    draw = drawing_measures(_d(data.get('drawing')))
    # boom deflection: the loaded radius is larger than the unloaded one (planning allowance, % of radius)
    defl = _f(crane.get('deflection_pct'))
    if defl is None:
        defl = LC.DEFLECTION_DEFAULT.get(etype, 0.0)
    defl = max(0.0, min(defl, 15.0))
    kdef = 1 + defl / 100.0
    # crane library model (injected by the app as crane['_model'] = {'label', 'example', 'verified', 'config'})
    model = crane.get('_model') if isinstance(crane.get('_model'), dict) else None
    mcfg = model.get('config') if model and isinstance(model.get('config'), dict) else None
    boom_m = _f(crane.get('boom_m'))
    model_info = None
    if mcfg:
        rows_, note_ = LC.chart_list(mcfg, boom_m)
        crane = dict(crane, chart=rows_)
        model_info = {'label': model.get('label'), 'config': mcfg.get('label'), 'example': bool(model.get('example')),
                      'verified': model.get('verified'), 'boom_m': boom_m, 'note': note_, 'zones': [z['name'] for z in mcfg.get('zones') or []]}
        if model.get('example'):
            check('model', 'stop', 'The EXAMPLE crane chart is made up for training. Use your crane\'s own chart for a real lift.')
        elif not model.get('verified'):
            check('model', 'warn', f"{model.get('label')}: the chart in the library has not been checked against the maker's chart yet.")
        if boom_m is None:
            missing.append('Boom length (to read the library chart)')
        elif not rows_:
            check('chart', 'stop', f"{note_ or 'No capacity'} in {model.get('label')} ({mcfg.get('label')}): this configuration cannot make the lift.")
        elif note_:
            check('chart', 'info', note_ + '.')
    chart = E.clean_chart(crane.get('chart'))
    pick_r, down_r = _f(crane.get('pick_radius_m')), _f(crane.get('setdown_radius_m'))
    radii = [x for x in (radius, pick_r, down_r, draw['max_radius_m']) if x is not None and x > 0]
    gov_r = max(radii) if radii else None
    cap = _f(crane.get('chart_capacity_t'))
    steps = []
    if defl and gov_r and (chart or mcfg):
        check('deflection', 'info', f'Boom deflection allowance {defl:g} %: the chart is read at {gov_r * kdef:.1f} m instead of {gov_r:.1f} m.')
    if chart:
        for label, r_ in (('Pick', pick_r), ('Set-down', down_r), ('Planned radius', radius), ('Largest on drawing', draw['max_radius_m'])):
            if r_:
                c_ = E.capacity_from_chart(chart, r_ * kdef)
                steps.append({'label': label, 'radius_m': _r(r_, 2), 'loaded_radius_m': _r(r_ * kdef, 2), 'capacity_t': c_,
                              'util_pct': _r(100.0 * gross / c_, 1) if c_ else None})
        if gov_r:
            c_ = E.capacity_from_chart(chart, gov_r * kdef)
            if c_ is None:
                check('chart', 'stop', f"{gov_r * kdef:.1f} m is beyond the load chart (it ends at {chart[-1]['radius_m']:g} m): this configuration cannot make the lift.")
            else:
                if cap and abs(cap - c_) > 1e-6:
                    check('chart', 'info', f'Capacity taken from the load chart at {gov_r * kdef:.1f} m: {c_:g} t (the typed figure {cap:g} t is not used).')
                cap = c_
    # ── capacity all along the slew, pick to set-down (needs a library chart and the angles) ──
    slew = None
    heading = _f(crane.get('heading_deg'))
    if heading is None:
        heading = draw.get('heading')
    pb, db_ = _f(crane.get('pick_bearing_deg')), _f(crane.get('setdown_bearing_deg'))
    if pb is None:
        pb = draw.get('pick_bearing')
    if db_ is None:
        db_ = draw.get('setdown_bearing')
    sp_r = pick_r or draw.get('pick_radius') or radius
    sd_r = down_r or draw.get('setdown_radius') or radius
    if mcfg and boom_m and method != 'tandem':
        if None not in (heading, pb, db_, sp_r, sd_r):
            slew = LC.slew_path(mcfg, boom_m, gross, heading, pb, db_, sp_r, sd_r, crane.get('slew_dir') or 'short', defl)
        elif len(mcfg.get('zones') or []) > 1:
            check('slew', 'info', 'Enter the crane heading and the pick and set-down bearings (or draw them) to check every zone along the slew. '
                                  'Until then the lowest zone is used everywhere.')
    if slew and slew['worst']:
        w = slew['worst']
        if w['capacity_t'] is None:
            check('slew', 'stop', f"Not allowed at bearing {w['bearing']:.0f}° ({w['zone']} zone) at {w['radius_m']:.1f} m: re-plan the slew direction or the set-up.")
        else:
            lvl = 'stop' if w['util_pct'] > 100 else 'warn' if w['util_pct'] > UTIL_CRITICAL else 'ok'
            check('slew', lvl, f"Slew {abs(slew['span_deg']):.0f}° {'clockwise' if slew['direction'] == 'cw' else 'anticlockwise'}: lowest capacity "
                               f"{w['capacity_t']:g} t at bearing {w['bearing']:.0f}° ({w['zone']} zone, {w['radius_m']:.1f} m), {w['util_pct']:.0f} % used.")
            # the path covers pick to set-down; it replaces the all-zones figure unless a larger radius lies outside it
            covers = gov_r is None or gov_r <= max(sp_r, sd_r) + 1e-6
            if covers or cap is None or w['capacity_t'] < cap:
                cap = w['capacity_t']
                gov_r = w['radius_m'] / kdef
        for o in slew['over']:
            check('slew_over', 'stop', f"Over capacity from bearing {o['from']:.0f}° to {o['to']:.0f}° ({o['zone']} zone). Slew the other way or re-plan.")
    util = util2 = share1 = None
    tandem_live = None
    if not cap or cap <= 0:
        if not (chart and gov_r):
            missing.append('Rated capacity from the load chart')
    if not radius and not gov_r and etype not in ('overhead_crane', 'hoist', 'jacking', 'vacuum', 'forklift'):
        missing.append('Working radius / reach')
    if method == 'tandem':
        critical_r.append('Tandem lift (two cranes)')
        cap2 = _f(crane.get('chart_capacity2_t'))
        a, b = _f(crane.get('cog_to_crane1_m')), _f(crane.get('cog_to_crane2_m'))
        if a is not None and b is not None and a >= 0 and b >= 0 and (a + b) > 0:
            share1 = b / (a + b)
        else:
            share1 = (_f(crane.get('share1_pct'), 50.0) or 50.0) / 100.0
            if crane.get('share1_pct') in (None, ''):
                missing.append('Load share (distances from the centre of gravity to each lift point)')
        if not cap2 or cap2 <= 0:
            missing.append('Rated capacity of the second crane')
        l1 = load_t * share1 + hook + rigging_t / 2
        hook2 = _f(rig.get('hook_block2_t'), hook) or 0.0
        l2 = load_t * (1 - share1) + hook2 + rigging_t / 2
        tandem_live = {'cap1': _r(cap, 2) if cap else None, 'cap2': _r(cap2, 2) if cap2 else None, 'share1': _r(share1, 3), 'hook1': _r(hook, 3),
                       'hook2': _r(hook2, 3), 'rigging_t': _r(rigging_t, 3), 'load_t': _r(load_t, 3), 'limit_pct': TANDEM_EACH_MAX}
        if cap and cap > 0:
            util = 100.0 * l1 / cap
        if cap2 and cap2 > 0:
            util2 = 100.0 * l2 / cap2
        for n, u in ((1, util), (2, util2)):
            if u is None:
                continue
            if u > 100:
                check(f'util{n}', 'stop', f'Crane {n} would carry {u:.0f} % of its rated capacity. Do not lift.')
            elif u > TANDEM_EACH_MAX:
                check(f'util{n}', 'stop', f'Crane {n} at {u:.0f} %: in a tandem lift keep each crane at or below {TANDEM_EACH_MAX:.0f} %.',
                      'Common tandem-lift rule')
            else:
                check(f'util{n}', 'ok', f'Crane {n} at {u:.0f} % of rated capacity.')
    elif cap and cap > 0:
        util = 100.0 * gross / cap
        limit = PERSONNEL_MAX if method == 'personnel' else 100.0
        if method == 'personnel':
            critical_r.append('Lifting people in a basket')
        if util > 100:
            check('util', 'stop', f'Total load {gross:.2f} t is {util:.0f} % of the rated capacity ({cap:.2f} t). Do not lift.')
        elif method == 'personnel' and util > PERSONNEL_MAX:
            check('util', 'stop', f'People lift at {util:.0f} %: the total load must be at most {PERSONNEL_MAX:.0f} % of the rated capacity.',
                  'OSHA 29 CFR 1926.1431')
        elif util > UTIL_CRITICAL:
            check('util', 'warn', f'{util:.0f} % of rated capacity: critical lift, needs an engineered plan and a second approval.')
            critical_r.append(f'Over {UTIL_CRITICAL:.0f} % of rated capacity ({util:.0f} %)')
        elif util > UTIL_COMPLEX:
            check('util', 'warn', f'{util:.0f} % of rated capacity: complex lift.')
            complex_r.append(f'Over {UTIL_COMPLEX:.0f} % of rated capacity ({util:.0f} %)')
        else:
            check('util', 'ok', f'{util:.0f} % of rated capacity (limit {limit:.0f} %).')

    # ── slings ──
    cfg = rig.get('config') or ''
    wll = _f(rig.get('sling_wll_t'))
    angle = _f(rig.get('angle_deg'), 0.0) or 0.0
    sling_t = leg_tension = hung = per = None
    if cfg and wll and wll > 0:
        m = sling_mode_factor(cfg, angle)
        hung = load_t  # the slings carry the load below them (hook block and rigging above are not on the legs)
        if method == 'tandem' and share1 is not None:
            hung = load_t * max(share1, 1 - share1)
        if m is None:
            check('sling_angle', 'stop', f'Sling angle {angle:.0f} degrees from vertical: more than 60 degrees is not allowed.', 'EN 13414-1')
        else:
            sling_t = wll * m
            legs_eff = {'single': 1, 'two_leg': 2, 'three_leg': 2, 'four_leg': 2, 'basket': 2, 'choke': 1}.get(cfg, 1)
            leg_tension = hung / (legs_eff * max(math.cos(math.radians(angle)), 1e-6))
            if hung > sling_t:
                check('sling', 'stop', f'Sling assembly rated {sling_t:.2f} t (leg WLL {wll:.2f} t x factor {m}) is less than the load {hung:.2f} t.',
                      'EN 13414-1 mode factors')
            else:
                check('sling', 'ok', f'Sling assembly rated {sling_t:.2f} t for {hung:.2f} t (about {leg_tension:.2f} t in each loaded leg).',
                      'EN 13414-1 mode factors')
            if 45 < angle <= 60:
                check('sling_angle', 'warn', f'Sling angle {angle:.0f} degrees: above 45 degrees the rating drops; use longer slings or a spreader if you can.')
        if cfg in ('three_leg', 'four_leg') and not rig.get('spreader'):
            check('legs', 'info', 'Three- and four-leg slings: assume only two legs take the load unless the legs are equalised.')
    elif cfg and not wll:
        missing.append('Sling working load limit (WLL)')
    shackle = _f(rig.get('shackle_wll_t'))
    if shackle and cfg:
        per = load_t / {'single': 1, 'choke': 1}.get(cfg, 2) / max(math.cos(math.radians(min(angle, 89))), 1e-6)
        if per > shackle:
            check('shackle', 'stop', f'Each shackle may see about {per:.2f} t but is rated {shackle:.2f} t.')

    # ── ground ──
    otl = _f(ground.get('outrigger_load_t'))
    ml, mw = _f(ground.get('mat_l_m')), _f(ground.get('mat_w_m'))
    allow = _f(ground.get('allowable_kpa'))
    gbp = None
    has_ground = EQUIPMENT_TYPES.get(etype, ('', '', False, False))[2]
    if otl and ml and mw and ml > 0 and mw > 0:
        gbp = otl * G / (ml * mw)
        if allow:
            if gbp > allow:
                check('ground', 'stop', f'Ground pressure under the mat {gbp:.0f} kPa is more than the ground can take ({allow:.0f} kPa). Use bigger mats or move the crane.')
            elif gbp > 0.8 * allow:
                check('ground', 'warn', f'Ground pressure {gbp:.0f} kPa is over 80 % of the allowable {allow:.0f} kPa.')
            else:
                check('ground', 'ok', f'Ground pressure {gbp:.0f} kPa against {allow:.0f} kPa allowable.')
        else:
            missing.append('Allowable ground bearing pressure')
    elif has_ground:
        missing.append('Outrigger / track load and mat size')
    mat_rated = _f(ground.get('mat_rated_t'))
    if otl and mat_rated and mat_rated > 0:
        if otl > mat_rated:
            check('mat', 'stop', f'Outrigger / track load {otl:g} t is more than the mat is rated for ({mat_rated:g} t). Use a stronger mat.')
        elif otl > 0.9 * mat_rated:
            check('mat', 'warn', f'Outrigger / track load {otl:g} t is over 90 % of the mat rating ({mat_rated:g} t).')
        else:
            check('mat', 'ok', f'Outrigger / track load {otl:g} t within the mat rating ({mat_rated:g} t).')
    if has_ground and (ground.get('ground_known') or '') in ('', 'unknown'):
        complex_r.append('Ground bearing capacity not assessed')

    # ── wind ──
    vmax = _f(wind.get('crane_limit_ms'))
    vnow = _f(wind.get('forecast_ms'))
    v_perm, ratio = permissible_wind(vmax, gross, _f(wind.get('sail_area_m2')), _f(wind.get('drag_coef'), 1.2))
    if vmax:
        if ratio and ratio > SAIL_STANDARD:
            check('sail', 'warn', f'Large load area ({ratio:.1f} m2 per t): allowed wind drops from {vmax:.1f} to {v_perm:.1f} m/s.', 'EN 13000')
            complex_r.append('Load catches a lot of wind')
        if vnow is not None:
            if vnow > v_perm:
                check('wind', 'stop', f'Forecast wind {vnow:.1f} m/s is over the limit for this lift ({v_perm:.1f} m/s).')
            elif vnow > 0.75 * v_perm:
                check('wind', 'warn', f'Forecast wind {vnow:.1f} m/s is close to the limit ({v_perm:.1f} m/s): check again just before the lift.')
            else:
                check('wind', 'ok', f'Forecast wind {vnow:.1f} m/s, limit {v_perm:.1f} m/s.')
    elif etype not in ('overhead_crane', 'hoist', 'jacking', 'vacuum', 'forklift'):
        missing.append("Maximum wind speed from the maker's chart")

    # ── machine type ──
    _tr = E.type_rules(data)
    for k_, lvl_, txt_, ref_ in _tr[0]:
        check(k_, lvl_, txt_, ref_)
    complex_r += _tr[1]
    missing += _tr[2]

    # ── site ──
    clearance = _f(site.get('clearance_m'))
    geo = E.rigging_geometry(data, load_t, cap, util, min_power_clearance(site.get('voltage_kv')))
    for lvl, txt in geo['warnings']:
        check('diagram', lvl, txt)
    # ── lift path: hoist, slew, lower, with clash checks against the plan view ──
    lift_path = None
    if method != 'tandem':
        try:
            lift_path = LP.build(data, geo, pb, db_, sp_r, sd_r, crane.get('slew_dir') or 'short', min_power_clearance(site.get('voltage_kv')))
        except Exception:          # never let the animation data break the plan checks
            lift_path = None
    if lift_path:
        for c in lift_path['clashes']:
            check(f"path_{c['kind']}", c['level'], c['text'], 'Lift path check')
        tv = _f(crane.get('travel_height_m'))
        if tv is not None and tv < lift_path['suggested_travel_height_m'] - 1e-6:
            check('travel', 'warn', f"Travel height {tv:g} m is below the {lift_path['suggested_travel_height_m']:g} m needed to clear the obstacles crossed.")
    # ── ground: estimated outrigger / track loads, mats, underground features ──
    # ground slope at the set-up (entered on site, or from the site terrain): most makers allow about 1 % for duty
    slope = _f(ground.get('slope_pct'))
    if slope is not None and etype not in ('tower_crane', 'luffing_tower_crane', 'overhead_crane', 'gantry_crane', 'hoist', 'floating_crane', 'offshore_crane'):
        lim = _f(crane.get('max_slope_pct')) or 1.0
        src = 'measured on site' if ground.get('slope_source') == 'measured' else 'from terrain data (about 30 m grid, not the pad itself)'
        if slope > lim:
            check('ground_slope', 'stop' if ground.get('slope_source') == 'measured' else 'warn',
                  f'Ground slope {slope:g} % ({src}) is more than the {lim:g} % the machine allows: level the set-up or use mats / packing to the maker\'s limit.',
                  "Maker's set-up limits; BS 7121-3 / ASME B30.5 level set-up")
        elif ground.get('slope_source') != 'measured':
            check('ground_slope', 'info', f'Site terrain slope is about {slope:g} %: measure the level at the crane position on the day.', None)
    ground_est = None
    try:
        hd = heading if heading is not None else None
        ground_est = LG.evaluate(data, etype, gross, (lift_path or {}).get('frames') if hd is not None else None, (gov_r or radius or 0) * kdef or None, hd)
    except Exception:
        ground_est = None
    if ground_est:
        for lvl_, txt_ in ground_est.get('checks') or []:
            check('ground_est', lvl_, txt_, "Estimate - use the maker's outrigger loads when you have them")
        # no typed outrigger load: use the estimate for the ground check and meter
        if gbp is None and ground_est.get('max_t') and ml and mw and ml > 0 and mw > 0:
            otl = ground_est['max_t']
            gbp = otl * G / (ml * mw)
            if 'Outrigger / track load and mat size' in missing:
                missing.remove('Outrigger / track load and mat size')
        if gbp is None and ground_est.get('max_kpa'):
            gbp = ground_est['max_kpa']
            if 'Outrigger / track load and mat size' in missing:
                missing.remove('Outrigger / track load and mat size')
        dr = _d(data.get('drawing'))
        cxy = tuple(lift_path['origin']) if lift_path and lift_path.get('origin') else None
        if cxy:
            if ground_est.get('method') == 'tracks':
                items_, ugc = LG.underground(dr, cxy, heading, 0, 0, 0, (ground_est['track_length_m'], ground_est['track_gauge_m'], ground_est['track_width_m']))
            else:
                B_ = ground_est.get('base_m') or LG.BASE_DEFAULT.get(etype, 6.0)
                S_ = ground_est.get('spread_m') or _f(crane.get('outrigger_spread_m')) or 7.0
                items_, ugc = LG.underground(dr, cxy, heading, B_, S_, (max(ml or 0, mw or 0) or _f(crane.get('pad_m')) or 0.6) / 2)
                ground_est['pads'] = [{'name': n, 'x': _r(x, 2), 'y': _r(y, 2)} for n, x, y in LG.pads_in_plan(cxy, heading, B_, S_)]
            ground_est['underground'] = items_
            for lvl_, txt_ in ugc:
                check('underground', lvl_, txt_, '45° zone of influence')
                if lvl_ == 'stop':
                    complex_r.append('Crane set up close to an underground feature')
    if geo['values'].get('power_clearance_m') is not None and clearance is None:
        clearance = geo['values']['power_clearance_m']
    if site.get('power_line') or draw['power_line_clearance_m'] is not None:
        kv = _f(site.get('voltage_kv'))
        mad = min_power_clearance(kv)
        if kv is None:
            missing.append('Power line voltage')
        elif mad is None:
            check('power', 'stop', 'Over 1000 kV: the utility or a registered engineer must set the distance.', 'OSHA 1926.1408')
        near = [x for x in (clearance, draw['power_line_clearance_m']) if x is not None]
        if mad and near:
            c = min(near)
            if c < mad:
                check('power', 'stop', f'Closest approach to the power line {c:.1f} m is inside the minimum {mad:.2f} m for {kv:.0f} kV. '
                                       'Isolate the line or re-plan.', 'OSHA 1926.1408 Table A')
            elif c < 2 * mad:
                check('power', 'warn', f'{c:.1f} m from a {kv:.0f} kV line (minimum {mad:.2f} m): spotter and physical limits needed.',
                      'OSHA 1926.1408')
                critical_r.append('Close to a power line')
            else:
                check('power', 'ok', f'{c:.1f} m from the power line (minimum {mad:.2f} m).', 'OSHA 1926.1408 Table A')
        elif mad and not near:
            missing.append('Distance to the power line')
    for key, label, bucket in (('over_people', 'Load passes over occupied areas', critical_r),
                               ('blind_lift', 'Operator cannot see the load (blind lift)', critical_r),
                               ('over_live_plant', 'Over live plant or pressurised equipment', complex_r),
                               ('public_area', 'Next to a public area or road', complex_r),
                               ('night', 'At night or in poor light', complex_r),
                               ('over_water', 'Over water or from a vessel', complex_r),
                               ('cranes_overlap', 'Cranes with overlapping slew areas', complex_r)):
        if site.get(key):
            bucket.append(label)
    if site.get('blind_lift') and not str(people.get('signaller') or '').strip():
        missing.append('Signaller (blind lift)')

    # drawing vs plan radius
    if draw['max_radius_m'] is not None and radius:
        if draw['max_radius_m'] > radius + 0.05:
            check('radius', 'stop', f"The drawing shows a radius of {draw['max_radius_m']:.1f} m, more than the {radius:.1f} m the capacity was taken at.")
        else:
            check('radius', 'ok', f"Radius on the drawing {draw['max_radius_m']:.1f} m is within the planned {radius:.1f} m.")

    # ── equipment register ──
    for label, code, text in (cranes_state or []):
        check('equipment', 'ok' if code == 'ok' else 'stop', f'{label}: {text}')
    for label, code, text in (accessories_state or []):
        check('accessory', 'ok' if code == 'ok' else 'stop', f'{label}: {text}')
    # competence cards linked to the plan: [(role label, name, code, text)], checked against the lift date
    for role, name, code, text in (people_state or []):
        check('competence', 'ok' if code == 'ok' else 'warn' if code == 'expiring' else 'stop', f'{role} {name}: {text}')

    # ── people ──
    if not str(people.get('supervisor') or '').strip():
        missing.append('Lift supervisor')
    if not str(people.get('operator') or '').strip() and etype not in ('hoist', 'jacking'):
        missing.append('Operator')

    category = 'critical' if critical_r else ('complex' if complex_r else 'routine')
    if category != 'routine' and not str(people.get('appointed_person') or '').strip():
        missing.append('Appointed person (plans complex and critical lifts)')

    # ── hazards and risk ──
    hz = E.hazard_summary(data.get('hazards'))
    if hz['count']:
        w = hz['worst']
        if w['residual'] >= 20:
            check('risk', 'stop', f"Risk still {w['residual_band']} after controls ({w['residual']}): {w['hazard']}. Add controls or change the method.")
        elif w['residual'] >= 12:
            check('risk', 'warn', f"Highest risk after controls is {w['residual_band']} ({w['residual']}): {w['hazard']}.")
        else:
            check('risk', 'ok', f"{hz['count']} hazards assessed; highest risk after controls {w['residual_band']} ({w['residual']}).")
    elif category != 'routine':
        missing.append('Hazard and risk assessment')

    # ── load against capacity for every item ──
    meters = []

    def meter(key, label, load_v, cap_v, unit, ref=None):
        if load_v is not None and cap_v:
            meters.append({'key': key, 'label': label, 'load': _r(load_v, 2), 'capacity': _r(cap_v, 2), 'unit': unit,
                           'pct': _r(100.0 * load_v / cap_v, 1), 'ref': ref})
    if method == 'tandem':
        meter('crane', 'Crane 1', (util or 0) * cap / 100 if util is not None and cap else None, cap, 't')
        meter('crane2', 'Crane 2', (util2 or 0) * _f(crane.get('chart_capacity2_t'), 0) / 100 if util2 is not None else None, _f(crane.get('chart_capacity2_t')), 't')
    else:
        meter('crane', 'Crane / boom (total lifted)', gross if cap else None, cap, 't', 'Load chart')
    meter('sling_leg', 'Each loaded sling leg', leg_tension, wll, 't', 'Leg WLL')
    meter('sling_set', 'Sling assembly', hung, sling_t, 't', 'EN 13414-1')
    meter('shackle', 'Each shackle', per, shackle, 't', 'Shackle WLL')
    meter('ground', 'Ground under the mat', gbp, allow, 'kPa', 'Allowable bearing')
    meter('wind', 'Wind', vnow, v_perm, 'm/s', 'Limit for this lift')
    sling_over = any(m['key'] in ('sling_set', 'shackle') and m['pct'] > 100 for m in meters)
    overload = E.overload_effects(etype, util, util2, gov_r or radius, geo['values'].get('boom_m'), gbp, allow, sling_over,
                                  EQUIPMENT_TYPES.get(etype, ('', '', False, True))[3])
    drop = E.drop_energy(load_t, max(_f(geo['values'].get('load_bottom_m'), 0) or 0, _f(crane.get('setdown_height_m'), 0) or 0) or None)
    stops = [c for c in checks if c['level'] == 'stop']
    return {
        'net_t': _r(net, 3), 'contingency_pct': _r(cont, 1), 'load_t': _r(load_t, 3), 'hook_t': _r(hook, 3),
        'rigging_t': _r(rigging_t, 3), 'gross_t': _r(gross, 3), 'cog': ls['cog'], 'parts': ls['parts'],
        'utilization_pct': _r(util, 1), 'utilization2_pct': _r(util2, 1), 'share1_pct': _r(share1 * 100, 1) if share1 is not None else None,
        'sling_assembly_t': _r(sling_t, 2), 'ground_kpa': _r(gbp, 0), 'wind_limit_ms': _r(v_perm, 1),
        'power_min_m': min_power_clearance(site.get('voltage_kv')), 'drawing': draw,
        'category': category, 'reasons': {'critical': critical_r, 'complex': complex_r},
        'checks': checks, 'missing': missing, 'can_approve': not stops and not missing,
        'governing_radius_m': _r(gov_r, 2), 'capacity_t': _r(cap, 2), 'chart': chart, 'steps': steps, 'meters': meters,
        'overload': overload, 'drop': drop, 'diagram': geo, 'risk': hz,
        'permits_suggested': E.suggest_permits(data, category),
        'standards': E.STANDARDS.get(etype, []) + E.COMMON_STANDARDS,
        'deflection_pct': _r(defl, 1), 'model': model_info, 'slew': slew, 'lift_path': lift_path, 'ground_est': ground_est,
        'rose': LC.rose(mcfg, boom_m, (gov_r or 0) * kdef, heading or 0.0) if mcfg and boom_m and gov_r else [],
        'live_chart': _live_chart(mcfg, boom_m, heading, pb, defl) if mcfg and boom_m and method != 'tandem' else None,
        'tandem_live': tandem_live,
    }


def _live_chart(cfg, boom_m, heading, pick_bearing, defl):
    """Chart columns for the chosen boom in every zone, so the 3D view can show capacity live while the crane is moved.
    pick_rel_deg = angle of the pick from the carrier front (None when the bearings are not known: lowest zone is used)."""
    zones = []
    for z in cfg.get('zones') or []:
        rows, _ = LC.column(cfg, z, boom_m)
        if rows:
            zones.append({'name': z['name'], 'from_deg': z.get('from_deg'), 'to_deg': z.get('to_deg'),
                          'rows': [[_r(r, 2), _r(c, 3)] for r, c in rows if c is not None]})
    if not zones:
        return None
    rel = None
    if heading is not None and pick_bearing is not None:
        rel = (pick_bearing - heading) % 360
    return {'boom_m': _r(boom_m, 2), 'deflection_pct': _r(defl or 0, 1), 'pick_rel_deg': _r(rel, 1) if rel is not None else None, 'zones': zones}


def weight_tool(items):
    """Standalone weight + CoG calculator."""
    return load_summary({'items': items})
