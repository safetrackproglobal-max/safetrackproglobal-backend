"""DXF in and out for lift plans (2026-12-25). No third-party library: ASCII DXF only (R12 to current ASCII files).

read_dxf(text, units=None) -> {'shapes': [...], 'units', 'scale_to_m', 'counts', 'skipped'}
  LINE, LWPOLYLINE, POLYLINE/VERTEX, CIRCLE, ARC (as polyline), TEXT/MTEXT (as notes) from the ENTITIES section.
  Units from $INSUNITS (1 in, 2 ft, 4 mm, 5 cm, 6 m) unless given. Closed polylines become outline obstacles
  (`type: obstacle` with points, height unknown) on layer names that look like buildings/structures, otherwise
  `type: cad` lines (drawn as a reference underlay). Coordinates: DXF y up -> plan y down.
write_dxf(shapes, result=None, title='') -> ASCII DXF R12 text in metres with layers CRANE, LOAD, OBSTACLE, EXCLUSION,
  POWERLINE, UNDERGROUND, RADIUS, SLEW, NOTE, CAD.
"""
import math

UNITS = {1: ('in', 0.0254), 2: ('ft', 0.3048), 4: ('mm', 0.001), 5: ('cm', 0.01), 6: ('m', 1.0), 0: ('unitless', 1.0)}
OBSTACLE_LAYER_WORDS = ('build', 'struct', 'wall', 'bldg', 'obst', 'tank', 'plant', 'equip', 'house', 'shed', 'tower', 'footprint')
MAX_SHAPES = 4000


def _pairs(text):
    lines = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
    for i in range(0, len(lines) - 1, 2):
        code = lines[i].strip()
        if not code.lstrip('-').isdigit():
            continue
        yield int(code), lines[i + 1].strip()


def _f(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def read_dxf(text, units=None):
    if not isinstance(text, str) or 'SECTION' not in text[:20000].upper() and 'ENTITIES' not in text.upper():
        raise ValueError('This does not look like an ASCII DXF file.')
    pairs = list(_pairs(text))
    insunits = None
    for i, (c, v) in enumerate(pairs):
        if c == 9 and v == '$INSUNITS' and i + 1 < len(pairs):
            insunits = int(_f(pairs[i + 1][1], 0))
            break
    uname, k = UNITS.get(units if units is not None else (insunits or 0), ('unitless', 1.0))
    if units is None and insunits in (None, 0):
        uname, k = 'unitless (taken as metres)', 1.0
    # entities section
    start = next((i for i, (c, v) in enumerate(pairs) if c == 2 and v.upper() == 'ENTITIES'), None)
    if start is None:
        raise ValueError('No ENTITIES section in the DXF.')
    ents, cur = [], None
    for c, v in pairs[start + 1:]:
        if c == 0:
            if cur:
                ents.append(cur)
            if v in ('ENDSEC', 'EOF'):
                cur = None
                break
            cur = {'type': v, 'g': []}
        elif cur is not None:
            cur['g'].append((c, v))
    shapes, counts, skipped = [], {}, 0
    P = lambda x, y: [round(_f(x) * k, 3), round(-_f(y) * k, 3)]      # DXF y up -> plan y down
    poly = None

    def add_outline(pts, layer, closed):
        if len(pts) < 2:
            return
        is_obs = closed and len(pts) >= 3 and any(w in (layer or '').lower() for w in OBSTACLE_LAYER_WORDS)
        if is_obs:
            shapes.append({'type': 'obstacle', 'label': (layer or 'CAD outline')[:60], 'points': pts[:400], 'height_m': None, 'source': 'dxf'})
        else:
            shapes.append({'type': 'cad', 'layer': (layer or '0')[:40], 'points': pts[:2000], 'closed': bool(closed)})
    for e in ents:
        g = e['g']
        layer = next((v for c, v in g if c == 8), '0')
        t = e['type']
        counts[t] = counts.get(t, 0) + 1
        if len(shapes) >= MAX_SHAPES:
            skipped += 1
            continue
        if t == 'LINE':
            d = dict((c, v) for c, v in g)
            add_outline([P(d.get(10), d.get(20)), P(d.get(11), d.get(21))], layer, False)
        elif t == 'LWPOLYLINE':
            xs = [v for c, v in g if c == 10]
            ys = [v for c, v in g if c == 20]
            flags = int(_f(next((v for c, v in g if c == 70), 0)))
            add_outline([P(x, y) for x, y in zip(xs, ys)], layer, bool(flags & 1))
        elif t == 'POLYLINE':
            flags = int(_f(next((v for c, v in g if c == 70), 0)))
            poly = {'layer': layer, 'closed': bool(flags & 1), 'pts': []}
        elif t == 'VERTEX' and poly is not None:
            d = dict((c, v) for c, v in g)
            poly['pts'].append(P(d.get(10), d.get(20)))
        elif t == 'SEQEND' and poly is not None:
            add_outline(poly['pts'], poly['layer'], poly['closed'])
            poly = None
        elif t in ('CIRCLE', 'ARC'):
            d = dict((c, v) for c, v in g)
            cx, cy, r = _f(d.get(10)), _f(d.get(20)), _f(d.get(40))
            a0, a1 = (0.0, 360.0) if t == 'CIRCLE' else (_f(d.get(50)), _f(d.get(51)))
            if a1 <= a0:
                a1 += 360
            n = max(8, int((a1 - a0) / 10))
            pts = [P(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]
            add_outline(pts, layer, t == 'CIRCLE')
        elif t in ('TEXT', 'MTEXT'):
            d = dict((c, v) for c, v in g)
            txt = (d.get(1) or '').replace('\\P', ' ')[:120]
            if txt:
                shapes.append({'type': 'cad_text', 'layer': layer[:40], 'x': P(d.get(10), d.get(20))[0], 'y': P(d.get(10), d.get(20))[1], 'text': txt})
        else:
            skipped += 1
    return {'shapes': shapes, 'units': uname, 'scale_to_m': k, 'counts': counts, 'skipped': skipped}


# ---------------------------------------------------------------- export
def _g(code, val):
    return f'{code}\n{val}\n'


def _line(layer, a, b):
    return _g(0, 'LINE') + _g(8, layer) + _g(10, f'{a[0]:.3f}') + _g(20, f'{-a[1]:.3f}') + _g(30, '0.0') + _g(11, f'{b[0]:.3f}') + _g(21, f'{-b[1]:.3f}') + _g(31, '0.0')


def _pline(layer, pts, closed):
    s = _g(0, 'POLYLINE') + _g(8, layer) + _g(66, 1) + _g(70, 1 if closed else 0)
    for x, y in pts:
        s += _g(0, 'VERTEX') + _g(8, layer) + _g(10, f'{x:.3f}') + _g(20, f'{-y:.3f}') + _g(30, '0.0')
    return s + _g(0, 'SEQEND') + _g(8, layer)


def _circle(layer, c, r):
    return _g(0, 'CIRCLE') + _g(8, layer) + _g(10, f'{c[0]:.3f}') + _g(20, f'{-c[1]:.3f}') + _g(30, '0.0') + _g(40, f'{r:.3f}')


def _text(layer, p, h, txt):
    txt = ''.join(ch for ch in str(txt) if 32 <= ord(ch) < 127)[:200]
    return _g(0, 'TEXT') + _g(8, layer) + _g(10, f'{p[0]:.3f}') + _g(20, f'{-p[1]:.3f}') + _g(30, '0.0') + _g(40, f'{h:.2f}') + _g(1, txt)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def write_dxf(shapes, result=None, title=''):
    layers = {'CRANE': 1, 'LOAD': 3, 'OBSTACLE': 6, 'EXCLUSION': 2, 'POWERLINE': 1, 'UNDERGROUND': 30, 'RADIUS': 5, 'SLEW': 4, 'NOTE': 7, 'CAD': 8}
    out = _g(0, 'SECTION') + _g(2, 'HEADER') + _g(9, '$ACADVER') + _g(1, 'AC1009') + _g(9, '$INSUNITS') + _g(70, 6) + _g(0, 'ENDSEC')
    out += _g(0, 'SECTION') + _g(2, 'TABLES') + _g(0, 'TABLE') + _g(2, 'LAYER') + _g(70, len(layers))
    for name, col in layers.items():
        out += _g(0, 'LAYER') + _g(2, name) + _g(70, 0) + _g(62, col) + _g(6, 'CONTINUOUS')
    out += _g(0, 'ENDTAB') + _g(0, 'ENDSEC') + _g(0, 'SECTION') + _g(2, 'ENTITIES')
    crane = None
    for s in shapes or []:
        t = s.get('type')
        x, y = _num(s.get('x')), _num(s.get('y'))
        if t == 'crane' and x is not None and y is not None:
            crane = crane or (x, y)
            out += _circle('CRANE', (x, y), 1.0) + _text('CRANE', (x + 1.2, y - 1.2), 0.8, s.get('label') or 'Crane')
            if _num(s.get('radius_m')):
                out += _circle('RADIUS', (x, y), _num(s['radius_m']))
        elif t in ('pick', 'setdown') and x is not None and y is not None:
            out += _circle('LOAD', (x, y), 0.6) + _text('LOAD', (x + 0.8, y - 0.8), 0.7, 'Pick' if t == 'pick' else 'Set-down')
        elif t in ('obstacle', 'exclusion', 'underground'):
            lay = {'obstacle': 'OBSTACLE', 'exclusion': 'EXCLUSION', 'underground': 'UNDERGROUND'}[t]
            pts = [(_num(p[0]), _num(p[1])) if isinstance(p, (list, tuple)) else (_num(p.get('x')), _num(p.get('y'))) for p in (s.get('points') or [])]
            pts = [p for p in pts if None not in p]
            if len(pts) < 3 and x is not None and y is not None and _num(s.get('w')) and _num(s.get('h')):
                w, h = _num(s['w']), _num(s['h'])
                pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
            if len(pts) >= 3:
                out += _pline(lay, pts, True)
                hm = _num(s.get('height_m')) or _num(s.get('depth_m'))
                lab = (s.get('label') or t.title()) + (f' {hm:g} m' if hm else '')
                out += _text(lay, (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)), 0.7, lab)
        elif t == 'powerline':
            pts = [(_num(p.get('x')), _num(p.get('y'))) if isinstance(p, dict) else (_num(p[0]), _num(p[1])) for p in (s.get('points') or [])]
            pts = [p for p in pts if None not in p]
            if len(pts) >= 2:
                out += _pline('POWERLINE', pts, False) + _text('POWERLINE', pts[0], 0.7, s.get('label') or 'Power line')
        elif t in ('note', 'measure', 'cad_text') and x is not None and y is not None:
            out += _text('NOTE', (x, y), 0.7, s.get('text') or s.get('label') or '')
        elif t == 'cad':
            pts = [(_num(p[0]), _num(p[1])) if isinstance(p, (list, tuple)) else (_num(p.get('x')), _num(p.get('y'))) for p in (s.get('points') or []) if isinstance(p, (list, tuple, dict))]
            pts = [q for q in pts if None not in q]
            if len(pts) >= 2:
                out += _pline('CAD', pts, bool(s.get('closed')))
    slew = (result or {}).get('lift_path') or {}
    frames = [f for f in (slew.get('frames') or []) if _num(f.get('x')) is not None and _num(f.get('y')) is not None]
    if len(frames) >= 2:
        out += _pline('SLEW', [(_num(f['x']), _num(f['y'])) for f in frames], False)
    if title and crane:
        out += _text('NOTE', (crane[0], crane[1] + 4), 1.0, title)
    out += _g(0, 'ENDSEC') + _g(0, 'EOF')
    return out
