"""Crew of a permit, emergency plan of a site, wind measured on site, and alerts in the language of the reader (pure Python, no database).

Every statement comes from a record. What nobody recorded is said to be missing, never assumed to be in order.
"""
import re

FRESH_MIN = 30                  # a wind reading taken by hand counts for this long
MAX_CREW = 60


class ReadyError(ValueError):
    pass


# ---------------------------------------------------------------------------------------------- crew
# role on this job -> (name, any one of these certificates)
ROLES = {'worker': ('Worker', ()), 'supervisor': ('Supervisor', ()), 'crane_operator': ('Crane operator', ('crane_operator',)), 'rigger': ('Rigger or slinger', ('rigger',)), 'signaller': ('Signaller', ('signaller',)),
         'lift_supervisor': ('Lift supervisor', ('lift_supervisor', 'appointed_person')), 'height': ('Works at height', ('working_at_height',)), 'scaffolder': ('Scaffolder', ('scaffold_inspector', 'working_at_height')),
         'entrant': ('Goes into the confined space', ('confined_space',)), 'attendant': ('Stands outside the confined space', ('confined_attendant',)), 'gas_tester': ('Tests the gas', ('gas_testing',)),
         'hot_work': ('Welder or cutter', ('hot_work',)), 'fire_watch': ('Fire watch', ('hot_work', 'fire_warden')), 'electrician': ('Electrical work', ('electrical_ap',)), 'isolator': ('Isolates and locks out', ('isolation', 'electrical_ap')),
         'digger': ('In charge of the excavation', ('excavation',)), 'forklift': ('Forklift operator', ('forklift', 'telehandler')), 'mewp': ('Lift platform operator', ('mewp',)), 'first_aider': ('First aider', ('first_aid',))}
# permit type -> the roles that are offered first
SUGGEST = {'lifting': ('lift_supervisor', 'crane_operator', 'rigger', 'signaller'), 'work_at_height': ('height', 'mewp'), 'scaffolding': ('scaffolder', 'height'), 'confined_space': ('entrant', 'attendant', 'gas_tester'),
           'hot_work': ('hot_work', 'fire_watch'), 'excavation': ('digger',), 'electrical': ('electrician', 'isolator'), 'isolation': ('isolator',)}


def join(rows, n=3):
    return '; '.join(rows[:n]) + (f'; and {len(rows) - n} more' if len(rows) > n else '')


def check_person(x, types, in_use, today, until=None):
    """(level, [reasons]) for one person of the crew. x: {'known', 'role', 'issues': [company and induction problems], 'certs': {type: 'YYYY-MM-DD' or None}, 'busy': [other jobs at the same time]}.
    types: {type: name}. in_use: the company keeps certificates in SafeTrack. until: last day of the permit. Dates are compared as text."""
    if not x.get('known'):
        return 'warn', ['Not in your lists, so nothing could be checked']
    stop, warn = list(x.get('issues') or []), []
    certs, day, last = x.get('certs') or {}, today.isoformat(), (until or today).isoformat()
    need = ROLES.get(x.get('role'), ROLES['worker'])[1]
    if need:
        have = [certs[k] or '9999' for k in need if k in certs]
        name = ' or '.join(types.get(k, k) for k in need)
        if not have:
            if in_use:
                warn.append(f'No certificate recorded: {name}')
        elif max(have) < day:
            stop.append(f'Certificate expired: {name}')
        elif max(have) < last:
            warn.append(f'Certificate ends before the permit: {name}')
    for k, end in certs.items():
        if k not in need and end and end < day and not (k == 'site_induction' and any('nduct' in s for s in stop)):
            (stop if k == 'site_induction' else warn).append(f'{types.get(k, k)} expired')
    warn += [f'Also on {b} at the same time' for b in x.get('busy') or []]
    return ('stop' if stop else 'warn' if warn else 'ok'), stop + warn


def crew_summary(rows):
    """What the site watch and the brief need to know. No names: this goes to people who may not see the papers of a colleague."""
    return {'n': len(rows), 'stop': sum(1 for r in rows if r['level'] == 'stop'), 'warn': sum(1 for r in rows if r['level'] == 'warn')}


def crew_gate(rows):
    """(blockers, warnings, passed) of the start gate."""
    if not rows:
        return [], ['Nobody is named on this permit. Add the crew, then their induction and certificates are checked.'], []
    line = (lambda r: f'{r["name"]} ({r["role_name"].lower()}): {join(r["reasons"])}.')
    bad = [line(r) for r in rows if r['level'] == 'stop']
    ok = sum(1 for r in rows if r['level'] == 'ok')
    return bad, [line(r) for r in rows if r['level'] == 'warn'], [f'{ok} of {len(rows)} people on the permit checked: nothing missing in the records.'] if ok else []


# ---------------------------------------------------------------------------------------------- emergency plan
# kind -> (name, on the site itself)
PLACES = {'assembly': ('Assembly point', True), 'gate': ('Gate for ambulance and fire service', True), 'first_aid': ('First aid point', True), 'aed': ('Defibrillator (AED)', True), 'extinguisher': ('Fire extinguishers', True),
          'shutoff': ('Emergency shut-off', True), 'eyewash': ('Eyewash or safety shower', True), 'spill': ('Spill kit', True), 'hospital': ('Hospital', False), 'clinic': ('Clinic', False), 'fire_station': ('Fire station', False),
          'police': ('Police', False), 'other': ('Other place', False)}
NEARBY = {'hospital': 60, 'clinic': 30, 'fire_station': 60, 'police': 40}       # OpenStreetMap amenity -> search distance in km
ON_SITE_KM, FAR_KM = 5, 1000
RESCUE_WORK = ('confined_space', 'work_at_height', 'scaffolding', 'excavation', 'diving')
SOURCES = ('map', 'name', 'nearby', 'position', 'device')


def text(v, n):
    return re.sub(r'\s+', ' ', str(v or '')).strip()[:n]


def phone(v):
    v = text(v, 40)
    if v and (not re.fullmatch(r'[0-9+()/\-. *#a-zA-Z]+', v) or sum(c.isdigit() for c in v) < 2):
        raise ReadyError(f'"{v}" is not a phone number.')
    return v


def number(v, lo, hi, what):
    if v in (None, ''):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        x = None
    if x is None or isinstance(v, bool) or not lo <= x <= hi:          # also refuses "nan"
        raise ReadyError(f'{what} must be a number from {lo:g} to {hi:g}.')
    return x


def clean_plan(b, old):
    """The written part of the emergency plan. Only the fields that were sent change."""
    out = dict(old or {})
    if 'number' in b:
        out['number'] = phone(b['number'])
    for k, n in (('alarm', 300), ('rescue', 1000), ('notes', 1000)):
        if k in b:
            out[k] = re.sub(r'[ \t]+', ' ', str(b[k] or '')).strip()[:n]
    if 'contacts' in b:
        rows = []
        for c in (b['contacts'] if isinstance(b['contacts'], list) else [])[:12]:
            c = c if isinstance(c, dict) else {}
            r = {'name': text(c.get('name'), 120), 'job': text(c.get('job'), 80), 'phone': phone(c.get('phone'))}
            if r['name'] and r['phone']:
                rows.append(r)
            elif any(r.values()):
                raise ReadyError('Every contact needs a name and a phone number.')
        out['contacts'] = rows
    return out


def plan_missing(plan, places, types=(), today=None):
    """What is still open in the emergency plan, in short words."""
    kinds, out = {p['kind'] for p in places}, []
    if 'assembly' not in kinds:
        out.append('no assembly point')
    if not kinds & {'hospital', 'clinic'}:
        out.append('no hospital')
    if not plan.get('number'):
        out.append('no emergency number')
    if not plan.get('contacts'):
        out.append('nobody to call')
    if set(types) & set(RESCUE_WORK) and not plan.get('rescue'):
        out.append('no rescue plan for the work today')
    if today and plan.get('checked_on') and (today - today.fromisoformat(plan['checked_on'][:10])).days > 365:
        out.append('not checked for more than a year')
    return out


def emergency_steps(family, plan, places):
    """First steps of an alert, from the emergency plan of this site."""
    out, name = [], (lambda k: next((p['name'] for p in places if p['kind'] == k), None))
    if family in ('fire', 'flood', 'ground') and name('assembly'):
        out.append(f'If people must leave, meet at: {name("assembly")}. Check first that the way there is safe')
    if family == 'fire':
        st = next((p for p in places if p['kind'] == 'fire_station' and p.get('phone')), None)
        if plan.get('number') or st:
            out.append(f'Fire service: {plan.get("number") or st["phone"]}')
    return out


def osm_places(elements, kinds, lat, lon, km):
    """Overpass answer -> [{kind, name, lat, lon, phone, address, km}], nearest first. km: distance function."""
    out, seen = [], set()
    for e in elements or []:
        t, c = e.get('tags') or {}, e.get('center') or e
        kind = t.get('amenity')
        name = text(t.get('name:en') or t.get('name') or t.get('operator'), 160)
        if kind not in kinds or c.get('lat') is None or not name or t.get('disused') == 'yes':
            continue
        d = km(lat, lon, c['lat'], c['lon'])
        if (kind, name.lower()) in seen and any(x['name'].lower() == name.lower() and abs(x['km'] - d) < 0.5 for x in out):
            continue
        seen.add((kind, name.lower()))
        out.append({'kind': kind, 'name': name, 'lat': round(c['lat'], 6), 'lon': round(c['lon'], 6), 'phone': _loose_phone(t), 'address': _address(t), 'km': round(d, 1), 'emergency': t.get('emergency') == 'yes'})
    return sorted(out, key=lambda x: x['km'])


def _loose_phone(t):
    try:
        return phone(str(t.get('phone') or t.get('contact:phone') or t.get('emergency:phone') or '').split(';')[0])
    except ReadyError:
        return ''


def _address(t):
    return text(', '.join(x for x in (t.get('addr:street'), t.get('addr:suburb'), t.get('addr:city')) if x), 200)


def search_rows(rows, lat, lon, km):
    """Name search answer -> [{name, address, lat, lon, kind, km}]."""
    out = []
    for r in rows if isinstance(rows, list) else []:
        try:
            a, b = float(r['lat']), float(r['lon'])
        except (KeyError, TypeError, ValueError):
            continue
        full = text(r.get('display_name'), 300)
        name = text(r.get('name') or full.split(',')[0], 160)
        if name and abs(a) <= 85 and abs(b) <= 180:
            rest = full[len(name):].lstrip(', ') if full.startswith(name) else full
            out.append({'name': name, 'address': rest[:200], 'lat': round(a, 6), 'lon': round(b, 6), 'kind': r.get('type') if r.get('type') in PLACES else None, 'km': round(km(lat, lon, a, b), 1) if lat is not None else None})
    return out


# ---------------------------------------------------------------------------------------------- wind measured on site
UNITS = {'ms': ('m/s', 1.0), 'kmh': ('km/h', 1 / 3.6), 'mph': ('mph', 0.44704), 'kn': ('knots', 0.514444)}


def clean_wind(b):
    """{wind, gust (m/s), height_m, place, instrument, minutes_ago} from the form."""
    if b.get('unit', 'ms') not in UNITS:
        raise ReadyError('Choose the unit of the instrument.')
    f, top = UNITS[b.get('unit', 'ms')][1], 75
    wind, gust = (number(b.get(k), 0, round(top / f), w) for k, w in (('wind', 'The steady wind'), ('gust', 'The gust')))
    if wind is None and gust is None:
        raise ReadyError('Enter the wind that the instrument shows.')
    if wind is not None and gust is not None and gust < wind:
        raise ReadyError('The gust cannot be lower than the steady wind.')
    ago = number(b.get('minutes_ago') or 0, 0, FRESH_MIN, 'The time since the reading, in minutes,')
    return {'wind': None if wind is None else round(wind * f, 2), 'gust': None if gust is None else round(gust * f, 2), 'height_m': number(b.get('height_m'), 0, 300, 'The height in metres'), 'place': text(b.get('place'), 120) or None,
            'instrument': text(b.get('instrument'), 120) or None, 'minutes_ago': ago}


# ---------------------------------------------------------------------------------------------- languages
_NUM = re.compile(r'\d+(?:[.,:/]\d+)*')
_MARK = re.compile(r'\{(\d+)\}')


def mask(s, names):
    """Takes the names and numbers out of a sentence: ('Gusts of {1} m/s at {2}', ['14', 'A4 station']). They never leave the server and cannot be changed by the translation."""
    keep, s = [], s.replace('{', '(').replace('}', ')')

    def put(m):
        keep.append(m.group(0))
        return '{%d}' % len(keep)
    here = sorted({n for n in names if n and len(n) >= 2 and n in s}, key=len, reverse=True)
    parts = ([rf'(?<!\w){re.escape(n)}(?!\w)' for n in here]) + [_NUM.pattern]
    return re.sub('|'.join(parts), put, s), keep


def unmask(s, keep):
    """The translated sentence with its names and numbers back, or None when one is lost or doubled."""
    if sorted(int(x) for x in _MARK.findall(s or '')) != list(range(1, len(keep) + 1)):
        return None
    return _MARK.sub(lambda m: keep[int(m.group(1)) - 1], s)


def sentences(s):
    return [x for x in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"])|\n', s or '') if x.strip()]


def needs_words(masked):
    return bool(re.search(r'[A-Za-z]{2}', _MARK.sub('', masked)))


LABELS = ('Morning brief', 'Next shift', 'Open alerts now', 'What to stop or prepare for', 'What to do', 'Best hours for lifting', 'Work in this shift', 'What is missing', 'In an emergency', 'Fix first', 'Put right', 'I have read it',
          'Who is affected', 'What to do now', 'Before the work starts again', "I'm acting on it", 'The work is stopped', 'The work can go on', 'We suggest to stop the affected work', 'Get ready', 'Over', 'Waiting for an answer',
          'Always check on site.', 'Assembly point', 'Emergency number', 'Hospital', 'Who to call', 'How people are rescued', 'Emergency plan')


def prompt(lang_name, rows):
    import json
    return (f'Translate each English string in this JSON array into {lang_name}. They are short safety alerts for workers and supervisors on construction and industrial sites. Use plain everyday words. '
            'Keep the meaning exact: never add, drop or soften a warning. Marks like {1} and {2} stand for names and numbers: keep every mark exactly once and unchanged. '
            'Return ONLY a JSON array of translated strings, same length and order.\n\n' + json.dumps(rows, ensure_ascii=False))
