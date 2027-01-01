"""Registers with built-in checks: maritime, aviation, PPE, recalls, hand hygiene and scheduled reports.

One engine for all: every register is a list of fields plus a check that reads one record and says in plain words how it
stands. Pure functions (no database). app.py keeps the table op_records and the routes; the screen is drawn from FIELDS.
The checks help a competent person; they do not replace the ship's approved stability booklet, the official charts, the
operator's manuals or the authority. Each register says so where it matters.
"""
import math
import re
from datetime import date, datetime, timedelta


class RegError(ValueError):
    pass


def F(key, label, type='text', required=False, **kw):
    return {'key': key, 'label': label, 'type': type, 'required': required, **kw}


PSC_CODES = {'10': '10: put right', '15': '15: put right at the next port', '16': '16: put right within 14 days', '17': '17: put right before departure',
             '18': '18: put right within 3 months', '30': '30: ground for detention', '99': '99: other'}
BALLAST_OPS = {'uptake': 'Taking on ballast', 'treated': 'Discharge, treated', 'exchange': 'Exchange at sea', 'facility': 'To a reception facility', 'untreated': 'Discharge, not treated', 'accident': 'Accidental or exceptional'}
PASSAGE_TICKS = [('appraisal', 'Appraisal: charts, publications and warnings read'), ('nogo', 'No-go areas and safety margins marked'), ('weather', 'Weather and tides checked'),
                 ('contingency', 'Abort points and emergency anchorages chosen'), ('bridge', 'Plan explained to the bridge team')]

INFECTIONS = {'clabsi': 'Bloodstream infection from a central line', 'cauti': 'Urinary infection from a catheter', 'vap': 'Pneumonia from a ventilator', 'ssi': 'Surgical site infection', 'cdiff': 'Clostridioides difficile', 'mdro': 'Resistant germ (MRSA and others)', 'resp': 'Flu, COVID-19 or other airway infection', 'gastro': 'Vomiting or diarrhoea', 'other': 'Other'}
OUTBREAK_STEPS = {'isolate': 'Sick people are kept apart', 'hands': 'Extra hand hygiene', 'ppe': 'Right protective equipment for staff', 'clean': 'Extra cleaning and disinfection', 'samples': 'Samples sent to the laboratory', 'sick': 'Sick staff stay at home', 'move': 'Fewer transfers and visitors', 'told': 'Health authority told, where the law asks for it'}
REG = {
    # ------------------------------------------------------------------ maritime
    'vessel': {'label': 'Vessels', 'one': 'vessel', 'group': 'maritime', 'title': 'name', 'staff': True,
               'intro': 'Add each ship once. The other maritime screens use these figures.',
               'fields': [F('name', 'Name of the ship', required=True), F('imo', 'IMO number', hint='7 digits; we check the last one'), F('flag', 'Flag state'), F('type', 'Type of ship'),
                          F('gt', 'Gross tonnage', 'number', min=0), F('length', 'Length (m)', 'number', min=1, max=500), F('cb', 'Block coefficient at service draught', 'number', min=0.3, max=0.98, hint='From the ship\'s particulars, for example 0.80'),
                          F('min_gm', 'Lowest GM allowed (m)', 'number', min=0, max=20, hint='From the approved stability booklet'), F('min_ukc', 'Lowest under-keel clearance (m)', 'number', min=0, max=20, hint='From your company rules'),
                          F('bwm_due', 'Ballast water certificate valid until', 'date'), F('class_due', 'Class certificate valid until', 'date'), F('smc_due', 'Safety management certificate valid until', 'date'),
                          F('system', 'Ballast water treatment system on board', 'check')]},
    'ballast': {'label': 'Ballast water record', 'one': 'ballast operation', 'group': 'maritime', 'title': 'vessel', 'when': 'day',
                'intro': 'Every ballast operation, in the order it happened. Keep the record on board for 2 years and with the company for 3 more.',
                'fields': [F('vessel', 'Ship', 'vessel', True), F('op', 'What was done', 'choice', True, options=BALLAST_OPS), F('day', 'Date', 'date', True), F('tanks', 'Tanks', required=True), F('place', 'Port or position', required=True),
                           F('volume', 'Volume moved (m³)', 'number', True, min=0), F('capacity', 'Volume of these tanks (m³)', 'number', min=0, hint='Needed to check an exchange'),
                           F('method', 'Way of exchange', 'choice', options={'seq': 'Empty and refill', 'flow': 'Flow-through or dilution'}, show={'op': 'exchange'}),
                           F('distance', 'Distance from land (nautical miles)', 'number', min=0, show={'op': 'exchange'}), F('depth', 'Water depth (m)', 'number', min=0, show={'op': 'exchange'}),
                           F('officer', 'Officer in charge', required=True), F('note', 'Remarks', 'long')]},
    'psc': {'label': 'Port State Control', 'one': 'inspection', 'group': 'maritime', 'title': 'vessel', 'when': 'day', 'capa': True,
            'intro': 'Inspections by the port authorities, with every deficiency until it is put right. Prepare with the checklist "Port State Control preparation" under Inspections.',
            'fields': [F('vessel', 'Ship', 'vessel', True), F('port', 'Port', required=True), F('day', 'Date of inspection', 'date', True), F('mou', 'Region', 'choice', options={x: x for x in ('Paris MoU', 'Tokyo MoU', 'Indian Ocean MoU', 'Abuja MoU', 'Mediterranean MoU', 'Black Sea MoU', 'Caribbean MoU', 'Viña del Mar Agreement', 'Riyadh MoU', 'US Coast Guard')}),
                       F('kind', 'Kind of inspection', 'choice', options={'initial': 'Initial', 'detailed': 'More detailed', 'expanded': 'Expanded', 'follow': 'Follow-up'}), F('departure', 'Planned departure', 'date'), F('detained', 'The ship was detained', 'check'), F('released', 'Released on', 'date', show={'detained': True}),
                       F('items', 'Deficiencies', 'lines', fields=[F('what', 'What was found', required=True), F('code', 'Action code', 'choice', True, options=PSC_CODES), F('due', 'Date agreed', 'date'), F('fixed', 'Put right on', 'date')])]},
    'cargo': {'label': 'Loading and stability', 'one': 'loading plan', 'group': 'maritime', 'title': 'vessel', 'when': 'day', 'staff': True,
              'intro': 'A first check of the loading plan: weight in each hold, and the metacentric height (GM). The approved loading instrument and the stability booklet decide.',
              'fields': [F('vessel', 'Ship', 'vessel', True), F('voyage', 'Voyage', required=True), F('day', 'Date of loading', 'date', True),
                         F('light_w', 'Lightship weight (t)', 'number', True, min=1), F('light_kg', 'Lightship KG (m)', 'number', True, min=0), F('km', 'KM at the loaded draught (m)', 'number', True, min=0.1, hint='From the hydrostatic tables'),
                         F('fsm', 'Free surface moments (t·m)', 'number', True, min=0, hint='All slack tanks together; 0 when there are none'),
                         F('items', 'Cargo, fuel, water and stores', 'lines', True, fields=[F('what', 'What', required=True), F('hold', 'Hold or tank', required=True), F('w', 'Weight (t)', 'number', True, min=0), F('kg', 'KG (m)', 'number', True, min=0), F('max', 'Most allowed (t)', 'number', min=0), F('dg', 'IMDG class')]),
                         F('instrument', 'The approved loading instrument gives the same answer', 'check'), F('strength', 'Bending moments and shear forces are within limits', 'check'), F('dgok', 'Dangerous goods: segregation table and stowage checked', 'check'), F('master', 'Approved by the master (name)')]},
    'passage': {'label': 'Passage plans', 'one': 'passage plan', 'group': 'maritime', 'title': 'vessel', 'when': 'day', 'staff': True,
                'intro': 'Berth to berth: distance, arrival time and water under the keel for every waypoint. Made after the four stages of IMO resolution A.893(21). Use the official charts for navigation.',
                'fields': [F('vessel', 'Ship', 'vessel', True), F('from_', 'From', required=True), F('to', 'To', required=True), F('day', 'Departure', 'time', True), F('speed', 'Speed (knots)', 'number', True, min=0.5, max=45), F('draught', 'Deepest draught (m)', 'number', True, min=0.3, max=30),
                           F('items', 'Waypoints', 'lines', True, fields=[F('name', 'Waypoint', required=True), F('lat', 'Latitude (degrees, south is minus)', 'number', True, min=-90, max=90), F('lon', 'Longitude (degrees, west is minus)', 'number', True, min=-180, max=180),
                                                                          F('depth', 'Least charted depth on the way here (m)', 'number', min=0), F('tide', 'Height of tide (m)', 'number', min=-5, max=20), F('narrow', 'Narrow channel', 'check')]),
                           *[F(k, v, 'check') for k, v in PASSAGE_TICKS], F('officer', 'Made by', required=True), F('master', 'Approved by the master (name)')]},
    'chart': {'label': 'Charts and publications', 'one': 'chart or publication', 'group': 'maritime', 'title': 'number', 'bulk': True,
              'intro': 'Which charts are on board and when they were last corrected. The Notices to Mariners come out every week.',
              'fields': [F('vessel', 'Ship', 'vessel', True), F('number', 'Number', required=True), F('name', 'Title'), F('kind', 'Kind', 'choice', True, options={'enc': 'Electronic chart (ENC)', 'paper': 'Paper chart', 'pub': 'Publication'}), F('edition', 'Edition'),
                         F('updated', 'Corrected up to', 'date', True), F('every', 'Correct every (days)', 'int', min=1, max=365, default=7), F('by', 'Corrected by')]},
    'rest': {'label': 'Hours of rest', 'one': 'day of rest', 'group': 'maritime', 'title': 'person', 'when': 'day', 'ref': 'people',
             'intro': 'STCW and the Maritime Labour Convention: at least 10 hours of rest in any 24 hours and 77 hours in any 7 days. The 10 hours may be split in two parts, one of them at least 6 hours.',
             'fields': [F('vessel', 'Ship', 'vessel', True), F('person', 'Seafarer', 'person', True), F('day', 'Date', 'date', True), F('items', 'Times of rest', 'lines', True, fields=[F('a', 'From', 'clock', True), F('b', 'To', 'clock', True)]), F('note', 'Reason when the rest was too short', 'long')]},
    # ------------------------------------------------------------------ aviation
    'flight': {'label': 'Pilot log and currency', 'one': 'flight or simulator session', 'group': 'aviation', 'title': 'person', 'when': 'day', 'ref': 'people',
               'intro': 'Log flights and simulator sessions. We work out if each pilot is current: 3 take-offs and 3 landings on the type in 90 days (EASA FCL.060 and FAA 61.57). Licences, medicals and checks are in the competence matrix.',
               'fields': [F('person', 'Pilot', 'person', True), F('type', 'Aircraft type', required=True), F('kind', 'Where', 'choice', True, options={'aircraft': 'Aircraft', 'sim': 'Full flight simulator', 'fstd': 'Other training device'}), F('day', 'Date', 'date', True),
                          F('takeoffs', 'Take-offs', 'int', True, min=0, max=60), F('landings', 'Landings', 'int', True, min=0, max=60), F('night', 'Of these: night landings to a full stop', 'int', min=0, max=60), F('approaches', 'Instrument approaches', 'int', min=0, max=60),
                          F('hours', 'Hours', 'number', min=0, max=24), F('training', 'Training or check done', hint='For example: recurrent training, line check'), F('note', 'Remarks', 'long')]},
    'tool': {'label': 'Tool control', 'one': 'tool', 'group': 'aviation', 'title': 'name', 'acts': ['out', 'in', 'missing', 'found'],
             'intro': 'Every tool is signed out and back in. A missing tool stops the release of the aircraft until it is found.',
             'fields': [F('number', 'Tool number', required=True), F('name', 'Tool', required=True), F('kit', 'Kit or cabinet'), F('serial', 'Serial number'), F('calib', 'Calibration valid until', 'date'), F('hours', 'Back within (hours)', 'int', min=1, max=720, default=12)]},
    # ------------------------------------------------------------------ general
    'ppe': {'label': 'PPE stock', 'one': 'PPE item', 'group': 'ppe', 'title': 'name', 'acts': ['add'],
            'intro': 'What is in the store, by size. You are told when stock runs low or comes near its expiry date.',
            'fields': [F('name', 'Item', required=True, hint='For example: safety helmet, cut-resistant gloves'), F('size', 'Size'), F('standard', 'Standard', hint='For example: EN 397, ANSI Z89.1'), F('stock', 'In stock', 'int', True, min=0, max=1000000), F('low', 'Warn when below', 'int', min=0, max=1000000, default=5),
                       F('expires', 'Earliest expiry date in the store', 'date'), F('life', 'Replace after (months of use)', 'int', min=1, max=240, hint='From the maker\'s instructions'), F('supplier', 'Supplier'), F('price', 'Price of one', 'number', min=0)]},
    'issue': {'label': 'PPE given out', 'one': 'PPE given', 'group': 'ppe', 'title': 'person', 'when': 'day', 'ref': 'people', 'acts': ['back'],
              'intro': 'Who has what, since when, and when it must be replaced. Giving out takes it from the stock.',
              'fields': [F('person', 'Given to', 'person', True), F('item', 'Item', 'ppe', True), F('qty', 'How many', 'int', True, min=1, max=500, default=1), F('day', 'Given on', 'date', True), F('replace', 'Replace by', 'date', hint='Empty: worked out from the life of the item'),
                         F('trained', 'The person was shown how to wear, check and store it', 'check'), F('signed', 'The person confirmed the receipt', 'check'), F('note', 'Remarks')]},
    'recall': {'label': 'Equipment recalls', 'one': 'recall', 'group': 'equipment', 'title': 'name', 'when': 'day', 'staff': True, 'acts': ['stop', 'close'],
               'intro': 'Enter a recall or safety notice of a maker. We look through your equipment register for the same make, model or serial number.',
               'fields': [F('name', 'What is recalled', required=True), F('maker', 'Make', required=True), F('models', 'Models', hint='Separate with commas. Empty means every model of this make'), F('serials', 'Serial numbers', 'long', hint='Separate with commas. Empty means all'), F('ref', 'Number of the notice'), F('source', 'Where it was published', hint='Web address or name of the authority'),
                          F('day', 'Date of the notice', 'date', True), F('risk', 'What can go wrong', 'long', True), F('todo', 'What the maker asks you to do', 'long', True), F('due', 'Do it before', 'date')]},
    'hygiene': {'label': 'Hand hygiene', 'one': 'observation round', 'group': 'hygiene', 'title': 'ward', 'when': 'day',
                'intro': 'Watch and count, after the WHO "5 moments for hand hygiene". Compliance is the number of times hands were cleaned, divided by the number of times they should have been. Write no names.',
                'fields': [F('ward', 'Ward or area', required=True), F('day', 'Date', 'date', True), F('role', 'Who was observed', 'choice', True, options={'nurse': 'Nurses and midwives', 'doctor': 'Doctors', 'other': 'Other health workers', 'support': 'Cleaning and support'}),
                           *[x for n, t in enumerate(('before touching a patient', 'before a clean or aseptic procedure', 'after body fluid exposure risk', 'after touching a patient', 'after touching patient surroundings'), 1) for x in (F(f'o{n}', f'{n}. {t[0].upper() + t[1:]}: times needed', 'int', min=0, max=500), F(f'd{n}', f'{n}. Hands cleaned', 'int', min=0, max=500))],
                           F('target', 'Your target (%)', 'int', min=1, max=100, default=85), F('note', 'What made it hard', 'long')]},
    'infection': {'label': 'Infections', 'one': 'infection count', 'group': 'hygiene', 'title': 'ward', 'when': 'day', 'staff': True,
                  'intro': 'Count new infections for each ward and period. With the days at risk you also get the rate. Write no names and no patient numbers.',
                  'fields': [F('ward', 'Ward or area', required=True), F('day', 'Last day of the period', 'date', True), F('type', 'Infection', 'choice', True, options=INFECTIONS), F('cases', 'New cases', 'int', True, min=0, max=5000),
                             F('base', 'Patient days, device days or operations in the period', 'int', min=1, max=1000000, hint='For example 12 patients for 30 days is 360. For surgical site infections: the number of operations'), F('note', 'Remarks', 'long', hint='No names')]},
    'outbreak': {'label': 'Outbreaks', 'one': 'outbreak', 'group': 'hygiene', 'title': 'name', 'when': 'day', 'staff': True,
                 'intro': 'Two or more linked cases, or more than you expect. Follow the cases and the measures until the outbreak is over. Write no names and no patient numbers.',
                 'fields': [F('name', 'Name of the outbreak', required=True, hint='For example: Norovirus, ward 3'), F('place', 'Wards or areas', required=True), F('agent', 'Germ or illness'), F('day', 'First case on', 'date', True), F('lead', 'Who leads the response', required=True),
                            F('items', 'New cases by day', 'lines', True, fields=[F('on', 'Day', 'date', True), F('patients', 'Patients', 'int', min=0, max=2000), F('staff_n', 'Staff', 'int', min=0, max=2000)]),
                            F('done', 'Measures in place', 'many', options=OUTBREAK_STEPS), F('quiet', 'Over after this many days without a new case', 'int', True, min=1, max=120, default=14, hint='Ask infection control. Often twice the longest time between infection and illness'),
                            F('ended', 'Declared over on', 'date'), F('learned', 'What we learned', 'long')]},
    'report': {'label': 'Scheduled reports', 'one': 'report', 'group': 'reports', 'title': 'name', 'staff': True, 'acts': ['send'],
               'intro': 'Choose the parts and how often. The report is made from your records and sent as a PDF.',
               'fields': [F('name', 'Name of the report', required=True), F('parts', 'What goes in', 'many', True, options={'incidents': 'Incidents', 'actions': 'Corrective actions', 'inspections': 'Inspections', 'permits': 'Work permits', 'training': 'Training and certificates', 'equipment': 'Equipment', 'people': 'People on site', 'talks': 'Toolbox talks'}),
                          F('every', 'How often', 'choice', True, options={'week': 'Every Monday', 'month': 'First day of the month', 'quarter': 'First day of the quarter'}), F('to', 'Send to', 'emails', True, hint='Up to 10 e-mail addresses, separated with commas. Check them well: the report goes to everyone here'), F('on', 'Switched on', 'check', default=True)]},
}
GROUPS = {'maritime': 'Maritime', 'aviation': 'Aviation', 'ppe': 'PPE', 'equipment': 'Equipment', 'hygiene': 'Hand hygiene', 'reports': 'Reports'}
RANK = {'stop': 3, 'late': 2, 'soon': 1, 'ok': 0, 'info': 0}
EMAIL = re.compile(r'[^@\s,;<>"]+@[^@\s,;<>"]+\.[A-Za-z]{2,}')


# ---------------------------------------------------------------- reading what was typed
def _num(v, f, whole=False):
    try:
        x = float(str(v).replace(',', '.').strip())
    except ValueError:
        raise RegError(f'{f["label"]}: type a number.')
    if not math.isfinite(x) or (whole and x != int(x)):
        raise RegError(f'{f["label"]}: type a {"whole " if whole else ""}number.')
    if f.get('min') is not None and x < f['min']:
        raise RegError(f'{f["label"]}: not below {f["min"]}.')
    if f.get('max') is not None and x > f['max']:
        raise RegError(f'{f["label"]}: not above {f["max"]}.')
    return int(x) if whole else round(x, 6)


def day_of(v):
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def clean(fields, raw, where=''):
    """What the form sent -> clean values. Raises RegError with words for the person."""
    out = {}
    raw = raw if isinstance(raw, dict) else {}
    for f in fields:
        k, t, v = f['key'], f['type'], raw.get(f['key'])
        if t == 'check':
            out[k] = v is True
            continue
        if v in (None, '', []):
            if f['required']:
                raise RegError(f'{where}{f["label"]} is needed.')
            if f.get('default') is not None and v is None:
                out[k] = f['default']
            continue
        if t in ('text', 'long', 'vessel', 'person'):
            s = re.sub(r'<[^>]*>', '', str(v))
            s = (re.sub(r'[ \t]+', ' ', s) if t == 'long' else re.sub(r'\s+', ' ', s)).strip()[:3000 if t == 'long' else 200]
            if not s and f['required']:
                raise RegError(f'{where}{f["label"]} is needed.')
            out[k] = s
        elif t in ('number', 'int', 'ppe'):
            out[k] = _num(v, {**f, 'label': where + f['label']}, t != 'number')
        elif t == 'date':
            d = day_of(v)
            if d is None or not 1970 <= d.year <= 2100:
                raise RegError(f'{where}{f["label"]}: choose a date.')
            out[k] = d.isoformat()
        elif t == 'time':
            try:
                out[k] = datetime.fromisoformat(str(v)[:16]).isoformat(timespec='minutes')
            except ValueError:
                raise RegError(f'{where}{f["label"]}: choose a date and time.')
        elif t == 'clock':
            if not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d|24:00', str(v)):
                raise RegError(f'{where}{f["label"]}: type a time like 06:30.')
            out[k] = str(v)
        elif t == 'choice':
            if str(v) not in f['options']:
                raise RegError(f'{where}{f["label"]}: choose one of the list.')
            out[k] = str(v)
        elif t == 'many':
            out[k] = [x for x in v if x in f['options']] if isinstance(v, list) else []
            if f['required'] and not out[k]:
                raise RegError(f'{where}{f["label"]}: choose at least one.')
        elif t == 'emails':
            parts = [x.strip().lower() for x in (v if isinstance(v, list) else re.split(r'[,;\s]+', str(v))) if str(x).strip()]
            bad = next((x for x in parts if not EMAIL.fullmatch(x)), None)
            if bad or len(parts) > 10:
                raise RegError(f'{f["label"]}: "{bad[:60]}" is not an e-mail address.' if bad else f'{f["label"]}: at most 10 addresses.')
            out[k] = list(dict.fromkeys(parts))
        elif t == 'lines':
            if not isinstance(v, list) or len(v) > 200:
                raise RegError(f'{f["label"]}: at most 200 lines.')
            out[k] = [clean(f['fields'], x, f'{f["label"]}, line {n}: ') for n, x in enumerate(v, 1)]
            if f['required'] and not out[k]:
                raise RegError(f'{f["label"]}: add at least one line.')
    return out


def extra_checks(reg, d, today):
    """Rules between fields. Raises RegError."""
    day = day_of(d.get('day'))
    if day and reg not in ('passage', 'cargo') and day > today + timedelta(days=1):
        raise RegError('The date cannot be in the future.')
    if reg == 'vessel' and d.get('imo'):
        n = re.sub(r'\D', '', d['imo'])
        if len(n) != 7 or sum(int(c) * w for c, w in zip(n[:6], range(7, 1, -1))) % 10 != int(n[6]):
            raise RegError('This IMO number is not right: 7 digits, and the last one is a check digit.')
        d['imo'] = n
    if reg == 'flight' and (d.get('night') or 0) > d['landings']:
        raise RegError('There cannot be more night landings than landings.')
    if reg == 'hygiene':
        if not sum(d.get(f'o{n}') or 0 for n in range(1, 6)):
            raise RegError('Fill in how often hands should have been cleaned for at least one moment.')
        for n in range(1, 6):
            if (d.get(f'd{n}') or 0) > (d.get(f'o{n}') or 0):
                raise RegError(f'Moment {n}: hands cleaned cannot be more than the times needed.')
    if reg == 'infection' and d.get('base') and d['cases'] > d['base']:
        raise RegError('There cannot be more cases than days at risk or operations.')
    if reg == 'outbreak':
        last = None
        for i in d['items']:
            on = day_of(i['on'])
            if on > today + timedelta(days=1) or on < day:
                raise RegError('Each day with cases must be after the first case, and not in the future.')
            if (i.get('patients') or 0) + (i.get('staff_n') or 0):
                last = max(last or on, on)
        if not last:
            raise RegError('Write at least one case.')
        e = day_of(d.get('ended'))
        if e and e > today + timedelta(days=1):
            raise RegError('The end cannot be in the future.')
        if e and (e - last).days < d['quiet']:
            raise RegError(f'Too early: the last case was on {last:%d %b %Y}. It can be declared over from {last + timedelta(days=d["quiet"]):%d %b %Y}.')
    if reg == 'rest':
        rest_minutes(d['items'])
    if reg == 'passage' and len(d['items']) < 2:
        raise RegError('Add at least two waypoints: the start and the end.')


# ---------------------------------------------------------------- sums
def rhumb_nm(a, b):
    """Distance along a constant course on a sphere, in nautical miles."""
    la1, lo1, la2, lo2 = (math.radians(x) for x in (*a, *b))
    dlo = (lo2 - lo1 + math.pi) % (2 * math.pi) - math.pi
    dla = la2 - la1
    dpsi = math.log(math.tan(math.pi / 4 + min(la2, 1.5707) / 2) / math.tan(math.pi / 4 + min(la1, 1.5707) / 2)) if abs(la1) < 1.5707 and abs(la2) < 1.5707 else 0
    q = dla / dpsi if abs(dpsi) > 1e-12 else math.cos(la1)
    return math.hypot(dla, q * dlo) * 3440.065


def squat_m(cb, knots, narrow=False):
    """Barrass: Cb x V2 / 100 in open water, twice that in a narrow channel."""
    return cb * knots * knots / (50 if narrow else 100)


def stability(d):
    """{disp, kg, fsc, gm}: GM = KM - KG - free surface correction."""
    w = d['light_w'] + sum(i['w'] for i in d['items'])
    m = d['light_w'] * d['light_kg'] + sum(i['w'] * i['kg'] for i in d['items'])
    kg, fsc = m / w, d['fsm'] / w
    return {'disp': round(w, 1), 'kg': round(kg, 2), 'fsc': round(fsc, 2), 'gm': math.floor((d['km'] - kg - fsc) * 100 + 1e-6) / 100}     # rounded to the safe side


def _mins(s):
    h, m = s.split(':')
    return int(h) * 60 + int(m)


def rest_minutes(items):
    """Parts of rest in minutes within one day, in order. A part that runs over midnight is cut in two by the person."""
    spans = sorted((_mins(i['a']), _mins(i['b'])) for i in items)
    for n, (a, b) in enumerate(spans):
        if b <= a:
            raise RegError('A time of rest must end after it starts. Rest over midnight: write 24:00 here and the rest on the next day.')
        if n and a < spans[n - 1][1]:
            raise RegError('Two times of rest overlap.')
    return [b - a for a, b in spans]


def hm(m):
    return f'{m // 60} h {m % 60:02d}' if m % 60 else f'{m // 60} h'


# ---------------------------------------------------------------- the checks
def _due(lines, label, v, today, soon=60):
    d = day_of(v)
    if d is None:
        return 'ok'
    if d < today:
        lines.append(f'{label} ended on {d:%d %b %Y}.')
        return 'late'
    if d <= today + timedelta(days=soon):
        lines.append(f'{label} ends on {d:%d %b %Y}.')
        return 'soon'
    return 'ok'


def psc_due(i, d):
    """When a deficiency has to be put right."""
    day, given = day_of(d['day']), day_of(i.get('due'))
    if given:
        return given
    if i['code'] == '16':
        return day + timedelta(days=14)
    if i['code'] == '18':
        m = day.month + 2
        y, m = day.year + m // 12, m % 12 + 1
        return date(y, m, min(day.day, [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]))
    if i['code'] in ('17', '30'):
        return day_of(d.get('departure')) or day
    return None


def matches(d, equipment):
    """Equipment that a recall is about. equipment: [{id, tag, name, make, model, serial, status}]"""
    n = (lambda s: re.sub(r'[^a-z0-9]', '', str(s or '').lower()))
    maker, models = n(d['maker']), [n(x) for x in re.split(r'[,;\n]', d.get('models') or '') if n(x)]
    serials = {n(x) for x in re.split(r'[,;\n]', d.get('serials') or '') if n(x)}
    out = []
    for e in equipment:
        if e['status'] == 'retired':
            continue
        mk = n(e['make'])
        if not (mk and maker and (mk == maker or maker in mk or mk in maker)):
            continue
        if serials and n(e['serial']):
            if n(e['serial']) in serials:
                out.append({**e, 'sure': True})
            continue
        if models and n(e['model']) and not any(x == n(e['model']) or n(e['model']).startswith(x) for x in models):
            continue
        out.append({**e, 'sure': bool(models and n(e['model']) and not serials)})
    return out


def check(reg, d, ctx):
    """-> {level: ok|soon|late|stop, label, lines: [text], due: date|None, more: {...}}. ctx: today, now, vessels {name: data}, rows [(data)], equipment."""
    today, lines, lv, due, label, more = ctx['today'], [], ['ok'], None, '', {}
    ship = (ctx.get('vessels') or {}).get(str(d.get('vessel') or '').lower()) or {}

    def say(level, text):
        lv.append(level)
        lines.append(text)
    if reg == 'vessel':
        for k, t in (('bwm_due', 'The ballast water certificate'), ('class_due', 'The class certificate'), ('smc_due', 'The safety management certificate')):
            lv.append(_due(lines, t, d.get(k), today))
        due = min((x for x in (day_of(d.get(k)) for k in ('bwm_due', 'class_due', 'smc_due')) if x), default=None)
        label = {'late': 'A certificate has ended', 'soon': 'A certificate ends soon'}.get(max(lv, key=RANK.get), 'In order')
    elif reg == 'ballast':
        op = d['op']
        if op == 'exchange':
            dist, dep, cap = d.get('distance'), d.get('depth'), d.get('capacity')
            if dist is None or dep is None:
                say('late', 'Fill in the distance from land and the depth: an exchange is only allowed far from land, in deep water.')
            elif dist >= 200 and dep >= 200:
                lines.append('Place is right: at least 200 nautical miles from land and 200 m deep.')
            elif dist >= 50 and dep >= 200:
                say('soon', 'Closer than 200 nautical miles. This is allowed from 50 miles on only when 200 is not possible. Write the reason in the remarks.')
            else:
                say('late', 'Not allowed here (rule B-4): at least 50 nautical miles from land and 200 m deep, or an area the port state has chosen.')
            if cap:
                p = 100 * d['volume'] / cap
                need = 300 if d.get('method') == 'flow' else 95
                say('ok' if p >= need else 'late', f'{p:.0f}% of the tank volume was exchanged; {need}% is needed{" when pumping through" if need == 300 else ""}.')
            else:
                say('soon', 'Fill in the volume of the tanks to check that enough water was exchanged.')
            say('soon', 'Since September 2024 ships must meet the treatment standard (D-2). An exchange alone is only for special cases, agreed with the port state.')
        elif op == 'untreated':
            say('late', 'Ballast water that is not treated may not be discharged, unless the port state gave an exemption. Write its number in the remarks, or report this.')
        elif op == 'accident':
            say('late', 'Tell the port state without delay, and write what happened and what was done.')
        elif op == 'treated' and ship and not ship.get('system'):
            say('soon', 'This ship has no treatment system in the list of vessels. Check the record.')
        if ship:
            lv.append(_due(lines, 'The ballast water certificate', ship.get('bwm_due'), today))
        label = {'late': 'Needs attention', 'soon': 'Check this'}.get(max(lv, key=RANK.get), 'Recorded')
    elif reg == 'psc':
        open_ = [i for i in d.get('items') or [] if not i.get('fixed')]
        dues = [(psc_due(i, d), i) for i in open_]
        late = [i for x, i in dues if x and x < today]
        due = min((x for x, _ in dues if x), default=None)
        n = len(d.get('items') or [])
        if d.get('detained') and not d.get('released'):
            say('stop', 'The ship is detained. It may sail only after the port authority releases it.')
        for i in late:
            say('late', f'Too late: {i["what"]} (was due {psc_due(i, d):%d %b}).')
        for x, i in dues:
            if i not in late:
                say('soon', f'Open: {i["what"]}{f" (by {x:%d %b})" if x else ""}. {PSC_CODES[i["code"]].split(": ")[1].capitalize()}.')
        label = 'Detained' if lv.count('stop') else f'{len(open_)} of {n} still open' if open_ else ('All put right' if n else 'No deficiencies')
    elif reg == 'cargo':
        s = stability(d)
        need = max(0.15, ship.get('min_gm') or 0)
        more = {**s, 'need': need}
        lines.append(f'Displacement {s["disp"]:,} t, KG {s["kg"]} m, free surface correction {s["fsc"]} m.')
        if s['gm'] <= 0:
            say('stop', f'GM is {s["gm"]} m: the ship would not be stable. Do not load like this.')
        elif s['gm'] < need:
            say('stop', f'GM is {s["gm"]} m. At least {need} m is needed{" by the stability booklet" if ship.get("min_gm") else " (lowest value of the IMO stability code)"}.')
        else:
            lines.append(f'GM is {s["gm"]} m; at least {need} m is needed.')
        if not ship.get('min_gm'):
            say('soon', 'Add the lowest GM from the stability booklet to the ship.')
        holds = {}
        for i in d['items']:
            h = holds.setdefault(i['hold'].strip().lower(), [i['hold'], 0, None])
            h[1] += i['w']
            h[2] = i.get('max') if h[2] is None else min(h[2], i['max']) if i.get('max') is not None else h[2]
        for name, w, mx in holds.values():
            if mx is not None and w > mx:
                say('stop', f'{name}: {w:g} t is more than the {mx:g} t allowed.')
        if any(i.get('dg') for i in d['items']) and not d.get('dgok'):
            say('late', 'Dangerous goods are on the plan: check the IMDG segregation table and the stowage, then tick it.')
        for k, t in (('instrument', 'Compare with the approved loading instrument, then tick it.'), ('strength', 'Check bending moments and shear forces, then tick it.')):
            if not d.get(k):
                say('late', t)
        if not d.get('master'):
            say('late', 'The master has not approved it yet.')
        w = max(lv, key=RANK.get)
        label = {'stop': 'Do not load like this', 'late': 'Not ready yet', 'soon': 'Ready; one thing to check'}.get(w, 'Ready')
    elif reg == 'passage':
        pts, cb = d['items'], ship.get('cb')
        need, total, legs = ship.get('min_ukc'), 0.0, []
        t0 = datetime.fromisoformat(d['day'])
        for n, p in enumerate(pts):
            leg = rhumb_nm((pts[n - 1]['lat'], pts[n - 1]['lon']), (p['lat'], p['lon'])) if n else 0
            total += leg
            row = {'name': p['name'], 'leg': round(leg, 1), 'total': round(total, 1), 'eta': (t0 + timedelta(hours=total / d['speed'])).isoformat(timespec='minutes'), 'ukc': None}
            if p.get('depth') is not None:
                sq = squat_m(cb or 0.85, d['speed'], p.get('narrow'))
                left = p['depth'] + (p.get('tide') or 0) - d['draught'] - sq
                row['ukc'] = math.floor(left * 10 + 1e-6) / 10        # always rounded to the safe side
                row['squat'] = round(sq, 1)
                lim = need if need is not None else 0
                if left <= 0:
                    say('stop', f'{p["name"]}: the ship would touch the bottom (clearance {row["ukc"]} m with {row["squat"]} m squat at {d["speed"]:g} knots).')
                elif left < lim - 1e-9:
                    say('stop', f'{p["name"]}: {row["ukc"]} m under the keel, {lim:g} m is needed. Go slower, wait for the tide or choose another way.')
            elif n:
                say('soon', f'{p["name"]}: no depth filled in, so the water under the keel is not checked.')
            legs.append(row)
        more = {'legs': legs, 'total': round(total, 1), 'hours': round(total / d['speed'], 1)}
        lines.insert(0, f'{total:,.0f} nautical miles, about {total / d["speed"]:.0f} hours at {d["speed"]:g} knots. Arrival {(t0 + timedelta(hours=total / d["speed"])):%d %b %H:%M}.')
        if need is None or not cb:
            say('soon', f'Add {"the lowest under-keel clearance" if need is None else ""}{" and " if need is None and not cb else ""}{"the block coefficient" if not cb else ""} to the ship{"; 0.85 is used for now" if not cb else ""}.')
        miss = [v.split(':')[0] for k, v in PASSAGE_TICKS if not d.get(k)]
        if miss:
            say('late', f'Not done yet: {", ".join(miss).lower()}.')
        if not d.get('master'):
            say('late', 'The master has not approved it yet.')
        label = {'stop': 'Not safe like this', 'late': 'Not ready yet', 'soon': 'Ready; check the notes'}.get(max(lv, key=RANK.get), 'Ready')
    elif reg == 'chart':
        up, every = day_of(d['updated']), d.get('every') or 7
        due = up + timedelta(days=every)
        behind = (today - up).days // 7
        if today > due + timedelta(days=7):
            say('late', f'{behind} weeks of notices are not in yet. Correct it before you use it.')
        elif today > due:
            say('soon', 'The newest notices are not in yet.')
        label = {'late': 'Not up to date', 'soon': 'Correct it now'}.get(max(lv, key=RANK.get), 'Up to date')
    elif reg == 'rest':
        parts = rest_minutes(d['items'])
        tot = sum(parts)
        # the best two parts count; one of them at least 6 hours
        if tot < 600:
            say('late', f'Only {hm(tot)} of rest. At least 10 hours are needed in 24 hours.')
        elif len(parts) > 2 and sum(sorted(parts)[-2:]) < 600:
            say('late', 'The 10 hours are split in more than two parts.')
        if tot and max(parts) < 360:
            say('late', f'The longest part is {hm(max(parts))}. One part must be at least 6 hours.')
        day = day_of(d['day'])
        week = {}
        for r in ctx.get('rows') or []:
            if str(r.get('person')).lower() == d['person'].lower():
                x = day_of(r.get('day'))
                if x and day - timedelta(days=6) <= x <= day:
                    week[x] = sum(rest_minutes(r['items']))
        week[day] = tot
        if len(week) == 7:
            s = sum(week.values())
            if s < 77 * 60:
                say('late', f'{hm(s)} of rest in 7 days. At least 77 hours are needed.')
            else:
                lines.append(f'{hm(s)} of rest in the last 7 days.')
        label = 'Too little rest' if 'late' in lv else f'{hm(tot)} of rest'
    elif reg == 'flight':
        label = f'{d["takeoffs"]} take-offs, {d["landings"]} landings'
        if d['kind'] == 'fstd':
            lines.append('This device does not count for the 90 days.')
    elif reg == 'tool':
        out, now = d.get('out'), ctx['now']
        cal = day_of(d.get('calib'))
        if d.get('missing'):
            say('stop', f'Missing since {str(d["missing"]["at"])[:16].replace("T", " ")}. Last job: {d["missing"].get("job") or "not known"}. Do not release the aircraft until it is found.')
            label = 'Missing'
        else:
            if cal and cal < today:
                say('stop', f'The calibration ended on {cal:%d %b %Y}. Do not use it.')
            elif cal and cal <= today + timedelta(days=30):
                say('soon', f'The calibration ends on {cal:%d %b %Y}.')
            due = cal
            if out:
                hrs = (now - datetime.fromisoformat(out['at'])).total_seconds() / 3600
                lines.insert(0, f'With {out["who"]}{" for " + out["job"] if out.get("job") else ""} since {out["at"][:16].replace("T", " ")} UTC.')
                if hrs > (d.get('hours') or 12):
                    say('late', f'It should be back by now ({hrs:.0f} hours out).')
            label = 'Do not use' if 'stop' in lv else 'Late back' if 'late' in lv else 'Signed out' if out else 'In its place'
    elif reg == 'ppe':
        if d['stock'] <= 0:
            say('late', 'Nothing left in the store.')
        elif d['stock'] < (d.get('low') or 0):
            say('soon', f'Only {d["stock"]} left. Order more.')
        lv.append(_due(lines, 'The oldest stock', d.get('expires'), today))
        due = day_of(d.get('expires'))
        label = {'late': 'Act now', 'soon': 'Running low' if d['stock'] < (d.get('low') or 0) else 'Expires soon'}.get(max(lv, key=RANK.get), f'{d["stock"]} in stock')
    elif reg == 'issue':
        if d.get('back'):
            return {'level': 'info', 'label': 'Handed back', 'lines': [f'Handed back on {d["back"]}.'], 'due': None, 'more': {}}
        r = day_of(d.get('replace'))
        due = r
        if r and r < today:
            say('late', f'Should have been replaced by {r:%d %b %Y}.')
        elif r and r <= today + timedelta(days=30):
            say('soon', f'Replace by {r:%d %b %Y}.')
        for k, t in (('trained', 'Show the person how to wear, check and store it.'), ('signed', 'The person has not confirmed the receipt.')):
            if not d.get(k):
                say('soon', t)
        label = {'late': 'Replace now', 'soon': 'Something to do'}.get(max(lv, key=RANK.get), 'In use')
    elif reg == 'recall':
        hit = matches(d, ctx.get('equipment') or [])
        more = {'matches': hit}
        due = day_of(d.get('due'))
        if d.get('closed'):
            return {'level': 'info', 'label': 'Done', 'lines': [f'Closed on {d["closed"]["at"][:10]}: {d["closed"].get("note") or "done"}'], 'due': None, 'more': more}
        use = [e for e in hit if e['status'] == 'in_service']
        if use:
            say('stop' if any(e['sure'] for e in use) else 'late', f'{len(use)} of your machines may be part of this recall and {"is" if len(use) == 1 else "are"} still in use. Check {"it" if len(use) == 1 else "them"} now.')
        elif hit:
            say('soon', f'{len(hit)} of your machines may be part of it. They are out of service.')
        else:
            lines.append('Nothing in your equipment register matches. Check also what is not in the register.')
        if due and due < today and hit:
            say('late', f'The date of the maker has passed ({due:%d %b %Y}).')
        label = f'{len(hit)} found' if hit else 'None found'
    elif reg == 'infection':
        if d.get('base'):
            ssi = d['type'] == 'ssi'
            more = {'rate': round((100 if ssi else 1000) * d['cases'] / d['base'], 2)}
            label = f'{more["rate"]:g}%' if ssi else f'{more["rate"]:g} per 1,000 days'
        else:
            label = f'{d["cases"]} case{"" if d["cases"] == 1 else "s"}'
        return {'level': 'info', 'label': label, 'lines': [] if d.get('base') else ['No rate: the days at risk are not filled in.'], 'due': None, 'more': more}
    elif reg == 'outbreak':
        p, st_ = sum(i.get('patients') or 0 for i in d['items']), sum(i.get('staff_n') or 0 for i in d['items'])
        last = max(day_of(i['on']) for i in d['items'] if (i.get('patients') or 0) + (i.get('staff_n') or 0))
        more = {'cases': p + st_}
        head = f'{p} patient{"" if p == 1 else "s"} and {st_} staff. Last new case on {last:%d %b %Y}.'
        if d.get('ended'):
            return {'level': 'info', 'label': 'Over', 'lines': [head, f'Declared over on {day_of(d["ended"]):%d %b %Y}.'], 'due': None, 'more': more}
        say('late', head)
        free = last + timedelta(days=d['quiet'])
        miss = [t for k, t in OUTBREAK_STEPS.items() if k not in (d.get('done') or [])]
        if miss:
            say('stop', 'Not in place yet: ' + '; '.join(miss).lower() + '.')
        say('late', f'No new case for {d["quiet"]} days: it can be declared over.' if today >= free else f'Over on {free:%d %b %Y} at the earliest, if no new case comes.')
        label = 'Can be declared over' if today >= free and not miss else 'Going on'
        due = free
    elif reg == 'hygiene':
        o, c = sum(d.get(f'o{n}') or 0 for n in range(1, 6)), sum(d.get(f'd{n}') or 0 for n in range(1, 6))
        p, t = 100 * c / o, d.get('target') or 85
        more = {'pct': round(p)}
        say('ok' if p >= t else 'soon' if p >= t - 15 else 'late', f'{c} of {o} times hands were cleaned. Your target is {t}%.')
        worst = min((n for n in range(1, 6) if d.get(f'o{n}')), key=lambda n: (d.get(f'd{n}') or 0) / d[f'o{n}'])
        if p < t:
            lines.append(f'Weakest: moment {worst}.')
        label = f'{p:.0f}%'
    elif reg == 'report':
        label = 'On' if d.get('on') else 'Off'
        if d.get('last'):
            lines.append(f'Last sent on {d["last"][:10]}.')
        if d.get('on'):
            lines.append(f'Next one on {next_send(d["every"], today):%d %b %Y}.')
    return {'level': max(lv, key=RANK.get), 'label': label, 'lines': lines, 'due': due, 'more': more}


def currency(rows, today, days=90, need=3):
    """Pilot currency per pilot and type from the log. Aircraft and full flight simulator count."""
    who = {}
    for r in rows:
        if r['kind'] in ('aircraft', 'sim'):
            who.setdefault((r['person'].lower(), r['type'].lower()), [r['person'], r['type'], []])[2].append(r)
    out = []
    for name, typ, ev in who.values():
        def until(key):
            """Last day on which `need` events are inside the window, or None."""
            left = need
            for r in sorted(ev, key=lambda x: x['day'], reverse=True):
                left -= r.get(key) or 0
                if left <= 0:
                    return day_of(r['day']) + timedelta(days=days)
            return None
        t, ld, nt = until('takeoffs'), until('landings'), until('night')
        end = min(t, ld) if t and ld else None
        ok = bool(end and end >= today)
        hrs = sum(r.get('hours') or 0 for r in ev if r['kind'] == 'aircraft' and day_of(r['day']) > today - timedelta(days=28))
        level = 'stop' if not ok else 'soon' if end <= today + timedelta(days=14) else 'ok'
        text = [f'Current until {end:%d %b %Y}.' if ok else (f'Not current since {end:%d %b %Y}.' if end else 'Not current yet.') + ' Needs 3 take-offs and 3 landings before flying with passengers.',
                f'At night: current until {nt:%d %b %Y}.' if nt and nt >= today else 'At night: not current.', f'{hrs:g} flight hours in the last 28 days.']
        out.append({'title': f'{name}, {typ}', 'level': level, 'label': 'Current' if level == 'ok' else 'Ends soon' if level == 'soon' else 'Not current', 'lines': text})
    return sorted(out, key=lambda x: (-RANK[x['level']], x['title']))


def summary(reg, rows, ctx):
    """Cards above the list. rows: [data]"""
    today = ctx['today']
    if reg == 'flight':
        return currency(rows, today)
    if reg == 'hygiene':
        w = {}
        for r in rows:
            if day_of(r['day']) > today - timedelta(days=90):
                x = w.setdefault(r['ward'].lower(), [r['ward'], 0, 0, r.get('target') or 85])
                x[1] += sum(r.get(f'o{n}') or 0 for n in range(1, 6))
                x[2] += sum(r.get(f'd{n}') or 0 for n in range(1, 6))
        return [{'title': n, 'level': 'ok' if 100 * c / o >= t else 'soon' if 100 * c / o >= t - 15 else 'late', 'label': f'{100 * c / o:.0f}%', 'lines': [f'{c} of {o} times in the last 90 days.' + ('' if o >= 200 else ' Too few to be sure: the WHO advises about 200.')]}
                for n, o, c, t in sorted(w.values(), key=lambda x: x[2] / x[1]) if o]
    if reg == 'infection':
        w = {}
        for r in rows:
            age = (today - day_of(r['day'])).days
            if age < 180:
                x = w.setdefault(r['type'], [[0, 0, True], [0, 0, True]])[0 if age < 90 else 1]
                x[0] += r['cases']
                x[1] += r.get('base') or 0
                x[2] = x[2] and bool(r.get('base'))
        out = []
        for k, (a, b) in w.items():
            f, unit = (100, '%') if k == 'ssi' else (1000, ' per 1,000 days')
            ra, rb = (f * x[0] / x[1] if x[1] and x[2] else None for x in (a, b))
            up = ra is not None and rb is not None and ra > rb
            out.append({'title': INFECTIONS[k], 'level': 'late' if up else 'ok' if ra is not None and rb is not None else 'info', 'label': f'{ra:.2f}{unit}' if ra is not None else f'{a[0]} cases',
                        'lines': [f'{a[0]} new case{"" if a[0] == 1 else "s"} in the last 90 days.', f'The 90 days before: {rb:.2f}{unit}.' if rb is not None else f'The 90 days before: {b[0]} cases.'] + (['Small numbers change a lot by chance.'] if a[0] + b[0] < 10 else [])})
        return sorted(out, key=lambda x: x['title'])
    if reg == 'tool':
        out = [r for r in rows if r.get('out')]
        miss = [r for r in rows if r.get('missing')]
        return [{'title': 'Before you release the aircraft', 'level': 'stop' if miss else 'soon' if out else 'ok', 'label': f'{len(miss)} missing' if miss else f'{len(out)} still out' if out else 'All tools are in',
                 'lines': [f'{r["number"]} {r["name"]}: {"missing" if r.get("missing") else "with " + r["out"]["who"]}{" (" + (r.get("out") or r["missing"]).get("job") + ")" if (r.get("out") or r.get("missing") or {}).get("job") else ""}' for r in (miss + [x for x in out if not x.get("missing")])[:12]]}] if rows else []
    return []


def next_send(every, today):
    if every == 'week':
        return today + timedelta(days=(7 - today.weekday()) % 7 or 7)
    step = 3 if every == 'quarter' else 1
    m = today.month
    while True:
        m += 1
        if (m - 1) % step == 0:
            break
    return date(today.year + (m - 1) // 12, (m - 1) % 12 + 1, 1)


def is_send_day(every, today):
    return today.weekday() == 0 if every == 'week' else today.day == 1 and (every == 'month' or today.month in (1, 4, 7, 10))


def period(every, today):
    """The full period that ended before today: (first day, day after the last)."""
    if every == 'week':
        end = today - timedelta(days=today.weekday())
        return end - timedelta(days=7), end
    end = today.replace(day=1)
    if every == 'quarter':
        end = end.replace(month=(end.month - 1) // 3 * 3 + 1)
    m = end.month - (3 if every == 'quarter' else 1)
    return date(end.year + (m - 1) // 12, (m - 1) % 12 + 1, 1), end
