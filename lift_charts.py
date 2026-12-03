"""Crane load charts: library models, chart lookup by boom length and slew zone, capacity along the slew path,
boom deflection allowance. Pure Python (no Flask), used by lift_calc.evaluate and the crane library routes.

Rules (conservative, as most lift planning guides advise):
  - Radius between two chart radii -> use the NEXT LARGER radius (lower capacity).
  - Boom length between two chart boom lengths -> use the LOWER capacity of the two neighbouring columns.
  - Boom longer than the longest column or radius beyond the chart -> no capacity (the lift cannot be made).
  - A blank cell means "not allowed" in that configuration.
  - Slew zones are angles measured from the front of the carrier, clockwise seen from above: 0 = over the front,
    90 = right side, 180 = over the rear. A '360' zone covers all round.
  - Boom deflection: telescopic and lattice booms bend under load so the real radius grows. A planning allowance
    (percent of radius) is added before reading the chart; the company sets its own figure.
No maker's data is shipped. The example model is made up for training and is flagged as such everywhere.
"""
import math
import re

MAX_BOOMS, MAX_RADII, MAX_ZONES, MAX_CONFIGS = 40, 80, 4, 30

# Planning allowance for boom deflection, % of radius (editable per plan). Trolley jibs: radius is set by the trolley.
DEFLECTION_DEFAULT = {
    'mobile_crane': 3.0, 'loader_crane': 3.0, 'pick_and_carry_crane': 3.0, 'spider_crane': 3.0, 'telehandler': 3.0,
    'crawler_crane': 2.0, 'derrick_crane': 2.0, 'floating_crane': 2.0, 'offshore_crane': 2.0, 'port_crane': 2.0,
    'luffing_tower_crane': 2.0, 'excavator': 2.0,
}

ZONE_NAMES = {'360': 'All round (360°)', 'front': 'Over the front', 'side': 'Over the side', 'rear': 'Over the rear'}
ZONE_DEFAULT_SECTORS = {'360': (0, 360), 'front': (345, 15), 'rear': (135, 225), 'side': (15, 135)}


def _f(v):
    try:
        if v is None or v == '' or isinstance(v, bool):
            return None
        x = float(str(v).replace(',', '.').strip()) if isinstance(v, str) else float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _r(x, n=2):
    return None if x is None else round(x, n)


def _txt(v, n):
    return re.sub(r'<[^>]*>', '', str(v or '')).strip()[:n]


# ─────────────────────────────────────────────────────────────── import / validation
def parse_grid(text):
    """Pasted chart (from Excel, CSV or the maker's PDF table). First row: boom lengths (first cell is a label).
    First column: radius. Cells: capacity in tonnes, blank or '-' = not allowed.
    Returns (boom_lengths, radii, table, problems)."""
    problems = []
    rows = [r for r in str(text or '').replace('\r', '').split('\n') if r.strip()]
    if len(rows) < 2:
        return [], [], [], ['Paste at least a header row (boom lengths) and one radius row.']
    if any('\t' in r for r in rows):
        def split(r):
            return r.split('\t')
    elif any(';' in r for r in rows):          # European CSV: decimal commas
        def split(r):
            return [c.strip() for c in r.split(';')]
    elif any(',' in r for r in rows):
        def split(r):
            return [c.strip() for c in r.split(',')]
    else:
        def split(r):
            return r.split()
    head = split(rows[0])
    booms = [_f(x) for x in head[1:]]
    if not booms or any(b is None for b in booms):
        problems.append('The first row must be a label followed by the boom lengths in metres.')
        booms = [b for b in booms if b is not None]
    radii, table = [], []
    for i, r in enumerate(rows[1:], start=2):
        cells = split(r)
        rad = _f(cells[0]) if cells else None
        if rad is None:
            problems.append(f'Row {i}: the first cell must be the radius in metres.')
            continue
        vals = []
        for c in cells[1:len(booms) + 1]:
            c = c.strip()
            vals.append(None if c in ('', '-', '–', '—', 'x', 'X', 'n/a', 'N/A') else _f(c))
            if c not in ('', '-', '–', '—', 'x', 'X', 'n/a', 'N/A') and _f(c) is None:
                problems.append(f'Row {i}: "{c[:12]}" is not a number.')
        vals += [None] * (len(booms) - len(vals))
        radii.append(rad)
        table.append(vals)
    return booms, radii, table, problems


def clean_config(raw, idx=0):
    """Validate one configuration. Returns (config, problems)."""
    p = []
    raw = raw if isinstance(raw, dict) else {}
    booms = [_f(b) for b in (raw.get('boom_lengths') or [])][:MAX_BOOMS]
    radii = [_f(r) for r in (raw.get('radii') or [])][:MAX_RADII]
    label = _txt(raw.get('label'), 160) or f'Configuration {idx + 1}'
    if not booms or any(b is None or b <= 0 or b > 300 for b in booms):
        p.append(f'{label}: boom lengths must be numbers between 0 and 300 m.')
    elif booms != sorted(booms) or len(set(booms)) != len(booms):
        p.append(f'{label}: boom lengths must go up from left to right with no repeats.')
    if not radii or any(r is None or r < 0 or r > 300 for r in radii):
        p.append(f'{label}: radii must be numbers between 0 and 300 m.')
    elif radii != sorted(radii) or len(set(radii)) != len(radii):
        p.append(f'{label}: radii must go up from top to bottom with no repeats.')
    zones = []
    for z in (raw.get('zones') or [])[:MAX_ZONES]:
        if not isinstance(z, dict):
            continue
        name = z.get('name') if z.get('name') in ZONE_NAMES else '360'
        a, b = ZONE_DEFAULT_SECTORS[name]
        fa, fb = _f(z.get('from_deg')), _f(z.get('to_deg'))
        if name != '360' and fa is not None and fb is not None:
            a, b = fa % 360, fb % 360
        tab = []
        for row in (z.get('table') or [])[:len(radii)]:
            row = row if isinstance(row, list) else []
            cells = [_f(c) for c in row[:len(booms)]]
            cells = [None if (c is None or c <= 0) else round(c, 3) for c in cells]
            cells += [None] * (len(booms) - len(cells))
            tab.append(cells)
        tab += [[None] * len(booms) for _ in range(len(radii) - len(tab))]
        if any(c is not None and c > 5000 for r in tab for c in r):
            p.append(f'{label}: a capacity over 5000 t looks wrong.')
        if not any(c is not None for r in tab for c in r):
            p.append(f'{label} ({ZONE_NAMES[name]}): the chart has no capacities.')
        zones.append({'name': name, 'from_deg': a, 'to_deg': b, 'table': tab})
    if not zones:
        p.append(f'{label}: add at least one chart (all round, or front / side / rear).')
    cfg = {
        'id': _txt(raw.get('id'), 20) or f'c{idx + 1}', 'label': label,
        'counterweight_t': _f(raw.get('counterweight_t')), 'outriggers': _txt(raw.get('outriggers'), 80),
        'notes': _txt(raw.get('notes'), 400), 'boom_lengths': booms, 'radii': radii, 'zones': zones,
    }
    return cfg, p


def clean_model(raw):
    raw = raw if isinstance(raw, dict) else {}
    problems, configs = [], []
    for i, c in enumerate((raw.get('configs') or [])[:MAX_CONFIGS]):
        cfg, p = clean_config(c, i)
        configs.append(cfg)
        problems += p
    if not configs:
        problems.append('Add at least one configuration with its load chart.')
    ids = [c['id'] for c in configs]
    if len(set(ids)) != len(ids):
        for i, c in enumerate(configs):
            c['id'] = f'c{i + 1}'
    if not _txt(raw.get('maker'), 80) or not _txt(raw.get('model'), 120):
        problems.append('Maker and model are needed.')
    caps = [c for cfg in configs for z in cfg['zones'] for r in z['table'] for c in r if c is not None]
    return {'configs': configs, 'max_capacity_t': max(caps) if caps else None}, problems


# ─────────────────────────────────────────────────────────────── lookup
def zone_for(config, rel_deg):
    """Zones that apply at an angle measured from the carrier front (clockwise). A front / side / rear chart
    replaces the all-round chart inside its sector; overlapping sectors: all of them apply (lowest wins)."""
    rel = rel_deg % 360
    zones = config.get('zones') or []
    hits = []
    for z in zones:
        if z['name'] == '360':
            continue
        a, b = z['from_deg'] % 360, z['to_deg'] % 360
        if (a <= b and a <= rel <= b) or (a > b and (rel >= a or rel <= b)):
            hits.append(z)
    return hits or [z for z in zones if z['name'] == '360']


def column(config, zone, boom_m):
    """[(radius, capacity)] for a boom length. Between two columns: lower of the two. Returns (rows, note)."""
    booms = config.get('boom_lengths') or []
    if boom_m is None or not booms:
        return None, 'Boom length not set'
    if boom_m > booms[-1] + 1e-6:
        return None, f'Boom {boom_m:g} m is longer than the chart ({booms[-1]:g} m)'
    if boom_m < booms[0] - 1e-6:
        return None, f'Boom {boom_m:g} m is shorter than the shortest chart column ({booms[0]:g} m)'
    j = next(i for i, b in enumerate(booms) if b >= boom_m - 1e-6)
    exact = abs(booms[j] - boom_m) < 1e-6
    rows = []
    for rad, row in zip(config['radii'], zone['table']):
        a = row[j]
        if not exact:
            b = row[j - 1]
            a = None if a is None or b is None else min(a, b)
        rows.append((rad, a))
    note = None if exact else f'Boom {boom_m:g} m: lower of the {booms[j - 1]:g} m and {booms[j]:g} m columns used'
    return rows, note


def capacity_at(rows, radius):
    """Next larger chart radius. None = beyond the chart or not allowed."""
    if rows is None or radius is None:
        return None
    for rad, cap in rows:
        if rad >= radius - 1e-6:
            return cap
    return None


def capacity(config, boom_m, radius, rel_deg=None):
    """Capacity at a radius (and slew angle). Without an angle: the lowest of all zones (conservative)."""
    zones = zone_for(config, rel_deg) if rel_deg is not None else (config.get('zones') or [])
    best = None
    names = []
    for z in zones:
        rows, _ = column(config, z, boom_m)
        c = capacity_at(rows, radius)
        names.append(z['name'])
        if c is None:
            return None, z['name']
        best = c if best is None else min(best, c)
    return best, '/'.join(names) if names else None


def chart_list(config, boom_m, rel_deg=None):
    """Chart as [{'radius_m','capacity_t'}] for lift_calc: the lowest of the zones that apply (all zones when no
    angle is given). Leading blank radii (too close for this boom) are skipped; the chart ends at the first blank after."""
    zones = zone_for(config, rel_deg) if rel_deg is not None else (config.get('zones') or [])
    if not zones:
        return [], 'No chart for this slew angle'
    cols, note = [], None
    for z in zones:
        rows, note = column(config, z, boom_m)
        if rows is None:
            return [], note
        cols.append(rows)
    out = []
    for i, rad in enumerate(config.get('radii') or []):
        caps = [c[i][1] for c in cols]
        if any(c is None for c in caps):
            if out:
                break
            continue
        out.append({'radius_m': rad, 'capacity_t': min(caps)})
    return out, note


# ─────────────────────────────────────────────────────────────── slew path
def bearing(a, b):
    """Plan-view bearing from a to b in degrees, 0 = up the drawing (north), clockwise. Drawing y grows downwards."""
    return math.degrees(math.atan2(b[0] - a[0], -(b[1] - a[1]))) % 360


def slew_path(config, boom_m, gross_t, heading, pick_b, down_b, pick_r, down_r, direction='short', deflection_pct=0.0, step=2.0):
    """Capacity every `step` degrees from pick to set-down. Radius changes linearly along the slew.
    heading: bearing of the carrier front. direction: 'short', 'cw' or 'ccw'. Returns a dict or None."""
    if None in (heading, pick_b, down_b, pick_r, down_r) or not gross_t:
        return None
    cw = (down_b - pick_b) % 360
    if direction == 'cw':
        span = cw
    elif direction == 'ccw':
        span = -((pick_b - down_b) % 360)
    else:
        span = cw if cw <= 180 else cw - 360
    n = max(1, int(abs(span) / step))
    pts, worst, over, prev_over = [], None, [], False
    for i in range(n + 1):
        t = i / n
        b = (pick_b + span * t) % 360
        r0 = pick_r + (down_r - pick_r) * t
        r = r0 * (1 + (deflection_pct or 0) / 100.0)
        rel = (b - heading) % 360
        cap, zname = capacity(config, boom_m, r, rel)
        util = (100.0 * gross_t / cap) if cap else None
        pt = {'bearing': _r(b, 1), 'rel': _r(rel, 1), 'radius_m': _r(r, 2), 'plan_radius_m': _r(r0, 2), 'zone': zname, 'capacity_t': cap, 'util_pct': _r(util, 1)}
        pts.append(pt)
        bad = cap is None or util > 100
        if bad and not prev_over:
            over.append({'from': pt['bearing'], 'to': pt['bearing'], 'zone': zname})
        if bad:
            over[-1]['to'] = pt['bearing']
        prev_over = bad
        if worst is None or (worst['capacity_t'] is not None and (cap is None or (util or 0) > (worst['util_pct'] or 0))):
            worst = pt
    return {'points': pts, 'worst': worst, 'over': over, 'span_deg': _r(span, 1), 'direction': 'cw' if span >= 0 else 'ccw',
            'heading': _r(heading, 1), 'pick_bearing': _r(pick_b, 1), 'setdown_bearing': _r(down_b, 1)}


def rose(config, boom_m, radius, heading=0.0, step=5.0):
    """Capacity all round at one radius (for the capacity rose): [{'bearing','rel','capacity_t','zone'}]."""
    if not config or radius is None:
        return []
    out = []
    a = 0.0
    while a < 360 - 1e-6:
        cap, zname = capacity(config, boom_m, radius, (a - heading) % 360)
        out.append({'bearing': a, 'rel': _r((a - heading) % 360, 1), 'capacity_t': cap, 'zone': zname})
        a += step
    return out


# ─────────────────────────────────────────────────────────────── example (made up, for training)
def example_model():
    """A made-up 60 t all-terrain crane chart for training and demos. NOT a real crane: every plan that uses it is warned."""
    booms = [11.0, 15.2, 19.4, 23.6, 27.8, 32.0, 36.2, 40.0]
    radii = [3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0, 24.0, 26.0, 28.0, 30.0, 34.0, 38.0]

    def cap(rad, boom, factor):
        if rad > boom * 0.95 or rad < 3.0:
            return None
        base = 60.0 * (3.0 / max(rad, 3.0)) ** 1.08 * (1 - 0.012 * (boom - 11.0))
        return round(max(0.0, base * factor), 1) or None
    rear = [[cap(r, b, 1.0) for b in booms] for r in radii]
    allround = [[cap(r, b, 0.82) for b in booms] for r in radii]
    return {
        'maker': 'EXAMPLE', 'model': 'Example 60 t all-terrain (made-up chart, training only)', 'equipment_type': 'mobile_crane',
        'configs': [{
            'id': 'c1', 'label': '12 t counterweight, outriggers fully extended (7.2 m)', 'counterweight_t': 12.0, 'outriggers': 'Full 7.2 m',
            'notes': 'Made-up numbers to show how charts work. Never use for a real lift.',
            'boom_lengths': booms, 'radii': radii,
            'zones': [{'name': 'rear', 'from_deg': 135, 'to_deg': 225, 'table': rear},
                      {'name': '360', 'from_deg': 0, 'to_deg': 360, 'table': allround}],
        }],
    }
