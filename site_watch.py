"""Live site watch for projects: which danger, for which work, against which limit, and what to do (pure Python, no database).

The caller supplies the weather (WeatherAPI forecast), flood outlook, satellite fires, ground alerts and the open permits and
lift plans of a site. evaluate() says which alerts should be open now. Every limit carries its source. Nothing here stops
work: the texts suggest it and a person on site decides.

Honest limits of the data: the weather is a service checked every 15 minutes, wind is for 10 m above the ground, fires are seen
by satellites a few times a day, ground movement every 6-12 days. Nothing here can see gas in a confined space: only the
gas tests that people record.
"""
import math
from datetime import datetime, timedelta

import weather_safety as ws

AHEAD_H = 3                     # warn this many hours ahead
STOP_MIN = 60                   # a danger that starts within this time is "now"
PRE_SHIFT_MIN = 60
CLEAR_MIN = 29                  # gone for two checks (or 30 minutes after thunder) before "all clear"
STALE_MIN = 90                  # weather older than this is not used
HEAT_EXTREME_C = 46.1           # 115 F, top band of the OSHA heat guidance

KINDS = {'station': 'Station or depot', 'plant': 'Plant or factory', 'pipeline': 'Pipeline section', 'road': 'Road or rail section', 'building': 'Building', 'tank_farm': 'Tank farm', 'camp': 'Camp or office',
         'quarry': 'Quarry or mine', 'marine': 'Port or marine', 'other': 'Other'}
WORKS = {'lifting': 'Lifting', 'work_at_height': 'Work at height', 'scaffolding': 'Scaffolding', 'confined_space': 'Confined space', 'hot_work': 'Hot work', 'excavation': 'Excavation', 'electrical': 'Electrical work',
         'line_breaking': 'Line breaking', 'isolation': 'Isolation', 'radiography': 'Radiography', 'diving': 'Diving', 'general': 'All outdoor work'}

# key: label, unit, start value, lowest and highest own value, where the start value comes from, who it is for
LIMITS = {
    'wind_lifting': ('Wind for lifting', 'm/s', 9.8, 3, 25, 'Cautious start value: many crane charts allow 9.8 m/s. The chart of your crane always wins.', ('lifting',)),
    'wind_height': ('Wind for work at height and scaffolds', 'm/s', 12.5, 3, 25, 'Cautious start value: most outdoor lifting platforms are rated for 12.5 m/s.', ('work_at_height', 'scaffolding')),
    'wind_all': ('Wind for all outdoor work', 'm/s', 20, 5, 35, 'Cautious start value: gusts of 20 m/s break branches and move loose sheets.', tuple(WORKS)),
    'heat': ('Heat, feels like', '°C', 39.4, 27, 50, 'High band of the OSHA heat guidance (feels like 103 °F).', tuple(k for k in WORKS if k != 'confined_space')),
    'heat_confined': ('Heat for confined spaces, feels like outside', '°C', 32.8, 24, 45, 'Moderate band of the OSHA heat guidance (feels like 91 °F). It is hotter inside.', ('confined_space',)),
    'rain': ('Rain for excavations and scaffolds', 'mm in an hour', 7.6, 0.5, 50, 'Heavy rain in weather reports: 7.6 mm in an hour.', ('excavation', 'scaffolding', 'work_at_height')),
    'rain_low': ('Rain for confined spaces and electrical work', 'mm in an hour', 2.5, 0.2, 50, 'Moderate rain in weather reports: 2.5 mm in an hour.', ('confined_space', 'electrical')),
    'flood_mm': ('Rain in 24 hours that can flood the site', 'mm', 50, 5, 500, 'Start value of the flood planning. Use the level at which your site has flooded before.', tuple(WORKS)),
    'fire_km': ('Distance to a fire', 'km', 5, 1, 30, 'Cautious start value. Use more where smoke or grass fire travels fast.', tuple(WORKS))}

# Rules with a number that a country names for all sites. Most countries name none and refer to the maker's limit.
LOCAL_WIND = {'japan': {'keys': ('wind_lifting', 'wind_height'), 'mean': 10.0, 'text': 'Japan: work stops in strong wind, an average of 10 m/s over 10 minutes'}}
LOCAL_NOTES = {'united states of america': 'OSHA gives no single wind speed for all cranes: the maker\'s limit applies. Scaffold work in high wind needs a decision of a competent person (29 CFR 1926.451(f)(12)).'}

WHY = {'wind': {'lifting': 'loads swing and the crane can tip', 'work_at_height': 'people can be blown off balance', 'scaffolding': 'boards and sheeting can lift', '': 'loose sheets and fences can fly'},
       'thunder': {'lifting': 'the boom attracts lightning', 'work_at_height': 'high places are struck first', 'scaffolding': 'steel scaffolds are struck first', 'confined_space': 'storm water can enter and rescue is slower',
                   'hot_work': 'lightning can light vapours', 'line_breaking': 'lightning can light vapours', 'diving': 'the boat and the diver are at risk', '': 'lightning can strike before the rain comes'},
       'heat': {'confined_space': 'it is hotter inside and air moves less', 'hot_work': 'protective clothing traps heat', '': 'heat stroke can kill'},
       'rain': {'confined_space': 'water can enter fast', 'excavation': 'trench walls can collapse', 'electrical': 'water and live parts can kill', 'scaffolding': 'boards get slippery', '': 'surfaces get slippery'},
       'fog': {'lifting': 'the operator cannot see the load or the signals'},
       'flood': {'confined_space': 'water can fill the space', 'excavation': 'water can fill the trench and the walls can collapse', 'diving': 'currents get stronger', '': 'access roads and low ground can flood'},
       'fire': {'confined_space': 'smoke can enter and rescue is slower', 'hot_work': 'your fire team may be needed elsewhere', '': 'smoke and flames can reach the site'},
       'ground': {'excavation': 'the ground may give way', 'lifting': 'the crane needs firm ground', '': 'the ground may give way'},
       'midday': {'': 'the law stops outdoor work in the sun at this time'}}
TODO = {'wind': ['Measure the wind on site, at the height of the work', 'Put loads down and lower or secure the boom as the maker says', 'Bring people down from platforms, roofs and scaffolds', 'Tie down sheets, panels and fences'],
        'thunder': ['Bring people into a building or a closed vehicle', 'Keep away from cranes, scaffolds, masts and open ground', 'Get people out of tanks, drains and pits', 'Stop refuelling and gas venting'],
        'heat': ['Water for everyone, a cup every 15-20 minutes', 'Longer breaks in the shade, heavy work in the cool hours', 'Work in pairs and watch for confusion or no sweating', 'Shorter entries into confined spaces'],
        'rain': ['Get people out of trenches, tanks and drains', 'Check trench walls and pumps', 'Cover or switch off electrical equipment', 'Slow down vehicles'],
        'fog': ['Stop lifts where the operator cannot see the load', 'Lights on, vehicles at walking speed', 'Use a second signaller with a radio'],
        'flood': ['Get people and machines out of low ground, trenches and tanks', 'Check pumps, drains and the way out', 'Move chemicals and electrical equipment higher', 'Agree who watches the water'],
        'fire': ['Send someone to look, or call the fire service', 'Get people out of confined spaces until it is clear', 'Check the wind direction, the way out and the meeting point', 'Stop hot work and close gas and fuel valves if it comes closer'],
        'ground': ['Keep people and machines away from the area', 'Ask a geotechnical engineer to check before work goes on'],
        'midday': ['Move people out of the sun for these hours', 'Plan the heavy work before or after'],
        'gas': ['Nobody enters before a passing test', 'Test at the top, middle and bottom, and record it in the gas log', 'Keep testing while people are inside'],
        'permit': ['Check that everyone has left and the place is safe', 'Close the permit, or issue a new one if the work goes on'],
        'plan': ['Do not start, or stop, until the permit is approved', 'Make the permit, or link the one you have to the activity', 'If the work is not going on today, change its dates or block it in the project'],
        'crew': ['Open the crew of the permit and see who is not in order', 'These people wait until their induction, certificate or company approval is right', 'Name another person if the work must go on'],
        'camera': ['Look at the place and make it safe now', 'Give the fix to one person, with a date', 'Take a photo after the fix to close it'],
        'data': ['Watch the weather yourself and measure the wind on site', 'Do not count on alerts from here until the data is back']}
RESTART = {'wind': ['Wind measured on site is under the limit', 'Cranes, scaffolds and loose materials checked for damage', 'Permits checked and people told'],
           'thunder': ['30 minutes without thunder', 'Cranes, scaffolds and electrical equipment checked', 'People told'],
           'heat': ['People have rested and had water', 'Someone looks after new workers and those who felt ill'],
           'rain': ['A competent person inspected trenches and scaffolds', 'Water pumped out of low places', 'Gas test repeated before entry', 'Electrical equipment dry and checked'],
           'fog': ['Operator and signaller see the load all the way'],
           'flood': ['Water is out and access is safe', 'Trenches, scaffolds and electrical equipment inspected', 'Gas test repeated before entry'],
           'fire': ['Someone has looked and it is out or far away', 'Air on site is clear', 'Gas test repeated before entry'],
           'ground': ['Written release by a competent person'], 'midday': ['The banned hours are over'], 'gas': ['A passing test is recorded'], 'permit': ['The permit is closed or renewed'], 'crew': [], 'camera': [], 'plan': [], 'data': []}
NAMES = {'wind': 'High wind', 'thunder': 'Thunderstorm', 'heat': 'High heat', 'rain': 'Heavy rain', 'fog': 'Fog', 'flood': 'Flood risk', 'fire': 'Fire nearby', 'ground': 'Ground movement', 'midday': 'Midday work ban',
         'gas': 'Gas test', 'permit': 'Permit out of date', 'crew': 'Crew not in order', 'camera': 'Danger on a photo', 'plan': 'Planned work without a permit', 'data': 'No weather data'}
APPLIES = {'wind': tuple(WORKS), 'thunder': tuple(WORKS), 'heat': tuple(WORKS), 'midday': tuple(WORKS), 'rain': ('excavation', 'scaffolding', 'work_at_height', 'confined_space', 'electrical'), 'fog': ('lifting',), 'flood': tuple(WORKS),
           'fire': tuple(WORKS), 'ground': ('excavation', 'lifting', 'confined_space', 'scaffolding', 'general')}
URGENT = ('flood', 'fire', 'ground')             # told at any hour
WEATHER = ('wind', 'thunder', 'heat', 'rain', 'fog')
SEVERE_FLOOD = ('excavation', 'confined_space', 'diving')


class SiteError(ValueError):
    pass


# ---------------------------------------------------------------------------------------------- geometry
def _km(lat1, lon1, lat2, lon2):
    p, a = math.pi / 180, 0
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 12742 * math.asin(min(1, math.sqrt(a)))


def clean_geometry(g):
    """A GeoJSON point, line or area. Returns (geometry, shape)."""
    g = g if isinstance(g, dict) else {}
    t, c = g.get('type'), g.get('coordinates')

    def pt(x):
        try:
            lon, lat = float(x[0]), float(x[1])
        except (TypeError, ValueError, IndexError, KeyError):
            raise SiteError('Mark the site on the map.')
        if not (-180 <= lon <= 180 and -85 <= lat <= 85):
            raise SiteError('This position is outside the map.')
        return [round(lon, 6), round(lat, 6)]
    if t == 'Point':
        return {'type': 'Point', 'coordinates': pt(c)}, 'point'
    if t == 'LineString':
        if not isinstance(c, list) or not 2 <= len(c) <= 500:
            raise SiteError('A route needs 2 to 500 points.')
        line = [pt(x) for x in c]
        if route_km(line) > 500:
            raise SiteError('A route can be up to 500 km. Split it into sections.')
        return {'type': 'LineString', 'coordinates': line}, 'route'
    if t == 'Polygon':
        ring = c[0] if isinstance(c, list) and c and isinstance(c[0], list) else []
        if not 3 <= len(ring) <= 500:
            raise SiteError('An area needs 3 to 500 points.')
        ring = [pt(x) for x in ring]
        if ring[0] != ring[-1]:
            ring.append(ring[0])
        if len({tuple(x) for x in ring}) < 3:
            raise SiteError('An area needs at least 3 different points.')
        lo, la = [x[0] for x in ring], [x[1] for x in ring]
        if _km(min(la), min(lo), max(la), max(lo)) > 60:
            raise SiteError('This area is too large for one site. Split it.')
        return {'type': 'Polygon', 'coordinates': [ring]}, 'area'
    raise SiteError('Mark the site on the map.')


def points(g):
    c = g['coordinates']
    return [c] if g['type'] == 'Point' else c if g['type'] == 'LineString' else c[0]


def route_km(line):
    return sum(_km(a[1], a[0], b[1], b[0]) for a, b in zip(line, line[1:]))


def centre(g):
    pts = points(g)
    if g['type'] == 'LineString':
        half, line = route_km(pts) / 2, pts
        for a, b in zip(line, line[1:]):
            d = _km(a[1], a[0], b[1], b[0])
            if d >= half and d > 0:
                f = half / d
                return round(a[1] + (b[1] - a[1]) * f, 6), round(a[0] + (b[0] - a[0]) * f, 6)
            half -= d
        return pts[-1][1], pts[-1][0]
    lo, la = [x[0] for x in pts], [x[1] for x in pts]
    return round((min(la) + max(la)) / 2, 6), round((min(lo) + max(lo)) / 2, 6)


def weather_points(g):
    """Where the weather is asked for: the centre, or up to 5 places along a long route."""
    if g['type'] != 'LineString':
        return [centre(g)]
    line = points(g)
    total = route_km(line)
    n = min(5, 1 + int(total // 15))
    if n == 1:
        return [centre(g)]
    out, want, gone = [], [total * i / (n - 1) for i in range(n)], 0.0
    for a, b in zip(line, line[1:]):
        d = _km(a[1], a[0], b[1], b[0])
        while want and gone + d >= want[0] - 1e-9:
            f = (want.pop(0) - gone) / d if d else 0
            out.append((round(a[1] + (b[1] - a[1]) * f, 5), round(a[0] + (b[0] - a[0]) * f, 5)))
        gone += d
    return out or [centre(g)]


def nearest(g, lat, lon):
    """(km, direction) of a position seen from the nearest edge, line or point of the site; 0 km inside an area (flat projection, fine at this scale)."""
    k, pts = math.cos(lat * math.pi / 180), points(g)
    xy = [((x[0] - lon) * 111.32 * k, (x[1] - lat) * 110.57) for x in pts]
    if len(xy) == 1:
        return math.hypot(*xy[0]), _side(*xy[0])
    if g['type'] == 'Polygon':
        inside = False
        for (x1, y1), (x2, y2) in zip(xy, xy[1:]):
            if (y1 > 0) != (y2 > 0) and 0 < (x2 - x1) * (0 - y1) / (y2 - y1) + x1:
                inside = not inside
        if inside:
            return 0.0, ''
    best = (float('inf'), 0, 0)
    for (ax, ay), (bx, by) in zip(xy, xy[1:]):
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, -(ax * dx + ay * dy) / ((dx * dx + dy * dy) or 1e-12)))
        x, y = ax + t * dx, ay + t * dy
        best = min(best, (math.hypot(x, y), x, y))
    return best[0], _side(best[1], best[2])


def distance_km(g, lat, lon):
    return nearest(g, lat, lon)[0]


def _side(x, y):
    """x, y: km east and north from the position to the site. The answer is the side of the site on which the position lies."""
    a = math.degrees(math.atan2(-x, -y)) % 360
    return ('north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west')[int((a + 22.5) // 45) % 8]


def box(g, km):
    """(west, south, east, north) around the site with a margin."""
    pts = points(g)
    lo, la = [x[0] for x in pts], [x[1] for x in pts]
    dy = km / 110.57
    dx = km / (111.32 * max(0.05, math.cos(max(abs(min(la)), abs(max(la))) * math.pi / 180)))
    return max(-180, min(lo) - dx), max(-90, min(la) - dy), min(180, max(lo) + dx), min(90, max(la) + dy)


# ---------------------------------------------------------------------------------------------- working hours
def _hm(v):
    h, m = str(v).split(':')[:2]
    return int(h) * 60 + int(m)


def clean_time(v):
    try:
        m = _hm(v)
    except (ValueError, TypeError):
        raise SiteError('Give the hours like 07:00.')
    if not 0 <= m < 1440:
        raise SiteError('Give the hours like 07:00.')
    return f'{m // 60:02d}:{m % 60:02d}'


def shift(now_local, h_from, h_to, days, always=False):
    """('on' | 'before' | 'off', start, end) in site time: the running shift, else the next one. Hours past midnight belong to the day they start."""
    if always:
        d = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
        return 'on', d, d + timedelta(days=1)
    a, b = _hm(h_from), _hm(h_to)
    length = (b - a) % 1440 or 1440
    day0 = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    for off in range(-1, 9):
        d = day0 + timedelta(days=off)
        if str(d.weekday()) not in (days or '01234'):
            continue
        s = d + timedelta(minutes=a)
        e = s + timedelta(minutes=length)
        if e <= now_local:
            continue
        return ('on' if s <= now_local else 'before' if s - now_local <= timedelta(minutes=PRE_SHIFT_MIN) else 'off'), s, e
    return 'off', None, None


# ---------------------------------------------------------------------------------------------- weather
def _hour(h, ts):
    f = ws._f
    wind = f(h.get('wind_kph'))
    vis = f(h.get('vis_km'))
    return {'ts': ts, 'local': str(h.get('time') or '')[:16], 'temp': f(h.get('temp_c')), 'feels': ws.heat_index_c(h.get('temp_c'), h.get('humidity')), 'wind': round(wind / 3.6, 1) if wind is not None else None, 'gust': ws._gust_ms(h),
            'rain': f(h.get('precip_mm')), 'vis': vis, 'thunder': 'thunder' in ws._cond(h), 'chance': f(h.get('chance_of_rain')), 'sky': (h.get('condition') or {}).get('text') or ''}


def read_weather(raw):
    """WeatherAPI forecast -> {tz, country, at, now, hours}, or None when it cannot be used."""
    raw = raw if isinstance(raw, dict) else {}
    cur, loc = raw.get('current') or {}, raw.get('location') or {}
    at = ws._f(cur.get('last_updated_epoch'))
    if not cur or not at or ws._f(cur.get('wind_kph')) is None:
        return None
    hours = [_hour(h, int(h['time_epoch'])) for d in (raw.get('forecast') or {}).get('forecastday') or [] for h in d.get('hour') or [] if ws._f(h.get('time_epoch'))]
    if not hours:
        return None
    return {'tz': loc.get('tz_id'), 'country': loc.get('country') or '', 'at': int(at), 'now': _hour(cur, int(at)), 'hours': hours}


def worst(list_):
    """Several places of one route -> the worst value of each hour."""
    list_ = [w for w in list_ if w]
    if len(list_) < 2:
        return list_[0] if list_ else None

    def join(rows):
        out = dict(rows[0])
        for k, f in (('feels', max), ('temp', max), ('wind', max), ('gust', max), ('rain', max), ('chance', max), ('vis', min)):
            v = [r[k] for r in rows if r[k] is not None]
            out[k] = f(v) if v else None
        out['thunder'] = any(r['thunder'] for r in rows)
        return out
    by = {}
    for w in list_:
        for h in w['hours']:
            by.setdefault(h['ts'], []).append(h)
    return {**list_[0], 'at': min(w['at'] for w in list_), 'now': join([w['now'] for w in list_]), 'hours': [join(by[k]) for k in sorted(by)]}


# ---------------------------------------------------------------------------------------------- limits
def clean_limits(d):
    """{key: own value}. Missing or empty = automatic."""
    out = {}
    for k, v in (d if isinstance(d, dict) else {}).items():
        if k not in LIMITS or v in (None, ''):
            continue
        label, unit, _s, lo, hi = LIMITS[k][:5]
        x = ws._f(v)
        if x is None or isinstance(v, bool) or not lo <= x <= hi:
            raise SiteError(f'{label}: give a value from {lo:g} to {hi:g} {unit}, or leave it on automatic.')
        out[k] = round(x, 1)
    return out


def limit(key, own=None, crane=None, country=''):
    """{'value', 'source', 'mean', 'mean_source'}: the lowest of the crane's own limit, your own limit, and what the country names."""
    own = (own or {}).get(key)
    crane = ws._f(crane) if key == 'wind_lifting' else None
    out = {'mean': None, 'mean_source': None}
    if crane is not None and crane > 0 and (own is None or crane <= own):
        out.update(value=round(crane, 1), source='the limit of this crane in the lift plan')
    elif own is not None:
        out.update(value=own, source='your own limit')
    else:
        out.update(value=LIMITS[key][2], source='automatic limit')
    law = LOCAL_WIND.get((country or '').strip().lower())
    if law and key in law['keys']:
        out.update(mean=law['mean'], mean_source=law['text'])
    return out


def limit_table(own, country):
    law, note = LOCAL_WIND.get((country or '').strip().lower()), LOCAL_NOTES.get((country or '').strip().lower())
    out = []
    for k, (label, unit, start, lo, hi, why, _w) in LIMITS.items():
        mine = (own or {}).get(k)
        looser = mine is not None and (mine < start if k == 'fire_km' else mine > start)
        out.append({'key': k, 'label': label, 'unit': unit, 'auto': start, 'own': mine, 'min': lo, 'max': hi, 'used': mine if mine is not None else start, 'why': why, 'looser': looser,
                    'law': law['text'] if law and k in law['keys'] else note if k == 'wind_lifting' else None})
    return out


def _wind_key(t):
    return 'wind_lifting' if t == 'lifting' else 'wind_height' if t in ('work_at_height', 'scaffolding') else 'wind_all'


# ---------------------------------------------------------------------------------------------- evaluation
def _clock(ts, tz):
    return datetime.fromtimestamp(ts, tz).strftime('%H:%M')


def _n(v):
    return f'{round(v, 1):g}'


def evaluate(wx, works, now, tz, until=None, own=None, flood=None, fires=None, ground=None, urgent_only=False, no_weather_since=None, measured=None, findings=None, unpermitted=None):
    """now: UTC timestamp. works: [{'kind': 'permit'|'lift'|None, 'ref_id', 'name', 'type', 'start', 'end' (timestamps or None), 'crane', 'running', 'gas', 'over'}].
    fires: [{'km', 'dir', 'ts'}] or None when not checked. ground: [{'id', 'title', 'red'}] or None. flood: {'level', 'reasons', 'mm24'} or None.
    measured: {'gust', 'wind', 'ts', 'height'} read on site and still fresh, or None. The higher of measured and reported wind counts. findings: [{'id', 'title', 'count'}] critical problems on photos of this site, or None.
    unpermitted: planned work of this shift that needs a permit and has no approved one, [{'id', 'title', 'need', 'text', 'percent'}], or None when that is not checked.
    Returns (alerts, families that were checked)."""
    until = until or now + AHEAD_H * 3600
    out, seen = [], set()
    country = (wx or {}).get('country') or ''

    def active(w, a, b):
        return (w.get('start') is None or w['start'] < b) and (w.get('end') is None or w['end'] > a or w.get('running'))

    def push(key, fam, start, text, hit, value=None, lim=None, source=None, level=None, title=None):
        soon = start is None or start - now <= STOP_MIN * 60
        lv = level or ('stop' if soon else 'warn')
        when = 'now' if start is None or start <= now else f'from {_clock(start, tz)}'
        uniq, ref = [], set()
        for w, why in hit:
            k = (w.get('kind'), w.get('ref_id'), w['type'] if not w.get('kind') else '')
            if k not in ref:
                ref.add(k)
                uniq.append({'kind': w.get('kind'), 'ref_id': w.get('ref_id'), 'name': w['name'], 'type': w['type'], 'why': why})
        uniq.sort(key=lambda x: x['kind'] is None)
        todo = list(TODO.get(fam, []))
        types_ = {x['type'] for x in uniq}
        if fam in ('wind', 'thunder', 'rain', 'flood', 'fire') and not types_ & {'lifting'}:
            todo = [t for t in todo if 'boom' not in t]
        out.append({'key': key, 'family': fam, 'level': lv, 'title': (title or f'{NAMES[fam]} {when}')[:200], 'text': text, 'works': uniq, 'todo': todo, 'restart': RESTART.get(fam, []), 'starts': int(start) if start else int(now),
                    'value': value, 'limit': lim, 'source': source, 'urgent': fam in URGENT})

    if (wx or measured) and not urgent_only:
        seen |= set(WEATHER) | {'midday', 'data'} if wx else set()
        none = dict.fromkeys(('gust', 'wind', 'feels', 'rain', 'vis', 'thunder'))
        mine = [{**none, 'gust': measured['gust'] if measured['gust'] is not None else measured['wind'], 'wind': measured['wind'], 'ts': int(now), 'end': int(now) + 60, 'seen': True, 'here': True}] if measured else []
        wx = wx or {'now': none, 'hours': [], 'country': ''}
        rows = [{**wx['now'], 'ts': int(now), 'end': int(now) + 60, 'seen': True}] + [{**h, 'end': h['ts'] + 3600} for h in wx['hours'] if h['ts'] + 3600 > now and h['ts'] < until]
        rows[1:] = mine + [{**h, 'ts': max(h['ts'], int(now))} for h in rows[1:]]
        read = f'{_n(max(x for x in (measured["gust"], measured["wind"]) if x is not None))} m/s measured on site at {_clock(measured["ts"], tz)}' + (f', {_n(measured["height"])} m above the ground' if measured.get('height') else '') if measured else ''

        def scan(test):
            """[(work, hour, value, limit)] for every hour in which a work is over its limit."""
            r = []
            for w in works:
                for h in rows:
                    if active(w, h['ts'], h['end']):
                        x = test(w, h)
                        if x:
                            r.append((w, h, *x))
            return r

        # wind
        def wind(w, h):
            lim = limit(_wind_key(w['type']), own, w.get('crane'), country)
            if h['gust'] is not None and h['gust'] >= lim['value']:
                return h['gust'], lim['value'], lim['source'], 'gusts'
            if lim['mean'] and h['wind'] is not None and h['wind'] >= lim['mean']:
                return h['wind'], lim['mean'], lim['mean_source'], 'steady wind'
            return None
        hit = scan(wind)
        if hit:
            first, peak = min(x[1]['ts'] for x in hit), max(hit, key=lambda x: x[2])
            low, by = min(hit, key=lambda x: x[3]), {}
            for w, _h, _v, li, src, _k in hit:
                by.setdefault((w.get('kind'), w.get('ref_id'), w['type']), (w, f'limit {_n(li)} m/s, {src}; {WHY["wind"].get(w["type"], WHY["wind"][""])}'))
            word = 'Gusts' if peak[5] == 'gusts' else 'Steady wind'
            tell = f'{word} of {_n(peak[2])} m/s ({round(peak[2] * 3.6)} km/h) ' + (f'measured on site at {_clock(measured["ts"], tz)}' + (f', {_n(measured["height"])} m above the ground.' if measured.get('height') else '.') if peak[1].get('here') else 'now, says the weather service.' if peak[1].get('seen') else f'expected around {_clock(peak[1]["ts"], tz)}.')
            push('wind', 'wind', first, tell + (' Higher up it is stronger.' if peak[1].get('here') else ' This is for 10 m above the ground; higher up it is stronger.' + (f' The last reading was {read}.' if read else '')), list(by.values()), peak[2], low[3], low[4])

        # thunder
        hit = scan(lambda w, h: (1,) if h['thunder'] else None)
        if hit:
            first = min(x[1]['ts'] for x in hit)
            push('thunder', 'thunder', first, 'Thunder at the site now.' if first <= now and hit[0][1].get('seen') else f'Thunder is forecast around {_clock(first, tz)}. Go inside at the first thunder you hear, even earlier.',
                 [(w, WHY['thunder'].get(w['type'], WHY['thunder'][''])) for w, *_r in hit])

        # heat
        def heat(w, h):
            li = limit('heat_confined' if w['type'] == 'confined_space' else 'heat', own)
            return (h['feels'], li['value'], li['source']) if h['feels'] is not None and h['feels'] >= li['value'] else None
        hit = scan(heat)
        if hit:
            first, peak, low = min(x[1]['ts'] for x in hit), max(hit, key=lambda x: x[2]), min(hit, key=lambda x: x[3])
            push('heat', 'heat', first, f'It feels like {_n(peak[2])} °C ' + ('now.' if peak[1].get('seen') else f'around {_clock(peak[1]["ts"], tz)}.'),
                 [(w, WHY['heat'].get(w['type'], WHY['heat'][''])) for w, *_r in hit], peak[2], low[3], low[4], level='stop' if peak[2] >= HEAT_EXTREME_C and first - now <= 3600 else 'warn')

        # rain
        def rain(w, h):
            k = next((x for x in ('rain_low', 'rain') if w['type'] in LIMITS[x][6]), None)
            li = limit(k, own) if k else None
            return (h['rain'], li['value'], li['source']) if li and h['rain'] is not None and h['rain'] >= li['value'] else None
        hit = scan(rain)
        if hit:
            first, peak, low = min(x[1]['ts'] for x in hit), max(hit, key=lambda x: x[2]), min(hit, key=lambda x: x[3])
            push('rain', 'rain', first, f'Rain of {_n(peak[2])} mm in an hour ' + ('now.' if peak[1].get('seen') else f'expected around {_clock(peak[1]["ts"], tz)}.'),
                 [(w, WHY['rain'].get(w['type'], WHY['rain'][''])) for w, *_r in hit], peak[2], low[3], low[4])

        # fog
        hit = scan(lambda w, h: (h['vis'],) if w['type'] == 'lifting' and h['vis'] is not None and h['vis'] < 1 else None)
        if hit:
            push('fog', 'fog', min(x[1]['ts'] for x in hit), f'You can see less than 1 km (about {_n(min(x[2] for x in hit))} km).', [(w, WHY['fog']['lifting']) for w, *_r in hit], level='warn')

        # legal midday ban
        law = ws.MIDDAY_RULES.get(country.strip().lower())
        if law:
            name, a, b, hrs, text = law
            day = datetime.fromtimestamp(now, tz)
            if a <= (day.month, day.day) <= b:
                s, e = (day.replace(hour=_hm(x) // 60, minute=_hm(x) % 60, second=0, microsecond=0).timestamp() for x in hrs.split('-'))
                hit = [w for w in works if active(w, max(s, now), e)] if e > now and s < until else []
                if hit:
                    push('midday', 'midday', max(s, now), text + ' Check the decision of the ministry for this year.', [(w, WHY['midday']['']) for w in hit], source=f'law of {name}')
    if no_weather_since is not None and not urgent_only:
        seen.add('data')
        push('data', 'data', None, f'No fresh weather for this site since {_clock(no_weather_since, tz)}. Wind, storm, heat and rain are NOT watched right now.' if no_weather_since else
             'The weather service has not answered for this site yet. Wind, storm, heat and rain are NOT watched right now.', [(w, '') for w in works if w.get('kind')], level='warn', title='This site is not watched: no weather data')

    if not urgent_only:
        seen |= {'gas', 'permit', 'crew'} | ({'camera'} if findings is not None else set()) | ({'plan'} if unpermitted is not None else set())
        if unpermitted:
            import site_work                                   # it reads the work types of this file, so it cannot be imported at the top
            title, text = site_work.alert_text(unpermitted)
            push('plan', 'plan', None, text, [({'kind': 'activity', 'ref_id': x['id'], 'name': x['title'], 'type': 'general'}, f'needs: {x["need"]}; {x["text"]}') for x in unpermitted], level='warn', title=title)
        for f in findings or []:
            push(f'camera:{f["id"]}', 'camera', None, f'A site photo shows: {f["title"]}{" (" + str(f["count"]) + " times)" if (f.get("count") or 1) > 1 else ""}. It is rated critical and nobody has it as a task yet.', [], level='stop', title=f'Danger on a photo: {f["title"]}')
        for w in works:
            if w.get('gas') and (w.get('running') or (w.get('start') is not None and w['start'] - now <= AHEAD_H * 3600)):
                run = bool(w.get('running'))
                push(f'gas:{w["ref_id"]}', 'gas', None, w['gas'] + ('' if run else ' The work is planned to start soon.'), [(w, 'nobody can see or smell most of these gases')], level='stop' if run else 'warn',
                     title=f'{"Gas test" if run else "Gas test needed"}: {w["name"]}')
            c = w.get('crew') or {}
            if c.get('stop') and w.get('running'):
                push(f'crew:{w["ref_id"]}', 'crew', None, f'{c["stop"]} of {c["n"]} people on this permit {"is" if c["stop"] == 1 else "are"} not cleared to work: an induction, a certificate or the approval of the company is missing or expired.',
                     [(w, 'people without valid papers may not know the dangers of this job')], level='warn', title=f'Crew not in order: {w["name"]}')
            if w.get('over'):
                push(f'permit:{w["ref_id"]}', 'permit', None, f'This permit ended at {_clock(w["end"], tz)} and is still open.', [(w, 'people may still be working without cover')], level='warn', title=f'Permit out of date: {w["name"]}')

    if flood is not None:
        seen.add('flood')
        lv = flood.get('level')
        if lv in ('medium', 'high'):
            hit = [w for w in works if lv == 'high' or w['type'] in SEVERE_FLOOD]
            if hit or lv == 'high':
                bad = any(w['type'] in SEVERE_FLOOD for w in hit)
                push('flood', 'flood', None, ' '.join(flood.get('reasons') or [])[:600] or 'Heavy rain is forecast.', [(w, WHY['flood'].get(w['type'], WHY['flood'][''])) for w in hit], flood.get('mm24'), level='stop' if lv == 'high' and bad else 'warn',
                     title='High flood risk in the next days' if lv == 'high' else 'Flood risk in the next days')
    if fires is not None:
        seen.add('fire')
        if fires:
            f = min(fires, key=lambda x: x['km'])
            far = 'on the site' if f['km'] < 0.4 else f'{f["km"]:.1f} km to the {f["dir"]}'
            push('fire', 'fire', None, f'NASA satellites saw heat {far} at {datetime.fromtimestamp(f["ts"], tz):%H:%M on %d %B}' + (f', and {len(fires) - 1} more within your distance' if len(fires) > 1 else '') +
                 '. It can be a wildfire, burning waste or a gas flare. Satellites pass only a few times a day, so look yourself.', [(w, WHY['fire'].get(w['type'], WHY['fire'][''])) for w in works], round(f['km'], 1),
                 limit('fire_km', own)['value'], limit('fire_km', own)['source'], level='stop' if f['km'] <= 2 else 'warn', title=f'Fire or strong heat {far}')
    if ground is not None:
        seen.add('ground')
        for g in ground:
            push(f'ground:{g["id"]}', 'ground', None, g['title'] + '. Seen by satellite radar, which passes every 6 to 12 days.', [(w, WHY['ground'].get(w['type'], WHY['ground'][''])) for w in works if w['type'] in APPLIES['ground']],
                 level='stop' if g.get('red') else 'warn', title='Ground or tailings warning from satellite')
    out.sort(key=lambda x: (x['level'] != 'stop', x['starts']))
    return out, seen


def message(a, site):
    """(title, text) of the notification."""
    names = [f'{w["name"]} ({w["why"]})' if w['why'] else w['name'] for w in a['works'] if w['kind']][:4]
    more = len([w for w in a['works'] if w['kind']]) - len(names)
    who = ' Affected: ' + '; '.join(names) + (f'; and {more} more' if more > 0 else '') + '.' if names else ''
    advice = ' ' if a.get('family') == 'plan' else {'stop': ' We suggest to stop the affected work now. You decide on site.', 'warn': ' Get ready now.'}[a['level']]
    return f'{site}: {a["title"]}'[:200], (a['text'] + who + advice + (' First: ' + a['todo'][0] + '.' if a['todo'] else ''))[:900]


def wind_ok_until(wx, lim, now, end, measured=None):
    """Timestamp until which the gusts stay under the limit without a break from now, or None when they are over it now."""
    if measured and max(x for x in (measured['gust'], measured['wind']) if x is not None) >= lim:
        return None
    if not wx or wx['now']['gust'] is None or wx['now']['gust'] >= lim:
        return None
    for h in wx['hours']:
        if h['ts'] + 3600 > now and h['ts'] < end and h['gust'] is not None and h['gust'] >= lim:
            return max(h['ts'], int(now)) if h['ts'] > now else None
    return int(end)
