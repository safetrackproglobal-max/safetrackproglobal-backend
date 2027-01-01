"""Morning brief of a project site: today's work, the best hours for lifting, what to stop, what is missing (pure Python, no database).

The caller supplies facts that people recorded in SafeTrack and the weather forecast. Every line comes from a record or the
forecast; nothing is assumed. When something is not recorded the text says so, never that all is well.
"""
from datetime import datetime

import site_watch as sw

# permit type -> competences of which somebody on site should hold one, and how to say it
NEEDS = {'lifting': (('rigger', 'signaller', 'crane_operator', 'lift_supervisor', 'appointed_person'), 'lifting (rigger, signaller, operator or supervisor)'),
         'work_at_height': (('working_at_height',), 'work at height'), 'scaffolding': (('scaffold_inspector', 'working_at_height'), 'scaffolds or work at height'),
         'confined_space': (('confined_space', 'confined_attendant'), 'confined spaces'), 'hot_work': (('hot_work',), 'hot work or fire watch'),
         'excavation': (('excavation',), 'excavations'), 'electrical': (('electrical_ap', 'isolation'), 'electrical work'), 'isolation': (('isolation', 'electrical_ap'), 'isolation')}
FLAMMABLE = {'H220', 'H221', 'H222', 'H223', 'H224', 'H225', 'H226', 'H228', 'H250', 'H251', 'H252'}
EXPLOSIVE = {'H200', 'H201', 'H202', 'H203', 'H204', 'H205'}
OXIDISING = {'H270', 'H271', 'H272'}
WATER = {'H260', 'H261', 'EUH014', 'EUH029'}
HEAT = {'H240', 'H241', 'H242', 'H280'}
DOC_READY = ('approved', 'published', 'current', 'active', 'completed')
HOT_WORK_M = 11                 # 35 ft, OSHA 1910.252(a)(2)(vii)


def hazards(codes, groups):
    """What a chemical can do, from the hazard codes of its safety data sheet or substance record and its reactivity groups."""
    c, g, out = set(codes or ()), {str(x) for x in groups or ()}, set()
    for name, h, grp in (('flammable', FLAMMABLE, '101'), ('explosive', EXPLOSIVE, '102'), ('oxidising', OXIDISING, '104'), ('water', WATER, '107'), ('heat', HEAT, None)):
        if c & h or grp in g:
            out.add(name)
    return out


def _names(rows, n=4, sep=', '):
    s = sep.join(rows[:n])
    return s + (f'{sep.rstrip()} and {len(rows) - n} more' if len(rows) > n else '')


def stock(chems, *kinds):
    return [c['title'] + (f' ({c["place"]})' if c.get('place') else '') for c in chems if c['haz'] & set(kinds)]


def chemical_steps(family, chems):
    """Extra steps of an alert because of the chemicals that are recorded on this site."""
    out = []
    burn, water, hot = stock(chems, 'flammable', 'explosive', 'oxidising'), stock(chems, 'water'), stock(chems, 'flammable', 'heat', 'explosive')
    if family == 'fire' and burn:
        out.append(f'Tell the fire service what is stored here: {_names(burn, sep="; ")}')
    if family in ('flood', 'rain') and water:
        out.append(f'These react with water, bring them to a dry, high place first: {_names(water, sep="; ")}')
    if family == 'heat' and hot:
        out.append(f'Keep these in the shade with fresh air: {_names(hot, sep="; ")}')
    if family == 'thunder' and burn:
        out.append(f'Stop filling and pouring: {_names(burn, sep="; ")}')
    return out


# ---------------------------------------------------------------------------------------------- what is missing
def _d(v):
    return v.strftime('%d %b %Y').lstrip('0') if v else ''


def item_gap(x, today):
    """(level, text) for one record on the site, or None. level: stop = do not use or start, warn = put right."""
    k, f = x['kind'], x.get('facts') or {}
    if k == 'chemical':
        if f.get('expires_on') and f['expires_on'] < today:
            return 'warn', f'Past its expiry date ({_d(f["expires_on"])})'
        if not f.get('sds'):
            return 'warn', 'No safety data sheet'
    elif k == 'sds':
        if f.get('status') != 'current':
            return 'warn', 'The safety data sheet is not approved' if f.get('status') == 'review' else 'No current safety data sheet'
        if f.get('review_due') and f['review_due'] < today:
            return 'warn', f'Review was due {_d(f["review_due"])}'
    elif k == 'equipment':
        if f.get('level') == 'red':
            return 'stop', f['label']
        if f.get('level') == 'orange':
            return 'warn', f['label']
    elif k == 'inspection':
        if f.get('critical'):
            return 'warn', f'{f["critical"]} critical point{"s" if f["critical"] != 1 else ""} failed'
        if f.get('failed'):
            return 'warn', f'{f["failed"]} point{"s" if f["failed"] != 1 else ""} failed'
    elif k == 'incident':
        if f.get('open'):
            return 'warn', 'Still open' + (f', severity {f["severity"]}' if f.get('severity') else '')
    elif k == 'capa':
        if f.get('late'):
            return 'warn', f'Overdue since {_d(f.get("due"))}'
    elif k == 'document':
        if f.get('expires_on') and f['expires_on'] < today:
            return 'warn', f'Expired on {_d(f["expires_on"])}'
        if f.get('status') not in DOC_READY:
            return 'warn', f'Not approved yet ({(f.get("status") or "draft").replace("_", " ")})'
        if f.get('review_on') and f['review_on'] < today:
            return 'warn', f'Review was due {_d(f["review_on"])}'
    elif k == 'contractor':
        if f.get('status') == 'suspended':
            return 'stop', 'The company is suspended'
        if f.get('issues'):
            return 'warn', _names(f['issues'], 3)
    elif k in ('worker', 'person'):
        bad = [*(f.get('issues') or []), *(f'{n} expired' for n in f.get('expired') or [])]
        if bad:
            return ('stop' if f.get('here') and f.get('issues') else 'warn'), ('On site now. ' if f.get('here') else '') + _names(bad, 3)
    elif k == 'vision':
        if f.get('open'):
            many = f' ({f["count"]} in the picture)' if (f.get('count') or 1) > 1 else ''
            if f.get('unsure'):
                return 'warn', 'Seen on a site photo, not confirmed yet. Look at the picture'
            return ('stop' if f.get('risk') == 'critical' and not f.get('owner') else 'warn'), f'Seen on a site photo, {f.get("risk") or "no"} risk{many}' + ('. A fix is under way' if f.get('owner') else '. Nobody has the task yet')
    elif k == 'ready_check':
        if f.get('stopped'):
            return 'warn', 'The Ready Check said stop'
    return None


def gaps(items, works, pending, today, held=None, start=None, end=None, plan_open=None, plan_url=None, planned=None):
    """What a senior HSE officer would ask for before the shift. items: records of the site. works: open permits and lift plans.
    pending: permits for today that are not approved. held: {competence: number of people known on this site with an in-date certificate}, None when
    nobody is known on this site or the company keeps no certificates. planned: activities of the project here without a permit, [{level, title, why}]."""
    out = []

    def add(level, kind, title, why, url=None):
        out.append({'level': level, 'kind': kind, 'title': title, 'why': why, 'url': url})
    for p in pending:
        add('stop', 'permit', f'{p["name"]} {p["title"]}', f'Planned for today and not approved yet ({p["state"]})', p.get('url'))
    for x in planned or []:
        add(x['level'], 'permit', x['title'], x['why'], '/document-management?tab=ptw')
    now_works = [w for w in works if w.get('today', True)]
    for w in now_works:
        if w.get('gas'):
            add('stop' if w['running'] else 'warn', 'gas', f'{w["name"]} {w["title"]}', w['gas'] if w['running'] else 'Gas test before entry. ' + w['gas'])
        c = w.get('crew')
        if c and c.get('stop'):
            add('stop', 'crew', f'Crew of {w["name"]} {w["title"]}', f'{c["stop"]} of {c["n"]} people not cleared to work: induction, certificate or company approval', w.get('crew_url'))
        elif c and c.get('warn'):
            add('warn', 'crew', f'Crew of {w["name"]} {w["title"]}', f'{c["warn"]} of {c["n"]} people with something to check', w.get('crew_url'))
        if w.get('over'):
            add('warn', 'permit', f'{w["name"]} {w["title"]}', 'Past its end and still open. Close it or issue a new one')
    for x in items:
        g = item_gap(x, today)
        if g:
            add(g[0], x['kind'], x['title'], g[1], x.get('url'))
    bare = [w['name'] for w in now_works if w.get('crew') and not w['crew']['n']]
    if bare:
        add('warn', 'crew', f'No crew named: {_names(bare)}', 'Name the people on the permit, then their papers are checked', '/document-management?tab=ptw')
    if plan_open:
        add('warn', 'emergency', 'Emergency plan', plan_open[0].capitalize() + ''.join(f', {x}' for x in plan_open[1:]), plan_url)
    types = {w['type'] for w in now_works}
    if held is not None:
        for t in NEEDS:
            if t in types and not any(held.get(k) for k in NEEDS[t][0]):
                add('warn', 'training', f'Certificate for {NEEDS[t][1]}', 'Nobody known on this site holds one that is in date', '/competence')
        if now_works and not held.get('first_aid'):
            add('warn', 'training', 'First aider', 'Nobody known on this site holds a first aid certificate that is in date', '/competence')
    chems = [x for x in items if x['kind'] == 'chemical']
    burn = stock([{**c, 'haz': (c.get('facts') or {}).get('haz') or set()} for c in chems], 'flammable', 'explosive', 'oxidising')
    hot = [w['name'] for w in now_works if w['type'] == 'hot_work']
    if burn and hot:
        add('warn', 'clash', f'Hot work ({_names(hot)}) and stock that burns', f'{_names(burn, sep="; ")}. Keep at least {HOT_WORK_M} m between them (35 ft in OSHA 1910.252), or shield it')
    for a, b, why in (('lifting', 'work_at_height', 'Nobody stays under the load'), ('lifting', 'scaffolding', 'Keep the load away from the scaffold and people off it'),
                      ('lifting', 'excavation', 'Keep the crane away from the edge of the trench'), ('hot_work', 'line_breaking', 'No sparks while a line is open'),
                      ('hot_work', 'confined_space', 'Check that smoke and gas cannot reach the space')):
        real = [w for w in now_works if w.get('kind') != 'activity']             # a planned activity has a day, no hours: the project itself shows those clashes
        pair = next(((x, y) for x in real if x['type'] == a for y in real if y['type'] == b and _overlap(x, y)), None)
        if pair:
            add('warn', 'clash', f'{pair[0]["name"]} ({sw.WORKS[a].lower()}) and {pair[1]["name"]} ({sw.WORKS[b].lower()}) at the same time', why)
    out.sort(key=lambda x: x['level'] != 'stop')
    return out


def _overlap(a, b):
    return (a['start'] is None or b['end'] is None or a['start'] < b['end']) and (b['start'] is None or a['end'] is None or b['start'] < a['end'])


# ---------------------------------------------------------------------------------------------- lifting hours
def lifting_hours(hours, start, end, lim):
    """Hours of the shift with gusts under the limit, no thunder and a view of the load: {'good': [{from, to, gust}], 'to': end of the forecast, 'all': bool}."""
    good, known = [], None
    for h in hours or []:
        a, b = max(h['ts'], start), min(h['ts'] + 3600, end)
        if a >= b or h.get('gust') is None:
            continue
        known = max(known or 0, b)
        ok = h['gust'] < lim['value'] and not h.get('thunder') and (h.get('vis') is None or h['vis'] >= 1) and not (lim.get('mean') and h.get('wind') is not None and h['wind'] >= lim['mean'])
        if ok and good and good[-1]['to'] == a:
            good[-1]['to'], good[-1]['gust'] = b, max(good[-1]['gust'], h['gust'])
        elif ok:
            good.append({'from': int(a), 'to': int(b), 'gust': h['gust']})
    for g in good:
        g['to'] = int(g['to'])
    return {'good': good, 'known_to': int(known) if known else None, 'all': bool(good) and len(good) == 1 and good[0]['from'] <= start + 60 and good[0]['to'] >= end - 60}


# ---------------------------------------------------------------------------------------------- the brief
def lift_line(lift, tz, lim):
    """One sentence about the lifting hours."""
    c = (lambda ts: datetime.fromtimestamp(ts, tz).strftime('%H:%M'))
    if not lift or not lift['known_to']:
        return 'No wind forecast. Measure the wind before each lift.'
    if lift['all']:
        return f'The forecast is under {lim:g} m/s in the whole shift.'
    if not lift['good']:
        return f'No hour under {lim:g} m/s without thunder. Plan the lifts for another day.'
    return 'Best hours: ' + ', '.join(f'{c(g["from"])} to {c(g["to"])}' for g in lift['good'][:3]) + f' (gusts under {lim:g} m/s).'


def summary(name, works, dangers, missing, lift_text, blind, lifting):
    """(title, lines) of the message. Short: a phone shows about 120 characters of it."""
    urgent = [m for m in missing if m['level'] == 'stop']
    n = len({(w.get('kind'), w.get('ref_id') or i) for i, w in enumerate(works)})
    head = f'{n} job{"s" if n != 1 else ""} today' if n else 'no permit, lift plan or planned work today'
    fix = f', {len(urgent)} to fix before the start' if urgent else f', {len(missing)} to put right' if missing else ''
    lines = []
    if urgent:
        lines.append('Before the start: ' + '; '.join(f'{m["title"]}: {m["why"]}' for m in urgent[:3]) + ('.' if len(urgent) <= 3 else f'; and {len(urgent) - 3} more.'))
    if dangers:
        lines.append('Expected: ' + '; '.join(d['title'] for d in dangers[:4]) + '.')
    if lifting:
        lines.append('Lifting: ' + lift_text)
    if blind:
        lines.append('There is no fresh weather data. Watch the weather yourself.')
    if missing and not urgent:
        lines.append('Missing: ' + '; '.join(f'{m["title"]}: {m["why"]}' for m in missing[:2]) + ('.' if len(missing) <= 2 else f'; and {len(missing) - 2} more.'))
    if not lines:
        lines.append('No danger is forecast, and nothing is missing in the records of this site.')
    return f'{name}: {head}{fix}'[:200], [re_dot(x) for x in lines]


def re_dot(s):
    return s.replace('..', '.')
