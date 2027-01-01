"""Score of a project site over four weeks, from its own records (pure Python, no database).

The same idea as the Site Safety Index of the company: fixed rules, fixed weights, and no score when the records cover less than 40 % of the
weight. The index looks at places of the company; this score looks at the sites of a project and adds what only they have: how fast alerts
were answered and how the morning briefs went. It measures how a site works, never single people, and it does not predict accidents.
"""
DAYS = 28
MIN_COVERAGE = 40
STEP = 10                       # points of change that count as better or worse
WEAK = 70

# key, name, weight, rule, what to do, tab or page
PARTS = (('answers', 'Alerts answered in time', 20, '100 for an answer within 15 minutes, 50 for a later one, 0 for none. Alerts that were over before 15 minutes do not count.', 'Check who is told first, and that their phone alerts are on.', 'sites'),
         ('briefs', 'Morning brief read', 10, 'Share of the briefs that somebody confirmed.', 'Ask the people of the site to open the brief and confirm it.', 'sites'),
         ('ready', 'Ready before the shift', 10, 'Share of the briefs with nothing marked "fix first".', 'Look at the brief the day before, so that permits and papers are right in the morning.', 'sites'),
         ('permits', 'Permits in order', 15, 'Share of the permits that were not left open past their end and not started against the start checks.', 'Close permits at the end of the shift, and look at why permits were started against the checks.', '/document-management?tab=ptw'),
         ('actions', 'Actions on time', 15, 'Share of the open actions that were not late.', 'Talk to the owners of the late actions and agree a new date.', '/capa'),
         ('inspections', 'Inspections', 15, 'Mean result of the inspections, 10 points less for each critical point that failed.', 'Put the failed points right, the critical ones first.', '/inspections'),
         ('checks', 'Controls in place', 5, 'Share of the controls that were in place in the Ready Checks.', 'Look at the controls that were missing in the Ready Checks.', '/ready-check'),
         ('harm', 'Injuries and damage', 10, '100, 30 less for each serious incident and 10 less for each other one. Near misses take nothing away: reporting them is good.', 'Look into the incidents and check the controls for the same work.', '/incidents'))
NAME = {p[0]: p[1] for p in PARTS}
WEIGHT = {p[0]: p[2] for p in PARTS}


def blank():
    return {'in_time': 0, 'late': 0, 'missed': 0, 'briefs': 0, 'read': 0, 'clean': 0, 'permits': 0, 'permit_bad': 0, 'actions': 0, 'actions_late': 0, 'inspections': [], 'ok': 0, 'controls': 0, 'incidents': 0, 'serious': 0, 'near': 0}


def parts(f):
    """{part: 0 to 100, or None without records}."""
    share = (lambda good, n: 100.0 * good / n if n else None)
    n = f['in_time'] + f['late'] + f['missed']
    out = {'answers': share(f['in_time'] + 0.5 * f['late'], n), 'briefs': share(f['read'], f['briefs']), 'ready': share(f['clean'], f['briefs']), 'permits': share(f['permits'] - f['permit_bad'], f['permits']),
           'actions': share(f['actions'] - f['actions_late'], f['actions']), 'inspections': sum(f['inspections']) / len(f['inspections']) if f['inspections'] else None, 'checks': share(f['ok'], f['controls'])}
    # "no incident" says something only about a site on which people record their work
    out['harm'] = max(0.0, 100.0 - 30 * f['serious'] - 10 * (f['incidents'] - f['serious'])) if f['incidents'] or any(v is not None for v in out.values()) else None
    return {p[0]: round(out[p[0]], 1) if out[p[0]] is not None else None for p in PARTS}


def words(f):
    """The records behind each part, in words."""
    s = (lambda n, one: f'{n} {one}{"" if n == 1 else "s"}')
    n = f['in_time'] + f['late'] + f['missed']
    return {'answers': f'{f["in_time"]} of {s(n, "alert")} in 15 minutes' + (f', {f["missed"]} not answered' if f['missed'] else '') if n else None, 'briefs': f'{f["read"]} of {s(f["briefs"], "brief")}' if f['briefs'] else None,
            'ready': f'{f["clean"]} of {s(f["briefs"], "brief")} with nothing to fix first' if f['briefs'] else None, 'permits': s(f['permits'], 'permit') + (f', {f["permit_bad"]} not in order' if f['permit_bad'] else '') if f['permits'] else None,
            'actions': s(f['actions'], 'open action') + (f', {f["actions_late"]} late' if f['actions_late'] else '') if f['actions'] else None, 'inspections': s(len(f['inspections']), 'inspection') if f['inspections'] else None,
            'checks': f'{f["ok"]} of {s(f["controls"], "control")}' if f['controls'] else None, 'harm': (s(f['incidents'], 'incident') + (f', {f["serious"]} serious' if f['serious'] else '') if f['incidents'] else 'none recorded') + (f'; {s(f["near"], "near miss") if f["near"] == 1 else str(f["near"]) + " near misses"}' if f['near'] else '')}


def score(f):
    """(score or None, coverage in percent, parts)."""
    p = parts(f)
    have = [k for k, v in p.items() if v is not None]
    cov = sum(WEIGHT[k] for k in have)
    return (round(sum(WEIGHT[k] * p[k] for k in have) / cov) if cov >= MIN_COVERAGE else None), cov, p


def site(windows):
    """windows: facts of four-week periods, oldest first, one week apart; the last one ends now. Returns the score with its reasons and the change against the four weeks before."""
    rows = [score(f) for f in windows]
    now, cov, p = rows[-1]
    before = rows[-5][0] if len(rows) >= 5 else None
    change = now - before if now is not None and before is not None else None
    say = words(windows[-1])
    weak = sorted((k for k, v in p.items() if v is not None and v < WEAK), key=lambda k: -WEIGHT[k] * (100 - p[k]))[:3] if now is not None else []
    return {'score': now, 'coverage': cov, 'before': before, 'change': change, 'state': 'no_data' if now is None else 'new' if change is None else 'better' if change >= STEP else 'worse' if change <= -STEP else 'same',
            'parts': {k: {'score': p[k], 'from': say[k] if p[k] is not None else None} for k in p}, 'weak': [{'key': x[0], 'name': x[1], 'text': x[4], 'link': x[5]} for k in weak for x in PARTS if x[0] == k], 'trend': [r[0] for r in rows]}


def order(rows):
    """Sites that need help first; sites without a score last."""
    return sorted(rows, key=lambda r: (r['score'] is None, r['score'] if r['score'] is not None else 0, r['name'].lower()))
