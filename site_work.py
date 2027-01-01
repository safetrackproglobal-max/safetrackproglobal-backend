"""The planned work of a project site: which activities are due, which permit covers them, and the figures of each site. Pure rules, no database.

An activity belongs to a site only when a person put it there. A name that fits is offered, never applied silently."""
from datetime import timedelta

import hse_planner as hp
import site_watch as sw

LATE_DAYS = 14                  # unfinished work counts as due for this long after its planned end; after that the plan is old, not the work
SOON_DAYS = 3                   # the brief names work that starts within this many days and has no permit
GOOD = ('approved', 'active', 'closed', 'completed', 'in_progress')        # closed today: the work of today had a permit
WAIT = {'draft': 'is a draft', 'in_approval': 'waits for approval', 'submitted': 'waits for approval', 'suspended': 'is suspended', 'rejected': 'was rejected', 'stopped': 'is stopped'}
WATCHED = tuple(k for k in sw.WORKS if k != 'general')


def needs(text):
    """The permit an activity needs, or '' when it needs none."""
    t = ' '.join(str(text or '').split())
    return '' if hp._NO_PERMIT.match(t) else t


def kinds(a):
    return hp.work_types(a['title'], a.get('permit'))


def due(acts, day):
    """(activities for this day, those that start in the next days). Blocked work is not going on, so it is left out."""
    live = [a for a in acts if a['percent'] < 100 and not a.get('blocked') and not a.get('cancelled')]
    return ([a for a in live if a['start'] <= day <= a['end'] + timedelta(days=LATE_DAYS)],
            [a for a in live if day < a['start'] <= day + timedelta(days=SOON_DAYS)])


def covers(permit, a):
    """permit: {type, activity_id}. Linked to this activity, or of the same kind on this site and linked to no other activity."""
    if permit.get('activity_id'):
        return permit['activity_id'] == a['id']
    mine = kinds(a)
    return permit['type'] in mine if mine else permit['type'] == 'general'


def state(a, permits, a_ts, b_ts, now):
    """('ok', permit) | ('wait', permit) | ('none', None) for the shift from a_ts to b_ts. permits: [{name, type, activity_id, status, start, end}] of this site."""
    wait = None
    for p in permits:
        if not covers(p, a) or (p.get('start') is not None and p['start'] >= b_ts) or (p.get('end') is not None and p['end'] <= a_ts and p['status'] != 'active'):
            continue
        if p['status'] in GOOD:
            return 'ok', p
        if p['status'] in WAIT and (wait is None or (p.get('start') or 0) < (wait.get('start') or 0)):
            wait = p
    return ('wait', wait) if wait else ('none', None)


def works(acts, permits, a_ts, b_ts):
    """Planned activities as work for the watch. A kind of work that a permit or lift plan of this site already stands for is not listed twice."""
    out = []
    for a in acts:
        mine = [p for p in permits if covers(p, a)]
        types = [t for t in WATCHED if t in kinds(a)] or ['general']
        for t in types:
            if any(p['type'] == t or (t == 'general' and p.get('activity_id')) for p in mine):
                continue
            out.append({'kind': 'activity', 'ref_id': a['id'], 'name': a['title'], 'title': '', 'type': t, 'start': a_ts, 'end': b_ts, 'running': False, 'over': False, 'gas': None, 'how': 'plan', 'who': [a.get('owner_id')], 'crane': None})
    return out


def missing(acts, permits, a_ts, b_ts, now):
    """Activities of this shift that need a permit and have no approved one: [{id, title, need, text, state, owner_id, percent}]. A permit that waits for approval counts only once its start has passed."""
    out = []
    for a in acts:
        need = needs(a.get('permit'))
        if not need:
            continue
        st, p = state(a, permits, a_ts, b_ts, now)
        if st == 'ok' or (st == 'wait' and p.get('start') is not None and p['start'] > now):
            continue
        out.append({'id': a['id'], 'title': a['title'], 'need': need, 'state': st, 'text': f'{p["name"]} {WAIT[p["status"]]}' if p else 'no permit', 'owner_id': a.get('owner_id'), 'percent': a['percent']})
    return out


def brief_gaps(today, soon, permits, a_ts, b_ts, day):
    """Points for the morning brief. Permits that wait for approval are on the brief already, so only work without any permit is named here."""
    out = []
    for a in today:
        if needs(a.get('permit')) and state(a, permits, a_ts, b_ts, a_ts)[0] == 'none':
            out.append({'level': 'stop', 'title': f'No permit: {a["title"]}', 'why': f'Planned for today and needs: {needs(a["permit"])}. Make the permit, or link the one you have to this activity'})
    for a in soon:
        if needs(a.get('permit')) and not any(covers(p, a) and p['status'] not in ('rejected', 'closed', 'completed') and (p.get('end') is None or p['end'] > b_ts) for p in permits):
            out.append({'level': 'warn', 'title': f'No permit yet: {a["title"]}', 'why': f'Starts {"tomorrow" if (a["start"] - day).days == 1 else "on " + a["start"].strftime("%A %d %B")} and needs: {needs(a["permit"])}'})
    return out


def alert_text(rows):
    """(title, text) of the live alert."""
    n, going = len(rows), [r for r in rows if r['percent'] > 0]
    title = f'No valid permit: {rows[0]["title"]}' if n == 1 else f'{n} planned jobs without a valid permit'
    text = ('This job is planned for today and needs a permit' if n == 1 else f'{n} jobs are planned for today and need a permit') + ', but SafeTrack has no approved one.'
    if going:
        text += ' It has begun already, so people may be working without cover.' if n == 1 else f' {len(going)} of them {"has" if len(going) == 1 else "have"} begun already, so people may be working without cover.'
    return title[:200], text


# ---------------------------------------------------------------------------------------------- sites of a project
def guess(sites, named):
    """The one site whose name stands on the activity, or None. sites: [id]; named(id) -> bool."""
    hit = [i for i in sites if named(i)]
    return hit[0] if len(hit) == 1 else None


def split(sites, acts, today, work_days, days=(), photos=None, costs=None, firms=None):
    """Figures of each site. sites: [{id, name}]. days: [{site_id, day, workers, hours}]. What belongs to no site is in the row with id None, so the rows add up to the project."""
    out = []
    for s in [*sites, {'id': None, 'name': None}]:
        mine, log = [a for a in acts if a.get('site_id') == s['id']], [d for d in days if d['site_id'] == s['id']]
        hours, late = [d['hours'] for d in log if d.get('hours') is not None], [a for a in mine if a['percent'] < 100 and a['end'] < today]
        out.append({'id': s['id'], 'name': s['name'], 'activities': len(mine), 'finished': sum(1 for a in mine if a['percent'] >= 100), 'planned': hp.planned_percent(mine, today, work_days), 'actual': hp.actual_percent(mine, work_days), 'late': len(late),
                    'blocked': sum(1 for a in mine if a.get('blocked') and a['percent'] < 100), 'log_days': len(log), 'hours': round(sum(hours), 1) if hours else None,
                    'photos': (photos or {}).get(s['id'], 0), 'cost': (costs or {}).get(s['id'], 0), 'firms': sorted({(firms or {})[a['contractor_id']] for a in mine if a.get('contractor_id') in (firms or {})})})
    return out


def lines(rows):
    """One line per site for the report of a project."""
    return [f'{r["name"]}: {r["finished"]} of {r["activities"]} activities finished, {r["actual"]:g}% done, {r["planned"]:g}% planned by today, {r["late"]} late, {r["blocked"]} blocked' for r in rows if r['id'] is not None and r['activities']]


def report_rows(sites, days, first, last):
    """Hours of each site for the figures of a report: this period, and since the start."""
    def add(i, lo):
        v = [d['hours'] for d in days if d['site_id'] == i and d.get('hours') is not None and d['day'] <= last and (lo is None or d['day'] >= lo)]
        return f'{sum(v):g}' if v else 'Not recorded'
    return [[f'Hours logged for {s["name"]}', add(s['id'], first), add(s['id'], None)] for s in sites if any(d['site_id'] == s['id'] for d in days)]


def week(acts, log, lo, hi):
    """The work of one site in one week, for the look back. hi is the last day."""
    log = [d for d in log if lo <= d['day'] <= hi]
    hours, people = [d['hours'] for d in log if d.get('hours') is not None], [d['workers'] for d in log if d.get('workers') is not None]
    return {'done': [a['title'] for a in acts if a['percent'] >= 100 and a.get('done_on') and lo <= a['done_on'] <= hi], 'log_days': len(log), 'hours': round(sum(hours), 1) if hours else None, 'most': max(people, default=None),
            'problems': [{'day': d['day'].isoformat(), 'text': d['problems']} for d in log if d.get('problems')][:7]}
