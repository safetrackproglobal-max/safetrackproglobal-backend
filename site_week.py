"""Weekly look back of a project site: which dangers were reported, how fast people answered, what came back, what to change (pure Python, no database).

The caller supplies the recorded alerts with their steps and the morning briefs as they were sent. Nothing is estimated: what nobody
recorded is not in it. It looks at the way the site works, not at single people: no names are ranked.
"""
import hashlib
from datetime import datetime, timedelta
from statistics import median

import site_watch as sw

ANSWER_MIN = 15
ANSWERS = ('is acting on it', 'stopped the work', 'lets the work go on', 'says the nearest heat is a known')
PASSED = 'No answer for '
STUCK_DAYS = 3                  # on this many morning briefs of the week
BLIND_MIN = 60
TREND = 6                       # weeks in the trend

# what to change when a danger comes back: (action, reason it helps)
AGAIN = {'wind': ('Plan lifts and work at height for the hours with less wind', 'The morning brief shows the best hours. Agree before the shift who measures the wind.'),
         'thunder': ('Agree where people shelter and who calls them in', 'Storms came more than once. Everybody needs to know the place before the next one.'),
         'heat': ('Move heavy work to the cool hours and check shade and water', 'The heat limit was passed more than once.'),
         'rain': ('Check pumps, drains and the walls of trenches before the next rain', 'Heavy rain came more than once.'),
         'fog': ('Plan lifts for the hours with a clear view', 'Poor view came more than once.'),
         'flood': ('Walk the low ground and agree who watches the water', 'The flood outlook was high more than once.'),
         'fire': ('Check the fire break, the way out and the call to the fire service', 'Satellites saw heat near the site more than once.'),
         'ground': ('Ask a geotechnical engineer to look at the ground movement', 'The ground warning came more than once.'),
         'midday': ('Plan outdoor work outside the banned midday hours', 'Work was planned in the banned hours more than once.'),
         'gas': ('Name one person who does and records the gas test before each entry', 'The gas test was missing, old or failed more than once.'),
         'permit': ('Name one person who closes or renews permits at the end of each shift', 'Permits ran past their end more than once.'),
         'plan': ('Ask for the permit when the activity is planned, not on the day itself', 'Work that needs a permit was planned without one more than once.'),
         'crew': ('Check the papers of the crew before the permit is approved', 'People without papers in order were on a permit more than once.'),
         'camera': ('Walk the site and find out why the same dangers come back on photos', 'Photos showed serious danger more than once.'),
         'data': ('Keep a wind meter on site and agree who watches the weather', 'The weather data was missing more than once.')}

LABELS = ('Look back at the week', 'This week so far', 'How many alerts', 'How fast people answered', 'What came back', 'On the morning brief for days', 'What to change next week', 'What we decided', 'I have read it')


def monday(day):
    return day - timedelta(days=day.weekday())


def n_of(n, one, many=None):
    return f'{n} {one if n == 1 else many or one + "s"}'


def minutes(m):
    """Words for a length of time: 9 minutes, 2 hours 5 minutes."""
    m = int(round(m))
    if m < 1:
        return 'under 1 minute'
    h, r = divmod(m, 60)
    if h >= 48:
        return n_of(round(h / 24), 'day')
    return n_of(m, 'minute') if not h else n_of(h, 'hour') + (f' {n_of(r, "minute")}' if r else '')


def answer(events):
    """Time of the first answer of a person, or None. An answer can be changed later; the first one shows how fast somebody reacted."""
    return next((ts for ts, who, what in events if who and what.startswith(ANSWERS)), None)


def look(a, now):
    """What happened with one alert. a: {id, family, level, title, start, end, events, decision, note, restarted, restart}; times are timestamps."""
    first = answer(a['events'])
    lasted = ((a['end'] or now) - a['start']) / 60
    wait = None if first is None else max(0.0, (first - a['start']) / 60)
    state = 'answered' if first is not None else ('late' if lasted >= ANSWER_MIN else 'waiting') if a['end'] is None else 'missed' if lasted >= ANSWER_MIN else 'short'
    return {**a, 'wait': wait, 'lasted': lasted, 'state': state, 'passed': sum(1 for _t, who, what in a['events'] if not who and what.startswith(PASSED)),
            'no_restart': bool(a['end'] is not None and a.get('decision') == 'stopped' and a.get('restart') and not a.get('restarted'))}


def key_of(text):
    return hashlib.sha256(text.encode()).hexdigest()[:10]


def stuck(briefs):
    """Points that stood on the morning brief on several days: [{kind, title, why, level, days, of, still}]. briefs: [{day, gaps}] in order."""
    seen, n = {}, len(briefs)
    for i, b in enumerate(briefs):
        for k, g in {(g.get('kind'), g.get('title')): g for g in b['gaps'] if g.get('title')}.items():
            x = seen.setdefault(k, {'days': 0})
            x.update(days=x['days'] + 1, last=i, g=g)
    out = [{'kind': k, 'title': t, 'why': x['g'].get('why') or '', 'level': x['g'].get('level') or 'warn', 'days': x['days'], 'of': n, 'still': x['last'] == n - 1} for (k, t), x in seen.items() if x['days'] >= STUCK_DAYS]
    return sorted(out, key=lambda x: (not x['still'], x['level'] != 'stop', -x['days'], x['title']))


def build(name, week, tz, alerts, briefs, totals, now, carried=0):
    """The look back. week: the Monday (date). alerts: those that started in this week. briefs: [{day, gaps, read}]. totals: {Monday: {family: number}} of this and earlier weeks."""
    rows = [look(a, now) for a in sorted(alerts, key=lambda x: x['start'])]
    local = (lambda ts: datetime.fromtimestamp(ts, tz))
    days = [{'day': (week + timedelta(days=i)).isoformat(), 'stop': 0, 'warn': 0} for i in range(7)]
    fam = {}
    for r in rows:
        i = (local(r['start']).date() - week).days
        if 0 <= i < 7:
            days[i]['stop' if r['level'] == 'stop' else 'warn'] += 1
        f = fam.setdefault(r['family'], {'family': r['family'], 'name': sw.NAMES.get(r['family'], r['family']), 'n': 0, 'stop': 0, 'on': set()})
        f['n'] += 1
        f['stop'] += r['level'] == 'stop'
        f['on'].add(local(r['start']).date())
    prev = totals.get(week - timedelta(days=7))
    fams = [{**f, 'on': len(f['on']), 'before': (prev or {}).get(f['family'], 0) if prev is not None else None} for f in sorted(fam.values(), key=lambda f: (-f['n'], f['name']))]
    # came back: on two days of this week, or in three of the last four weeks
    again = []
    for f in fams:
        weeks = sum(1 for i in range(4) if (totals.get(week - timedelta(days=7 * i)) or {}).get(f['family']))
        if f['on'] >= 2 or weeks >= 3:
            again.append({'family': f['family'], 'name': f['name'], 'days': f['on'], 'weeks': weeks, 'text': (f'On {f["on"]} days this week' if f['on'] >= 2 else 'This week') + (f', and in {weeks} of the last 4 weeks' if weeks >= 2 else '')})
    got = [r for r in rows if r['state'] == 'answered']
    slow = max(got, key=lambda r: r['wait'], default=None)
    pick = (lambda r: {'id': r['id'], 'title': r['title'], 'level': r['level'], 'at': int(r['start']), 'note': r.get('note')})
    missed = [pick(r) for r in rows if r['state'] in ('missed', 'late')]
    reply = {'answered': len(got), 'in_time': sum(1 for r in got if r['wait'] <= ANSWER_MIN), 'middle': round(median(r['wait'] for r in got), 1) if got else None, 'middle_text': minutes(median(r['wait'] for r in got)) if got else None,
             'slowest': {**pick(slow), 'text': minutes(slow['wait'])} if slow and slow['wait'] > ANSWER_MIN else None, 'missed': missed, 'short': sum(1 for r in rows if r['state'] == 'short'), 'waiting': sum(1 for r in rows if r['state'] == 'waiting'),
             'passed': sum(r['passed'] for r in rows)}
    did = {k: sum(1 for r in rows if r.get('decision') == k and r['state'] == 'answered') for k in ('stopped', 'continue', 'acting')}
    went_on = [pick(r) for r in rows if r.get('decision') == 'continue']
    no_restart = [pick(r) for r in rows if r['no_restart']]
    left = stuck(briefs)
    blind = sum(r['lasted'] for r in rows if r['family'] == 'data')
    read = {'sent': len(briefs), 'read': sum(1 for b in briefs if b['read'])}
    stop = sum(1 for r in rows if r['level'] == 'stop')
    trend = [{'week': w.isoformat(), 'n': sum(totals[w].values())} for w in sorted(totals) if week - timedelta(days=7 * (TREND - 1)) <= w <= week]
    out = {'week': week.isoformat(), 'to': (week + timedelta(days=6)).isoformat(), 'alerts': len(rows), 'stop': stop, 'before': sum(prev.values()) if prev is not None else None, 'carried': carried, 'days': days, 'families': fams, 'answer': reply, 'did': did, 'went_on': went_on,
           'no_restart': no_restart, 'again': again, 'stuck': left, 'blind': round(blind), 'blind_text': minutes(blind) if blind >= BLIND_MIN else None, 'briefs': read, 'trend': trend}
    out['next'] = suggest(out)
    out['title'], out['lines'] = summary(name, out)
    return out


def suggest(d):
    """What to change next week, the most important first. Each one follows from a number on the page."""
    a, out = d['answer'], []

    def add(key, text, why, priority='medium'):
        out.append({'key': key, 'text': text[:200], 'why': why, 'priority': priority})
    if a['missed']:
        add('answer', 'Check who is told first, and that their phone alerts are on', f'{n_of(len(a["missed"]), "alert")} had no answer.', 'high')
    elif a['passed'] >= 2 or (a['middle'] or 0) > ANSWER_MIN:
        add('answer', 'Put somebody who is on site first on the list of people who are told', f'Alerts went to the next person {n_of(a["passed"], "time")}.' if a['passed'] else f'Half of the answers took longer than {ANSWER_MIN} minutes.')
    if d['no_restart']:
        add('restart', 'Do the restart checks before stopped work starts again, and confirm them on the alert', f'{n_of(len(d["no_restart"]), "stopped job")} without confirmed restart checks.', 'high')
    for x in [x for x in d['stuck'] if x['still']][:3]:
        add('gap:' + key_of(f'{x["kind"]}:{x["title"]}'), f'Put right: {x["title"]}', f'{x["why"]}. It stood on {x["days"]} of {n_of(x["of"], "morning brief")}.'.lstrip('. ').replace('..', '.'), 'high' if x['level'] == 'stop' else 'medium')
    for x in d['again'][:3]:
        if x['family'] in AGAIN:
            add(f'again:{x["family"]}', *AGAIN[x['family']])
    if d['went_on']:
        add('went_on', 'Look again at the reasons why work went on during an alert', f'Work went on {n_of(len(d["went_on"]), "time")}.')
    if d['blind'] >= BLIND_MIN and not any(x['key'] == 'again:data' for x in out):
        add('blind', *AGAIN['data'][:1], f'There was no fresh weather data for {minutes(d["blind"])}.')
    if d['briefs']['sent'] >= 3 and d['briefs']['sent'] - d['briefs']['read'] >= 2:
        add('brief', 'Ask the people of the site to open the morning brief and confirm it', f'Nobody confirmed {d["briefs"]["sent"] - d["briefs"]["read"]} of {d["briefs"]["sent"]} briefs.')
    return sorted(out, key=lambda x: x['priority'] != 'high')[:8]


def quiet(d):
    """Nothing to report: no message is sent."""
    return not d['alerts'] and not d['next'] and not d['carried']


def summary(name, d):
    """(title, lines) of the message."""
    a, n = d['answer'], d['alerts']
    head = n_of(n, 'alert') if n else 'no alert'
    tail = f', {len(a["missed"])} not answered' if a['missed'] else ''
    lines = []
    if n:
        t = ', '.join(f'{f["name"]} ({f["n"]})' for f in d['families'][:4])
        lines.append(f'{t}{" and more" if len(d["families"]) > 4 else ""}.' + (f' {n_of(d["stop"], "alert")} suggested to stop work.' if d['stop'] else ''))
    if d['before'] is not None and (n or d['before']):
        lines.append(f'The week before had {n_of(d["before"], "alert")}.')
    if a['answered']:
        lines.append(f'{a["in_time"]} of {n_of(a["answered"], "answer")} came within {ANSWER_MIN} minutes.')
    if a['missed']:
        lines.append(f'{n_of(len(a["missed"]), "alert")} had no answer.')
    if d['again']:
        lines.append('Came back: ' + ', '.join(x['name'] for x in d['again'][:4]) + '.')
    still = [x for x in d['stuck'] if x['still']]
    if still:
        lines.append(f'{n_of(len(still), "point")} stood on the morning brief for {STUCK_DAYS} days or more and {"is" if len(still) == 1 else "are"} still open.')
    if not lines:
        lines.append('No alert was sent in this week.')
    return f'{name}: {head}{tail}'[:200], lines


def report_rows(now, past):
    """Rows for the weekly and monthly project report. now, past: looked-at alerts of the period and since the start."""
    f = (lambda rows, t: str(sum(1 for r in rows if t(r))))
    return [[label, f(now, t), f(past, t)] for label, t in (('Live site alerts', lambda r: True), ('Site alerts that suggested to stop work', lambda r: r['level'] == 'stop'), ('Site alerts without an answer', lambda r: r['state'] in ('missed', 'late')))]
