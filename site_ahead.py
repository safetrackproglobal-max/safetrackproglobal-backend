"""The next 7 days of a project site: which day is over a limit, which planned work it hits, and a better day for it (pure Python, no database).

The forecast comes from Open-Meteo, hour by hour. It is compared with the same limits as the live watch. Days 4 to 7 are less certain,
and the caller shows that. A day without forecast is never called good.
"""
from datetime import datetime, timedelta

import site_brief as sb
import site_watch as sw
import weather_safety as ws

DAYS = 7
SURE_DAYS = 3                   # after this the forecast is less certain
GOOD_LIFT_H = 3                 # fewer good hours than this is not offered as a better day
FAMILIES = ('wind', 'thunder', 'rain', 'flood', 'heat', 'fog')
FIELDS = 'temperature_2m,relative_humidity_2m,precipitation,precipitation_probability,weather_code,visibility,wind_speed_10m,wind_gusts_10m'
UNIT = {'wind': 'm/s', 'rain': 'mm in an hour', 'flood': 'mm in the day', 'heat': '°C', 'fog': 'km', 'thunder': ''}


def read(j):
    """Open-Meteo answer (timeformat=unixtime, wind in m/s) -> {at, now, hours} in the form of the live watch, or None. Rain and gusts are given for the hour before, so they move one hour back."""
    hh = (j if isinstance(j, dict) else {}).get('hourly') or {}
    t = hh.get('time') or []

    def g(k, i):
        v = hh.get(k) or []
        return ws._f(v[i]) if i < len(v) and not isinstance(v[i], bool) else None
    rows = []
    for i in range(len(t) - 1):
        wind, gust, vis, code = g('wind_speed_10m', i), g('wind_gusts_10m', i + 1), g('visibility', i), g('weather_code', i)
        top = max((x for x in (wind, gust) if x is not None), default=None)
        rows.append({'ts': int(t[i]), 'temp': g('temperature_2m', i), 'feels': ws.heat_index_c(g('temperature_2m', i), g('relative_humidity_2m', i)), 'wind': wind, 'gust': round(top, 1) if top is not None else None,
                     'rain': g('precipitation', i + 1), 'chance': g('precipitation_probability', i + 1), 'vis': vis / 1000 if vis is not None else None, 'thunder': code in (95, 96, 99)})
    rows = [r for r in rows if r['gust'] is not None]
    return {'at': rows[0]['ts'], 'now': rows[0], 'hours': rows} if len(rows) >= 24 else None


def _clock(ts, tz):
    return datetime.fromtimestamp(ts, tz).strftime('%H:%M')


def _over(family, w, h, own, country):
    """(value, limit) when this hour is over the limit for this kind of work, else None."""
    t = w['type']
    if family == 'wind':
        lim = sw.limit(sw._wind_key(t), own, w.get('crane'), country)
        if h['gust'] is not None and h['gust'] >= lim['value']:
            return h['gust'], lim['value']
        return (h['wind'], lim['mean']) if lim['mean'] and h['wind'] is not None and h['wind'] >= lim['mean'] else None
    if family == 'thunder':
        return (1, None) if h['thunder'] else None
    if family == 'heat':
        lim = sw.limit('heat_confined' if t == 'confined_space' else 'heat', own)['value']
        return (round(h['feels'], 1), lim) if h['feels'] is not None and h['feels'] >= lim else None
    if family == 'rain':
        k = next((x for x in ('rain_low', 'rain') if t in sw.LIMITS[x][6]), None)
        lim = sw.limit(k, own)['value'] if k else None
        return (h['rain'], lim) if lim and h['rain'] is not None and h['rain'] >= lim else None
    return (round(h['vis'], 1), 1) if t == 'lifting' and h['vis'] is not None and h['vis'] < 1 else None        # fog


def one_day(hours, start, end, works, own, country, tz):
    """Dangers of one shift. works: [{kind, ref_id, name, title, type, start, end, crane}]; kind None = the people on site and the usual work."""
    out = []
    for fam in FAMILIES:
        hit, named = [], {}
        if fam == 'flood':
            total = round(sum(h['rain'] or 0 for h in hours), 1)
            lim = sw.limit('flood_mm', own)['value']
            if total >= lim:
                hit = [(start, total, lim), (end - 3600, total, lim)]
                named = {(w['kind'], w['ref_id']): w for w in works if w['kind']}
        else:
            for w in works:
                a, b = max(start, w['start'] or start), min(end, w['end'] or end)
                for h in hours:
                    if h['ts'] < b and h['ts'] + 3600 > a:
                        x = _over(fam, w, h, own, country)
                        if x:
                            hit.append((max(h['ts'], a), *x))
                            if w['kind']:
                                named[(w['kind'], w['ref_id'])] = w
        if hit:
            best = min if fam == 'fog' else max
            first, last = min(x[0] for x in hit), min(end, max(x[0] for x in hit) + 3600)
            out.append({'family': fam, 'name': sw.NAMES[fam], 'from': _clock(first, tz), 'to': _clock(last, tz), 'value': best(x[1] for x in hit) if fam != 'thunder' else None, 'limit': min((x[2] for x in hit if x[2] is not None), default=None), 'unit': UNIT[fam],
                        'works': [{k: w.get(k) for k in ('kind', 'ref_id', 'name', 'title', 'type')} for w in named.values()]})
    return out


def build(wx, now, tz, shift, usual, works_of, own=None, country=''):
    """wx: read() or None. shift: (from, to, days, always). usual: kinds of work that are always watched here. works_of(start, end, working) -> planned work of that day.
    Returns {'days': [...], 'moves': [...], 'lift_days': [...]} or None without a forecast."""
    if not wx:
        return None
    h_from, h_to, wdays, always = shift
    local = datetime.fromtimestamp(now, tz).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    days, seen = [], {}
    at = (lambda d: d.replace(tzinfo=tz).timestamp())
    for i in range(1, DAYS + 1):
        d = local + timedelta(days=i)
        a, b = (0, 1440) if always else (sw._hm(h_from), sw._hm(h_to))
        length = (b - a) % 1440 or 1440
        s, e = at(d + timedelta(minutes=a)), at(d + timedelta(minutes=a + length))
        working = always or str(d.weekday()) in (wdays or '')
        planned = works_of(s, e, working)
        hours = [h for h in wx['hours'] if h['ts'] + 3600 > s and h['ts'] < e]
        known = len(hours) >= max(1, (e - s) / 3600 - 1)
        row = {'date': d.date().isoformat(), 'working': working, 'sure': i <= SURE_DAYS, 'known': known, 'from': _clock(s, tz), 'to': _clock(e, tz), 'planned': len({(w['kind'], w['ref_id']) for w in planned}), 'dangers': [], 'lift': None,
               'gust': None, 'feels': None, 'rain': None, 'thunder': False}
        days.append(row)
        if not known or not (working or planned):
            continue
        vals = (lambda k: [h[k] for h in hours if h[k] is not None])
        row.update(gust=max(vals('gust'), default=None), feels=round(max(vals('feels')), 1) if vals('feels') else None, rain=round(sum(vals('rain')), 1) if vals('rain') else None, thunder=any(h['thunder'] for h in hours))
        base = [{'kind': None, 'ref_id': None, 'name': '', 'title': '', 'type': t, 'start': None, 'end': None} for t in dict.fromkeys(['general', *usual])] if working else []
        row['dangers'] = one_day(hours, s, e, base + planned, own, country, tz)
        if 'lifting' in usual or any(w['type'] == 'lifting' for w in planned):
            lim = sw.limit('wind_lifting', own, min([w['crane'] for w in planned if w.get('crane')], default=None), country)
            good = sb.lifting_hours(hours, s, e, lim)['good']
            row['lift'] = {'hours': round(sum(g['to'] - g['from'] for g in good) / 3600, 1), 'good': [[_clock(g['from'], tz), _clock(g['to'], tz)] for g in good[:3]], 'limit': lim['value']}
        for w in planned:
            seen.setdefault((w['kind'], w['ref_id']), []).append((i - 1, w))
    return {'days': days, 'moves': moves(days, seen, wx, own, country, tz, at), 'lift_days': [x['date'] for x in sorted((x for x in days if x['lift'] and x['working'] and x['lift']['hours'] >= GOOD_LIFT_H), key=lambda x: (-x['lift']['hours'], x['date']))[:3]]}


def moves(days, seen, wx, own, country, tz, at):
    """Planned work that is hit, and the nearest working day in the forecast on which the same work stays under the limits. Work over several days gets no other day, only the days that are hit."""
    out = []
    for key, on in seen.items():
        bad = [(i, w, [x['name'] for x in days[i]['dangers'] if any((y['kind'], y['ref_id']) == key for y in x['works'])]) for i, w in on]
        bad = [x for x in bad if x[2]]
        if not bad:
            continue
        i, w, why = bad[0]
        better = None
        if len(on) == 1:
            kinds = [x for j, x in on]
            for j in sorted((j for j in range(len(days)) if j != i), key=lambda j: (abs(j - i), j)):
                d = days[j]
                if not (d['working'] and d['known']):
                    continue
                s = at(datetime.strptime(d['date'] + d['from'], '%Y-%m-%d%H:%M'))
                e = at(datetime.strptime(d['date'] + d['to'], '%Y-%m-%d%H:%M'))
                e += 86400 if e <= s else 0
                hours = [h for h in wx['hours'] if h['ts'] + 3600 > s and h['ts'] < e]
                if not one_day(hours, s, e, [{**x, 'start': None, 'end': None} for x in kinds], own, country, tz):
                    better = d['date']
                    break
        out.append({'kind': key[0], 'ref_id': key[1], 'name': w['name'], 'title': w.get('title') or '', 'dates': [days[x[0]]['date'] for x in bad], 'why': list(dict.fromkeys(n for x in bad for n in x[2])), 'sure': days[i]['sure'], 'better': better})
    return sorted(out, key=lambda x: x['dates'][0])


def line(d):
    """One sentence for the morning brief, or None when no planned work is hit."""
    if not d or not d['moves']:
        return None
    day = (lambda s: datetime.strptime(s, '%Y-%m-%d').strftime('%A'))
    bits = [f'{x["name"]}: {" and ".join(x["why"]).lower()} {"on" if x["sure"] else "possible on"} {day(x["dates"][0])}' + (f', {day(x["better"])} looks better' if x['better'] else '') for x in d['moves'][:3]]
    return 'Coming days: ' + '; '.join(bits) + ('.' if len(d['moves']) <= 3 else f'; and {len(d["moves"]) - 3} more.')
