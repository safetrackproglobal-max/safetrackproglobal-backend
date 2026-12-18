"""Construction part 3 rules (2026-12-18), pure functions so they can be tested without the app.

1. Heat stress: hourly work / rest / water plan from WBGT (measured on site, or estimated from the forecast),
   acclimatisation of new and returning workers, Gulf midday bans (weather_safety.MIDDAY_RULES).
   - WBGT limits: ACGIH screening values for ACCLIMATISED workers as printed in the OSHA Technical Manual,
     Section III Chapter 4 (deg C WBGT; light / moderate / heavy work). The current ACGIH TLV booklet is the
     reference; companies can change the values. Not-yet-acclimatised workers follow the acclimatisation schedule.
   - Forecast WBGT is the Australian BoM shade estimate plus a planning allowance for direct sun. It is an
     estimate: decisions near a limit need a WBGT meter reading on site.
   - Acclimatisation (OSHA "rule of 20 %", NIOSH 2017-124): new workers 20/40/60/80/100 % of the normal time in
     the heat on days 1-5; workers returning to the same job 50/60/80/100 % on days 1-4.
   - Water: about 1 cup (250 ml) every 15-20 minutes during work in the heat; not more than about 1.4 l per hour
     (NIOSH).
2. Temporary electrical: inspection and test intervals for tools, leads, RCD/GFCI devices, distribution boards,
   generators and lighting. Two policies:
   - us_aegcp: OSHA 29 CFR 1926.404(b)(1)(iii) assured equipment grounding conductor programme: visual check
     each day before use; continuity and grounding tests before first use, after repair, after damage and at
     least every 3 months (6 months for fixed cord sets not exposed to damage); tests must be recorded.
   - uk_hse: HSE INDG236 suggested intervals for construction sites (110 V): user check weekly, formal visual
     inspection monthly, combined inspection and test every 3 months; IET Guidance Note 3: temporary
     construction installations inspected every 3 months.
   - RCD trip test: general-purpose RCD must trip within 300 ms at its rated residual current (IEC 61008/61009).
3. Trade clash / work zones: activities with area, level, dates and hazard flags; overlapping activities in the
   same area are checked for work above others, lifts over people, hot work near combustibles or confined
   spaces, plant near excavations or people, dust and noise.
4. Demolition: start gate = engineering survey (OSHA 1926.850(a)), asbestos survey and removal with clearance
   (OSHA 1926.1101 / UK CAR 2012), services isolated (1926.850(c)), method statement and exclusion zone.
"""
from datetime import date, datetime, timedelta

# ------------------------------------------------------------------------------------------------ heat
WORKLOADS = {'light': 'Light (e.g. sitting or standing, light hand work, driving)',
             'moderate': 'Moderate (e.g. walking with moderate lifting, steel fixing, scaffolding)',
             'heavy': 'Heavy (e.g. shovelling, carrying heavy loads, hand digging)'}
# regimen -> (light, moderate, heavy) WBGT limit in deg C, acclimatised workers
HEAT_TLV = [('continuous', 30.0, 26.7, 25.0), ('75/25', 30.6, 28.0, 25.9), ('50/50', 31.4, 29.4, 27.9), ('25/75', 32.2, 31.1, 30.0)]
REST_MIN = {'continuous': 0, '75/25': 15, '50/50': 30, '25/75': 45, 'stop': 60}
REGIMEN_TEXT = {'continuous': 'Normal work with water breaks', '75/25': '45 min work, 15 min rest each hour',
                '50/50': '30 min work, 30 min rest each hour', '25/75': '15 min work, 45 min rest each hour',
                'stop': 'Stop work in the heat (only emergency work with special controls)'}
SUN_ALLOWANCE_C = 2.0
ACCLIM = {'new': [20, 40, 60, 80, 100], 'returning': [50, 60, 80, 100]}
WATER_TEXT = ('Drink about 1 cup (250 ml) of cool water every 15-20 minutes, even when not thirsty. '
              'Do not drink more than about 1.4 litres an hour. For long sweaty shifts add electrolytes.')
HEAT_SOURCE = ('ACGIH screening values for acclimatised workers (OSHA Technical Manual Sec. III Ch. 4); '
               'acclimatisation: OSHA rule of 20 % and NIOSH 2017-124. Check the current ACGIH TLV and local law.')
WELFARE_CHECK = [('water', 'Cool drinking water at each work area, enough for everyone'),
                 ('shade', 'Shaded or cooled rest area near the work'),
                 ('cooling', 'Cooling available (fans, misting, cooling vests or a cool room)'),
                 ('buddy', 'Buddy system: workers watch each other for signs of heat illness'),
                 ('firstaid', 'First aider knows heat stroke first aid; ice or cold water ready'),
                 ('schedule', 'Heavy work moved to the cooler hours'),
                 ('newworkers', 'New and returning workers on their reduced schedule')]


def heat_limits(custom=None):
    """[(regimen, {workload: limit})] with optional company overrides {regimen: {workload: value}}."""
    out = []
    for reg, l, m, h in HEAT_TLV:
        lim = {'light': l, 'moderate': m, 'heavy': h}
        for wl, v in ((custom or {}).get(reg) or {}).items():
            try:
                if wl in lim and v is not None:
                    lim[wl] = float(v)
            except (TypeError, ValueError):
                pass
        out.append((reg, lim))
    return out


def regimen(wbgt, workload, limits=None):
    """Work/rest regimen for an acclimatised worker. Returns 'continuous' | '75/25' | '50/50' | '25/75' | 'stop' or None."""
    if wbgt is None or workload not in WORKLOADS:
        return None
    for reg, lim in (limits or heat_limits()):
        if wbgt <= lim[workload]:
            return reg
    return 'stop'


def wbgt_shade_estimate(t_c, rh):
    """Australian Bureau of Meteorology approximation of WBGT in shade (moderate wind)."""
    import math
    if t_c is None or rh is None:
        return None
    e = rh / 100.0 * 6.105 * math.exp(17.27 * t_c / (237.7 + t_c))
    return round(0.567 * t_c + 0.393 * e + 3.94, 1)


def _in_window(md, start, end):
    return start <= md <= end


def midday_ban(rules, when):
    """rules = (name, (m, d) start, (m, d) end, 'HH:MM-HH:MM', text) from weather_safety.MIDDAY_RULES. when: local datetime."""
    if not rules or when is None:
        return None
    name, s, e, hours, text = rules
    if not _in_window((when.month, when.day), s, e):
        return None
    h1, h2 = hours.split('-')
    t = when.strftime('%H:%M')
    return {'country': name, 'hours': hours, 'text': text} if h1 <= t < h2 else None


def hour_plan(hours, workload, limits=None, sun_allowance=SUN_ALLOWANCE_C, rules=None, measured=None, outdoor=True, wbgt_stop=None):
    """hours: [{'time': 'YYYY-MM-DD HH:MM', 'temp_c', 'humidity', 'is_day', 'cloud', 'uv'}] (WeatherAPI hourly).
    measured: {'hour': 'YYYY-MM-DD HH', 'wbgt': float} replaces the estimate for that hour.
    wbgt_stop: legal WBGT stop value (e.g. 32.1 in Qatar), stop when the WBGT reaches it.
    Returns rows with the WBGT used, its source, the regimen, rest minutes and the reason."""
    rows = []
    for h in hours or []:
        t, rh = h.get('temp_c'), h.get('humidity')
        est = wbgt_shade_estimate(t, rh)
        sunny = outdoor and bool(h.get('is_day')) and ((h.get('cloud') or 0) < 60 or (h.get('uv') or 0) >= 3)
        w, src = (round(est + (sun_allowance if sunny else 0), 1) if est is not None else None), ('forecast, sun' if sunny else 'forecast, shade')
        key = str(h.get('time') or '')[:13]
        if measured and measured.get('hour') == key and measured.get('wbgt') is not None:
            w, src = float(measured['wbgt']), 'measured'
        reg = regimen(w, workload, limits)
        why = None
        try:
            when = datetime.strptime(str(h.get('time'))[:16], '%Y-%m-%d %H:%M')
        except (TypeError, ValueError):
            when = None
        ban = midday_ban(rules, when) if outdoor else None
        if ban:
            reg, why = 'stop', f"{ban['country']}: no outdoor work {ban['hours']} in this period"
        elif outdoor and wbgt_stop is not None and w is not None and w >= wbgt_stop:
            reg, why = 'stop', f'WBGT {w} C is at or above the legal stop value {wbgt_stop} C'
        elif reg == 'stop':
            why = f'WBGT {w} C is above the {workload} work limit for a 15/45 work/rest cycle'
        rows.append({'time': h.get('time'), 'wbgt': w, 'source': src, 'temp_c': t, 'humidity': rh, 'regimen': reg,
                     'rest_min': REST_MIN.get(reg) if reg else None, 'text': REGIMEN_TEXT.get(reg) if reg else None, 'why': why})
    return rows


def acclim_today(kind, start, today, shift_hours=8.0):
    """Allowed share of the normal time in the heat today. kind 'new' | 'returning'. None when fully acclimatised."""
    steps = ACCLIM.get(kind)
    if not steps or not start or not today:
        return None
    n = (today - start).days
    if n < 0:
        return {'day': 0, 'pct': 0, 'minutes': 0, 'text': 'Not started yet'}
    if n >= len(steps):
        return None
    pct = steps[n]
    mins = int(round(shift_hours * 60 * pct / 100))
    return {'day': n + 1, 'of': len(steps), 'pct': pct, 'minutes': mins,
            'text': f'Day {n + 1} of {len(steps)}: up to {pct} % of the normal time in the heat (about {mins // 60} h {mins % 60:02d} min)'}


# ------------------------------------------------------------------------------------------------ temporary electrical
ELEC_KINDS = {'tool': 'Portable power tool', 'lead': 'Extension lead / cord set', 'rcd': 'RCD / GFCI device', 'board': 'Distribution board / temporary panel',
              'generator': 'Generator', 'lighting': 'Temporary lighting', 'transformer': '110 V transformer'}
ELEC_TESTS = {'user': 'User check before use', 'visual': 'Formal visual inspection', 'test': 'Inspection and test (continuity, earth / grounding, insulation)',
              'button': 'RCD / GFCI test button', 'trip': 'RCD trip time test', 'inspection': 'Installation inspection'}
# policy -> kind -> {test: interval days}. The formal test ('test', 'trip', 'inspection') decides "do not use".
ELEC_POLICY = {
    'us_aegcp': {'tool': {'visual': 1, 'test': 90}, 'lead': {'visual': 1, 'test': 90}, 'generator': {'visual': 1, 'test': 90},
                 'lighting': {'visual': 1, 'test': 90}, 'transformer': {'visual': 1, 'test': 90}, 'rcd': {'button': 1, 'trip': 90},
                 'board': {'visual': 1, 'inspection': 90}},
    'uk_hse': {'tool': {'user': 7, 'visual': 30, 'test': 90}, 'lead': {'user': 7, 'visual': 30, 'test': 90}, 'transformer': {'user': 7, 'visual': 30, 'test': 90},
               'generator': {'user': 7, 'visual': 30, 'test': 90}, 'lighting': {'user': 7, 'visual': 30, 'test': 90},
               'rcd': {'button': 1, 'trip': 90}, 'board': {'visual': 7, 'inspection': 90}},
}
ELEC_FORMAL = ('test', 'trip', 'inspection')
ELEC_POLICY_TEXT = {
    'us_aegcp': 'OSHA 1926.404(b)(1)(iii) assured equipment grounding: visual check each day before use; tests before first use, after repair '
                'and at least every 3 months (6 months for fixed cord sets not exposed to damage); keep a record of each test.',
    'uk_hse': 'HSE INDG236 (construction, 110 V): user check weekly, formal visual inspection monthly, inspection and test every 3 months; '
              'temporary installations inspected every 3 months (IET Guidance Note 3).'}
RCD_MAX_TRIP_MS = 300
# common quarterly colour code (practice, not a legal requirement)
QUARTER_COLOURS = {1: 'white', 2: 'green', 3: 'red', 4: 'orange'}


def elec_intervals(policy, kind, protected_cord=False):
    iv = dict((ELEC_POLICY.get(policy) or ELEC_POLICY['us_aegcp']).get(kind) or {})
    if policy == 'us_aegcp' and kind == 'lead' and protected_cord:
        iv['test'] = 180
    return iv


def elec_state(policy, kind, last, today, protected_cord=False):
    """last: {test_type: (date, result)}. Returns (state, text, due list). red = do not use."""
    iv = elec_intervals(policy, kind, protected_cord)
    due, state, text = [], 'green', 'In date'
    formal = [k for k in iv if k in ELEC_FORMAL]
    for k, days in iv.items():
        d, res = (last or {}).get(k, (None, None))
        nxt = d + timedelta(days=days) if d else None
        due.append({'test': k, 'name': ELEC_TESTS[k], 'every_days': days, 'last': d.isoformat() if d else None, 'result': res,
                    'next': nxt.isoformat() if nxt else None, 'overdue': (nxt is None) or nxt < today})
        if res == 'fail':
            return 'red', f'{ELEC_TESTS[k]} failed: do not use, tag out and repair or remove', due
    for x in due:
        if x['test'] in formal and x['overdue']:
            state, text = 'red', ('Never tested: do not use until tested' if not x['last'] else f"{x['name']} overdue since {x['next']}: do not use")
    if state == 'green':
        for x in due:
            if x['overdue']:
                state, text = 'amber', f"{x['name']} due"
            elif x['test'] in formal and x['next'] and date.fromisoformat(x['next']) <= today + timedelta(days=7):
                state, text = 'amber', f"{x['name']} due by {x['next']}"
    return state, text, due


def rcd_trip_result(trip_ms, max_ms=RCD_MAX_TRIP_MS):
    try:
        v = float(trip_ms)
    except (TypeError, ValueError):
        return None
    return 'pass' if 0 < v <= max_ms else 'fail'


def quarter_colour(d, colours=None):
    q = (d.month - 1) // 3 + 1
    return (colours or QUARTER_COLOURS).get(q)


# ------------------------------------------------------------------------------------------------ trade clash
ACT_FLAGS = {'overhead': 'Work above others / at height (things can fall)', 'lifting': 'Crane or hoist lifts',
             'hot_work': 'Hot work (welding, cutting, grinding)', 'combustibles': 'Combustible materials stored or used',
             'excavation': 'Excavation or trench open', 'plant': 'Moving plant or vehicles', 'dust': 'Dusty work (silica, cutting, breaking)',
             'noise': 'Very noisy work', 'confined': 'Confined space entry', 'electrical': 'Live electrical work or testing'}


def _overlap(a, b):
    s, e = max(a['start'], b['start']), min(a['end'], b['end'])
    return (s, e) if s <= e else None


def _same_area(a, b):
    return (a.get('area') or '').strip().lower() == (b.get('area') or '').strip().lower() and (a.get('area') or '').strip() != ''


def pair_clashes(a, b):
    """a, b: {'id', 'area', 'level' (int), 'start' (date), 'end' (date), 'flags': set, 'people': int, 'name'}. Returns [(level, text)]."""
    out = []
    if not _same_area(a, b) or not _overlap(a, b):
        return out
    fa, fb = set(a.get('flags') or ()), set(b.get('flags') or ())
    la, lb = int(a.get('level') or 0), int(b.get('level') or 0)
    for x, y, fx, fy, lx, ly in ((a, b, fa, fb, la, lb), (b, a, fb, fa, lb, la)):
        if 'overhead' in fx and lx > ly:
            out.append(('stop', f"{x['name']} works above {y['name']} (level {lx} over level {ly}): keep the area below clear or fit a protection deck / fans, "
                                "and tether tools and materials."))
        if 'lifting' in fx and y.get('people', 1):
            out.append(('stop', f"Lifts for {x['name']} pass over {y['name']}: never lift over people; set an exclusion zone under the load path or resequence."))
        if 'hot_work' in fx and 'combustibles' in fy and abs(lx - ly) <= 1:
            out.append(('stop', f"Hot work by {x['name']} next to combustibles of {y['name']}: remove or protect combustibles (at least 11 m / 35 ft), fire watch, "
                                "hot work permit."))
        if 'hot_work' in fx and 'confined' in fy:
            out.append(('stop', f"Hot work by {x['name']} near the confined space entry of {y['name']}: fumes and oxygen depletion; separate in time or place."))
        if 'excavation' in fx and 'plant' in fy:
            out.append(('warn', f"Plant of {y['name']} near the excavation of {x['name']}: keep plant back from the edge (stop blocks), protect the edge."))
        if 'plant' in fx and 'plant' not in fy and lx == ly:
            out.append(('warn', f"Moving plant of {x['name']} in the same area as {y['name']}: separate people and plant (barriers, banksman, walkways)."))
        if 'dust' in fx and lx == ly:
            out.append(('warn', f"Dust from {x['name']} reaches {y['name']}: use wet cutting / extraction and keep other trades out of the dust."))
        if 'noise' in fx and lx == ly:
            out.append(('warn', f"Noise from {x['name']} affects {y['name']}: hearing protection zone or resequence."))
        if 'electrical' in fx and lx == ly and 'electrical' not in fy:
            out.append(('warn', f"Live electrical work by {x['name']} in the area of {y['name']}: barrier the work area; isolate where possible."))
    seen, res = set(), []
    for lv, t in out:
        if t not in seen:
            seen.add(t); res.append((lv, t))
    return res


def clashes(acts):
    """All clashes between overlapping activities. [{'a', 'b', 'level', 'text', 'from', 'to'}] stops first."""
    res = []
    for i in range(len(acts)):
        for j in range(i + 1, len(acts)):
            a, b = acts[i], acts[j]
            ov = _overlap(a, b) if _same_area(a, b) else None
            if not ov:
                continue
            for lv, t in pair_clashes(a, b):
                res.append({'a': a['id'], 'b': b['id'], 'level': lv, 'text': t, 'from': ov[0].isoformat(), 'to': ov[1].isoformat()})
    res.sort(key=lambda c: (0 if c['level'] == 'stop' else 1, c['from']))
    return res


# ------------------------------------------------------------------------------------------------ demolition
SERVICES = {'electric': 'Electricity', 'gas': 'Gas', 'water': 'Water', 'sewer': 'Sewer / drainage', 'telecom': 'Telecom / data', 'other': 'Other services'}
SERVICE_STATES = {'isolated': 'Isolated and proved dead / capped', 'not_present': 'Not present', 'live': 'Still live', 'unknown': 'Not checked'}
DEMO_METHODS = {'hand': 'By hand', 'machine': 'Machine (high reach, excavator)', 'pull': 'Deliberate collapse / pulling', 'explosive': 'Explosives',
                'soft_strip': 'Soft strip only', 'partial': 'Partial demolition / alteration'}
ASB_STATUS = {'suspected': 'Suspected (sample pending)', 'confirmed': 'Confirmed asbestos', 'none': 'Sampled: no asbestos', 'removed': 'Removed (waiting for clearance)',
              'cleared': 'Removed and clearance certificate issued'}


def demo_problems(job, asbestos_items):
    """job: dict with engineering_survey, asbestos_survey ('done' | 'not_required' | ''), asbestos_not_required_reason, services
    {key: state}, method, method_statement, exclusion_m. asbestos_items: [{'status', 'location', 'material'}]."""
    p = []
    if not job.get('engineering_survey'):
        p.append('Engineering survey of the structure not recorded (OSHA 1926.850(a)): a competent person checks the condition of the structure '
                 'and the risk of unplanned collapse before work starts.')
    a = job.get('asbestos_survey') or ''
    if a not in ('done', 'not_required'):
        p.append('Asbestos demolition / refurbishment survey not done: survey before any demolition or refurbishment (OSHA 1926.1101; UK CAR 2012 reg. 5).')
    if a == 'not_required' and len((job.get('asbestos_not_required_reason') or '').strip()) < 10:
        p.append('Say why no asbestos survey is needed (for example the building date and the evidence).')
    for x in asbestos_items or []:
        if x.get('status') in ('suspected', 'confirmed'):
            p.append(f"Asbestos {x.get('material') or ''} at {x.get('location') or '?'} is {ASB_STATUS.get(x.get('status'), '').lower()}: remove it "
                     "(licensed contractor where required) before demolition in that area.")
        elif x.get('status') == 'removed':
            p.append(f"Asbestos at {x.get('location') or '?'} removed but no clearance certificate yet (4-stage clearance / air test).")
    sv = job.get('services') or {}
    for k, name in SERVICES.items():
        if k == 'other':
            continue
        if sv.get(k) not in ('isolated', 'not_present'):
            p.append(f'{name}: not confirmed isolated or absent (OSHA 1926.850(c)): get the utility or a competent person to isolate and prove.')
    if len((job.get('method_statement') or '').strip()) < 3:
        p.append('Method statement / demolition plan reference missing.')
    try:
        ex = float(job.get('exclusion_m') or 0)
    except (TypeError, ValueError):
        ex = 0
    if ex <= 0:
        p.append('Exclusion zone not set: set the distance and how it is controlled (fencing, banksman, signs).')
    if job.get('method') == 'explosive' and not job.get('specialist'):
        p.append('Explosive demolition needs a licensed specialist and a separate blast plan (OSHA 1926.900; local permits).')
    return p


# ================================================================================================ PART 4 (2026-12-18)
# High-risk construction work that needs a SWMS (model WHS Regulations r. 291, 18 activities).
HRCW = [('fall', 'Risk of a person falling more than 2 m'), ('telecom', 'Work on a telecommunication tower'),
        ('demolition', 'Demolition of an element that is load-bearing or related to the physical integrity of the structure'),
        ('asbestos', 'Likely to involve disturbing asbestos'), ('temp_support', 'Structural alterations or repairs that need temporary support'),
        ('confined', 'Work in or near a confined space'), ('trench', 'Work in or near a shaft or trench deeper than 1.5 m, or a tunnel'),
        ('explosives', 'Use of explosives'), ('gas_mains', 'Work on or near pressurised gas distribution mains or piping'),
        ('chemical_lines', 'Work on or near chemical, fuel or refrigerant lines'), ('electrical', 'Work on or near energised electrical installations or services'),
        ('atmosphere', 'Work in an area that may have a contaminated or flammable atmosphere'), ('tilt_up', 'Tilt-up or precast concrete elements'),
        ('traffic', 'Work on, in or next to a road, railway, shipping lane or other traffic corridor in use'),
        ('mobile_plant', 'Work in an area with movement of powered mobile plant'), ('temperature', 'Work in areas with artificial extremes of temperature'),
        ('water', 'Work in or near water or other liquid with a risk of drowning'), ('diving', 'Diving work')]
HRCW_SOURCE = 'Model WHS Regulations r. 291 (high risk construction work) and r. 299-303 (SWMS). Other countries: use as a method statement.'

# Country legal packs: items with a trigger on the project facts. Facts: days, peak_workers, person_days, value (local currency),
# contractors, high_risk, height, demolition, accommodation, public_project. Thresholds checked 2026-12-18; laws change: check locally.
LEGAL_PACKS = {
    'uk': {'name': 'United Kingdom (CDM 2015)', 'currency': 'GBP', 'items': [
        ('pci', 'Pre-construction information to designers and contractors', 'Client', 'CDM reg. 4', None),
        ('appoint', 'Principal designer and principal contractor appointed in writing', 'Client', 'CDM reg. 5', ('contractors', '>', 1)),
        ('f10', 'Notify HSE (F10) before the construction phase', 'Client', 'CDM reg. 6: more than 30 working days with more than 20 workers at once, or more than 500 person-days',
         ('or', ('and', ('days', '>', 30), ('peak_workers', '>', 20)), ('person_days', '>', 500))),
        ('cpp', 'Construction phase plan before the construction phase starts', 'Principal contractor / contractor', 'CDM reg. 12(1) and 15(2)', None),
        ('hsfile', 'Health and safety file, handed to the client at the end', 'Principal designer', 'CDM reg. 12(5)', ('contractors', '>', 1)),
        ('induction', 'Site induction for every worker', 'Principal contractor / contractor', 'CDM reg. 13(4)(b) and 15(7)', None),
        ('welfare', 'Welfare facilities from the start (toilets, washing, drinking water, rest area)', 'Contractors', 'CDM Schedule 2', None)]},
    'australia': {'name': 'Australia (model WHS laws)', 'currency': 'AUD', 'items': [
        ('white_card', 'General construction induction (White Card) for every worker', 'Every PCBU', 'WHS Regulations r. 316-317', None),
        ('swms', 'SWMS for each high-risk construction work activity, before the work starts', 'PCBU doing the work', 'WHS Regulations r. 299', ('high_risk', '=', True)),
        ('whs_plan', 'WHS management plan by the principal contractor', 'Principal contractor', 'WHS Regulations r. 309: construction project of $250,000 or more',
         ('value', '>=', 250000)),
        ('site_induction', 'Site-specific induction', 'Principal contractor', 'Code of Practice: Construction Work', None),
        ('asbestos', 'Asbestos identified before demolition or refurbishment', 'Person with management or control', 'WHS Regulations r. 422', ('demolition', '=', True)),
        ('psychosocial', 'Psychosocial risks managed (job demands, control, support, bullying, harassment)', 'PCBU', 'WHS Regulations r. 55A-55D', None)]},
    'south_africa': {'name': 'South Africa (Construction Regulations 2014)', 'currency': 'ZAR', 'items': [
        ('baseline', 'Baseline risk assessment', 'Client', 'CR 2014 reg. 5(1)(a)', None),
        ('spec', 'Health and safety specification', 'Client', 'CR 2014 reg. 5(1)(b)', None),
        ('permit', 'Construction work permit from the provincial director before work starts', 'Client',
         'CR 2014 reg. 3 as amended 2018: more than 365 days, more than 3 600 person-days (some copies read 3 800), or above R13 million / CIDB grade 7',
         ('or', ('days', '>', 365), ('person_days', '>', 3600), ('value', '>', 13000000))),
        ('plan', 'Contractor health and safety plan, approved by the client', 'Contractor', 'CR 2014 reg. 7(1)(a)', None),
        ('file', 'Health and safety file kept on site', 'Contractor', 'CR 2014 reg. 7(1)(b)', None),
        ('fpp', 'Fall protection plan by a competent person', 'Contractor', 'CR 2014 reg. 10', ('height', '=', True))]},
    'singapore': {'name': 'Singapore (WSH Act)', 'currency': 'SGD', 'items': [
        ('risk', 'Risk assessments for all work activities', 'Employer / principal', 'WSH (Risk Management) Regulations', None),
        ('dfs', 'Design for Safety register', 'Developer / designer / contractor', 'WSH (Design for Safety) Regulations 2015: contract sum S$10 million or more (check)',
         ('value', '>=', 10000000)),
        ('eptw', 'Electronic permit to work and vehicle safety technology', 'Main contractor', 'Public sector projects of S$3 million or more (MOM / BCA circular, 1 Apr 2024)',
         ('and', ('public_project', '=', True), ('value', '>=', 3000000)))]},
    'brazil': {'name': 'Brazil (NR-18)', 'currency': 'BRL', 'items': [
        ('pgr', 'Site risk management programme (PGR), updated at each stage of the work', 'Construction company', 'NR-18 with NR-01', None),
        ('inventory', 'Each contracted firm gives its risk inventory for the site PGR', 'Contracted firms', 'NR-18', ('contractors', '>', 1)),
        ('collective', 'Collective protection projects by a legally qualified professional', 'Construction company', 'NR-18', ('height', '=', True))]},
    'india': {'name': 'India (BOCW Act 1996)', 'currency': 'INR', 'items': [
        ('register', 'Register the establishment with the registering officer', 'Employer', 'BOCW Act s. 7: establishments employing 10 or more building workers',
         ('peak_workers', '>=', 10)),
        ('committee', 'Safety committee and safety officers', 'Employer', 'BOCW Central Rules 1998 (check the state rules for numbers)', ('peak_workers', '>=', 500)),
        ('welfare', 'Drinking water, latrines, canteen, first aid and shelters', 'Employer', 'BOCW Act ss. 32-37', None)]},
    'qatar': {'name': 'Qatar', 'currency': 'QAR', 'items': [
        ('heat', 'Heat stress measures: midday ban 1 Jun - 15 Sep 10:00-15:30, WBGT stop 32.1 C, training, water, shade', 'Employer',
         'Ministerial Decision No. 17 of 2021', None),
        ('housing', 'Worker accommodation: at least 4 m2 per worker, at most 4 per room (permanent housing)', 'Employer', 'Law No. 17 of 2005',
         ('accommodation', '=', True))]},
    'us': {'name': 'United States (OSHA 29 CFR 1926)', 'currency': 'USD', 'items': [
        ('program', 'Accident prevention programme with frequent inspections by competent persons', 'Employer', '1926.20(b)', None),
        ('hazcom', 'Written hazard communication programme and safety data sheets', 'Employer', '1926.59 / 1910.1200', None),
        ('fall', 'Fall protection at 6 ft and above; training by a competent person', 'Employer', '1926.501 and 1926.503', ('height', '=', True)),
        ('excavation', 'Competent person inspects excavations daily; protective systems at 5 ft and deeper', 'Employer', '1926.651-652', None)]},
}


def _cond(c, f):
    if c is None:
        return True
    op = c[0]
    if op in ('and', 'or'):
        r = [_cond(x, f) for x in c[1:]]
        return all(r) if op == 'and' else any(r)
    k, rel, v = c
    x = f.get(k)
    if rel == '=':
        return bool(x) == bool(v)
    try:
        x = float(x or 0)
    except (TypeError, ValueError):
        return False
    return {'>': x > v, '>=': x >= v, '<': x < v}[rel]


def legal_items(country, facts):
    """[{key, title, who, law, applies}] for the country and project facts."""
    p = LEGAL_PACKS.get(country)
    if not p:
        return []
    return [{'key': k, 'title': t, 'who': w, 'law': law, 'applies': _cond(c, facts or {})} for k, t, w, law, c in p['items']]


# Psychosocial hazards (Safe Work Australia: common psychosocial hazards)
PSYCHO_HAZARDS = [('demands', 'High or low job demands (long hours, tight deadlines, heavy physical work)'), ('control', 'Low job control'),
                  ('support', 'Poor support from supervisors or co-workers'), ('role', 'Lack of role clarity'),
                  ('change', 'Poor organisational change management'), ('reward', 'Inadequate reward and recognition'),
                  ('justice', 'Poor organisational justice (unfair treatment)'), ('traumatic', 'Traumatic events or materials (incidents, injuries)'),
                  ('remote', 'Remote or isolated work (camps, FIFO, night work)'), ('environment', 'Poor physical environment (heat, noise, accommodation)'),
                  ('violence', 'Violence and aggression'), ('bullying', 'Bullying'), ('harassment', 'Harassment, including sexual harassment'),
                  ('conflict', 'Conflict or poor workplace relationships')]
# verified crisis lines; other countries -> findahelpline.com
CRISIS_LINES = {'us': ('988', 'Suicide & Crisis Lifeline (call or text)'), 'canada': ('988', 'Suicide Crisis Helpline'),
                'uk': ('116 123', 'Samaritans'), 'united kingdom': ('116 123', 'Samaritans'), 'ireland': ('116 123', 'Samaritans'),
                'australia': ('13 11 14', 'Lifeline'), 'singapore': ('1767', 'SOS 24-hour hotline'),
                'south africa': ('0800 567 567', 'SADAG suicide crisis line')}
CRISIS_FALLBACK = ('findahelpline.com', 'Free, confidential helplines in over 175 countries')


def crisis_line(country):
    c = (country or '').strip().lower()
    c = {'united states': 'us', 'usa': 'us', 'u.s.': 'us', 'england': 'uk', 'great britain': 'uk', 'scotland': 'uk', 'wales': 'uk'}.get(c, c)
    n, name = CRISIS_LINES.get(c, CRISIS_FALLBACK)
    return {'number': n, 'name': name, 'fallback': c not in CRISIS_LINES}


# Fatigue from site sign-in times (company limits; typical starting values, not law everywhere)
FATIGUE_DEFAULTS = {'max_shift_h': 12.0, 'max_week_h': 60.0, 'max_days_in_row': 6, 'min_rest_h': 10.0}


def fatigue(shifts, rules=None, today=None):
    """shifts: [(start datetime, end datetime)] for one person (end None = still on site, counted to now).
    Returns {'flags': [...], 'week_h', 'days_in_row', 'last_shift_h', 'last_rest_h'}."""
    r = {**FATIGUE_DEFAULTS, **(rules or {})}
    now = datetime.utcnow()
    sh = sorted([(s, e or now) for s, e in shifts if s], key=lambda x: x[0])
    flags = []
    if not sh:
        return {'flags': [], 'week_h': 0, 'days_in_row': 0, 'last_shift_h': 0, 'last_rest_h': None}
    # merge visits less than 1 h apart (lunch, gate re-entry) into one shift
    merged = [list(sh[0])]
    for s, e in sh[1:]:
        if s - merged[-1][1] <= timedelta(hours=1):
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    last = merged[-1]
    last_h = (last[1] - last[0]).total_seconds() / 3600
    if last_h > r['max_shift_h']:
        flags.append(f'Shift of {last_h:.1f} h (limit {r["max_shift_h"]:g} h)')
    rest = None
    if len(merged) > 1:
        rest = (last[0] - merged[-2][1]).total_seconds() / 3600
        if rest < r['min_rest_h']:
            flags.append(f'Only {rest:.1f} h rest before this shift (minimum {r["min_rest_h"]:g} h)')
    wk = sum(((min(e, now) - max(s, now - timedelta(days=7))).total_seconds() / 3600) for s, e in merged if e > now - timedelta(days=7))
    if wk > r['max_week_h']:
        flags.append(f'{wk:.0f} h on site in the last 7 days (limit {r["max_week_h"]:g} h)')
    days = sorted({s.date() for s, _e in merged})
    run, d = 1, days[-1]
    while (d - timedelta(days=1)) in days:
        run += 1
        d -= timedelta(days=1)
    if (today or now.date()) - days[-1] > timedelta(days=1):
        run = 0
    if run > r['max_days_in_row']:
        flags.append(f'{run} days in a row (limit {r["max_days_in_row"]})')
    return {'flags': flags, 'week_h': round(wk, 1), 'days_in_row': run, 'last_shift_h': round(last_h, 1), 'last_rest_h': round(rest, 1) if rest is not None else None}


# Worker accommodation (labour camp) checks; occupancy defaults = Qatar Law 17/2005 permanent housing (companies can set stricter values)
CAMP_DEFAULTS = {'max_per_room': 4, 'min_m2_per_person': 4.0}
CAMP_CHECK = [('cooling', 'Air conditioning works in every room'), ('beds', 'Own bed and clean mattress for each worker; no shared beds'),
              ('water', 'Safe drinking water and hot water'), ('toilets', 'Enough clean toilets and showers, working and lockable'),
              ('kitchen', 'Kitchen / dining area clean; food stored safely'), ('fire', 'Fire alarms, extinguishers and clear escape routes'),
              ('electric', 'No overloaded sockets or exposed wiring'), ('pests', 'No pests; waste removed'),
              ('laundry', 'Laundry facilities available'), ('privacy', 'Lockable storage for personal belongings and documents kept by the worker'),
              ('complaints', 'Workers know how to raise a complaint (including anonymously)')]
SITE_WELFARE_CHECK = [('toilets', 'Clean toilets available and stocked'), ('washing', 'Hand washing with water, soap and drying'),
                      ('water', 'Drinking water available'), ('rest', 'Rest / eating area with seating, sheltered'),
                      ('changing', 'Changing area and storage for clothes'), ('firstaid', 'First aid kit stocked and first aider on site')]


def camp_occupancy(beds, area_m2, rules=None):
    r = {**CAMP_DEFAULTS, **(rules or {})}
    out = []
    try:
        b = int(beds or 0)
        a = float(area_m2 or 0)
    except (TypeError, ValueError):
        return ['Enter beds and floor area.']
    if b > r['max_per_room']:
        out.append(f'{b} workers in the room (maximum {r["max_per_room"]})')
    if b and a and a / b < r['min_m2_per_person']:
        out.append(f'{a / b:.1f} m2 per worker (minimum {r["min_m2_per_person"]:g} m2)')
    return out


# Hot work fire watch: NFPA 51B (2019) at least 60 minutes after hot work ends; companies may require longer
FIRE_WATCH_MIN = 60
FIRE_WATCH_END_CHECK = [('no_smoke', 'No smoke, glowing or smell of burning in the area, below and behind walls / floors'),
                        ('cool', 'Hot surfaces have cooled'), ('extinguisher', 'Extinguisher was at hand for the whole watch'),
                        ('housekeeping', 'Sparks, slag and combustible debris cleared')]
