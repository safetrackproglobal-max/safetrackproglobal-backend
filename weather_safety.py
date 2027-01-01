"""Weather safety analysis for outdoor work (pure Python, no database).

Input: a WeatherAPI.com forecast.json response (current, forecast.forecastday[].hour[], air_quality, alerts).
Output: risk cards (heat, cold, air, wind, storm, rain, visibility, UV, dust, fire), each with what to do,
what can go wrong and which work is affected, an hourly outlook and the best working window.
Bands and their sources:
  - Heat: NWS heat index (Rothfusz) and OSHA heat risk levels (lower < 91 F, moderate 91-103, high 103-115,
    very high / extreme > 115 F). WBGT is an ESTIMATE for shade (Australian BoM formula), not a measurement.
  - Cold: Environment Canada wind chill and frostbite bands.
  - Air: US EPA AQI categories (index 1-6 as sent by the weather service); WHO 2021 24-hour guidelines
    (PM2.5 15 ug/m3, PM10 45 ug/m3) for context.
  - UV: WHO UV index categories.
  - Wind limits are common equipment ratings (MEWPs often 12.5 m/s, many crane charts 9.8 m/s): the machine's
    own chart always wins.
"""
import math
import re

LEVELS = ['low', 'moderate', 'high', 'extreme']
LEVEL_TEXT = {'low': 'Low', 'moderate': 'Moderate', 'high': 'High', 'extreme': 'Extreme'}

# Midday outdoor-work bans (month, day) ranges; the ministry's current decision always wins.
MIDDAY_RULES = {
    'qatar': ('Qatar', (6, 1), (9, 15), '10:00-15:30',
              'Outdoor work is banned 10:00-15:30 from 1 June to 15 September, and must stop at any time the WBGT goes above 32.1 C '
              '(Ministerial Decision No. 17 of 2021).'),
    'united arab emirates': ('UAE', (6, 15), (9, 15), '12:30-15:00', 'Midday break for outdoor work 12:30-15:00 from 15 June to 15 September.'),
    'saudi arabia': ('Saudi Arabia', (6, 15), (9, 15), '12:00-15:00', 'Outdoor work in the sun is banned 12:00-15:00 from 15 June to 15 September.'),
    'kuwait': ('Kuwait', (6, 1), (8, 31), '11:00-16:00', 'Outdoor work is banned 11:00-16:00 from 1 June to 31 August.'),
    'oman': ('Oman', (6, 1), (8, 31), '12:30-15:30', 'Outdoor construction work stops 12:30-15:30 from 1 June to 31 August.'),
}


def _f(v, d=None):
    try:
        x = float(v)
        return x if math.isfinite(x) else d
    except (TypeError, ValueError):
        return d


def _max_level(*levels):
    return max((l for l in levels if l in LEVELS), key=LEVELS.index, default='low')


def heat_index_c(t_c, rh):
    """NWS heat index (Rothfusz regression with the NWS adjustments). Below 26.7 C it is about the air temperature."""
    t_c, rh = _f(t_c), _f(rh)
    if t_c is None or rh is None:
        return None
    t = t_c * 9 / 5 + 32
    simple = 0.5 * (t + 61.0 + (t - 68.0) * 1.2 + rh * 0.094)
    if (simple + t) / 2 < 80:
        hi = simple
    else:
        hi = (-42.379 + 2.04901523 * t + 10.14333127 * rh - 0.22475541 * t * rh - 0.00683783 * t * t
              - 0.05481717 * rh * rh + 0.00122874 * t * t * rh + 0.00085282 * t * rh * rh - 0.00000199 * t * t * rh * rh)
        if rh < 13 and 80 <= t <= 112:
            hi -= ((13 - rh) / 4) * math.sqrt((17 - abs(t - 95)) / 17)
        elif rh > 85 and 80 <= t <= 87:
            hi += ((rh - 85) / 10) * ((87 - t) / 5)
    return round((hi - 32) * 5 / 9, 1)


def wbgt_shade_estimate(t_c, rh):
    """Australian BoM approximation for WBGT in shade, moderate wind. An estimate only."""
    t_c, rh = _f(t_c), _f(rh)
    if t_c is None or rh is None:
        return None
    e = rh / 100 * 6.105 * math.exp(17.27 * t_c / (237.7 + t_c))
    return round(0.567 * t_c + 0.393 * e + 3.94, 1)


def heat_level(hi_c):
    if hi_c is None:
        return 'low'
    f = hi_c * 9 / 5 + 32
    if f < 91:
        return 'low'
    if f < 103:
        return 'moderate'
    if f <= 115:
        return 'high'
    return 'extreme'


def wind_chill_c(t_c, wind_kph):
    t_c, v = _f(t_c), _f(wind_kph)
    if t_c is None or v is None or t_c > 10 or v <= 4.8:
        return None
    return round(13.12 + 0.6215 * t_c - 11.37 * v ** 0.16 + 0.3965 * t_c * v ** 0.16, 1)


def _gust_ms(h):
    g = _f(h.get('gust_kph'))
    w = _f(h.get('wind_kph'))
    best = max([x for x in (g, w) if x is not None], default=None)
    return round(best / 3.6, 1) if best is not None else None


def _cond(h):
    return ((h.get('condition') or {}).get('text') or '').lower()


def _hour_level(h):
    hi = heat_index_c(h.get('temp_c'), h.get('humidity'))
    lv = heat_level(hi)
    g = _gust_ms(h) or 0
    if g >= 20:
        lv = _max_level(lv, 'extreme')
    elif g >= 12.5:
        lv = _max_level(lv, 'high')
    elif g >= 9.8:
        lv = _max_level(lv, 'moderate')
    if 'thunder' in _cond(h):
        lv = _max_level(lv, 'high')
    if (_f(h.get('vis_km'), 10) or 10) < 1:
        lv = _max_level(lv, 'moderate')
    return lv, hi


def analyse(data, today=None, lifts=None):
    """data: WeatherAPI forecast JSON. lifts: [{'ref', 'title', 'wind_limit_ms', 'planned_start'}] approved for today."""
    data = data if isinstance(data, dict) else {}
    cur = data.get('current') if isinstance(data.get('current'), dict) else {}
    loc = data.get('location') if isinstance(data.get('location'), dict) else {}
    fc = data.get('forecast') if isinstance(data.get('forecast'), dict) else {}
    days = [d for d in (fc.get('forecastday') or []) if isinstance(d, dict)]
    hours_all = [h for d in days[:2] for h in (d.get('hour') or [])]
    local_now = str(loc.get('localtime') or '')
    now_key = local_now[:13]  # 'YYYY-MM-DD HH'
    upcoming = [h for h in hours_all if str(h.get('time') or '')[:13] >= now_key][:24] if now_key else hours_all[:24]
    today_hours = [h for h in (days[0].get('hour') if days else []) or []]

    t = _f(cur.get('temp_c'))
    rh = _f(cur.get('humidity'))
    hi = heat_index_c(t, rh)
    wbgt = wbgt_shade_estimate(t, rh)
    risks = []

    def add(key, label, level, value, summary, measures, incidents, impact, basis):
        risks.append({'key': key, 'label': label, 'level': level, 'level_text': LEVEL_TEXT[level], 'value': value,
                      'summary': summary, 'measures': measures, 'incidents': incidents, 'impact': impact, 'basis': basis})

    # ── heat ──
    peak = None
    for h in today_hours:
        hh = heat_index_c(h.get('temp_c'), h.get('humidity'))
        if hh is not None and (peak is None or hh > peak[0]):
            peak = (hh, str(h.get('time') or '')[11:16], _f(h.get('temp_c')))
    lv_now = heat_level(hi)
    lv_peak = heat_level(peak[0]) if peak else lv_now
    lv = _max_level(lv_now, lv_peak)
    heat_measures = {
        'low': ['Drinking water close to the work; remind people to drink', 'Know the signs of heat illness and who gives first aid'],
        'moderate': ['A cup of water every 15-20 minutes, even when not thirsty', 'Rest breaks in shade; plan heavy work for the cooler hours',
                     'Watch new and returning workers closely: they are not used to the heat yet', 'Review heat illness signs at the toolbox talk'],
        'high': ['Move heavy work to early morning or evening', 'Buddy system: workers check on each other', 'Shaded or cooled rest areas and set work/rest cycles',
                 'Supervisor checks workers regularly; cool water, electrolytes for long shifts', 'Light-coloured, breathable clothing; cooling vests if available'],
        'extreme': ['Stop non-essential outdoor work in the hottest hours', 'Strict work/rest cycles with a supervisor timing them',
                    'Cooled rest area and a plan to cool and get medical help for anyone who collapses', 'Only acclimatised, fit workers outdoors; nobody works alone'],
    }[lv]
    if wbgt is not None and wbgt > 32.1:
        heat_measures = heat_measures + [f'Estimated WBGT {wbgt} C is above 32.1 C: in Qatar outdoor work must stop. Measure WBGT on site to confirm.']
    add('heat', 'Heat stress', lv,
        f'Feels like {hi} C now' + (f', peak {peak[0]} C at {peak[1]}' if peak else '') + (f' · WBGT about {wbgt} C (shade estimate)' if wbgt is not None else ''),
        {'low': 'Heat risk is low now.', 'moderate': 'Heat can cause illness in long or heavy work.',
         'high': 'High heat stress: heat exhaustion and heat stroke are likely without controls.',
         'extreme': 'Extreme heat: heat stroke can kill. Outdoor work needs strict control or must stop.'}[lv],
        heat_measures,
        ['Heat exhaustion and heat stroke', 'Dizziness causing falls from height', 'Burns from hot metal surfaces', 'More mistakes as people tire'] if lv != 'low' else [],
        ['Outdoor construction, roofing and road work', 'Work in PPE that traps heat (chemical suits, welding)', 'Confined spaces and plant rooms'] if lv != 'low' else [],
        'NWS heat index, OSHA heat risk levels; WBGT is an estimate for shade')

    # ── cold ──
    wc = wind_chill_c(t, cur.get('wind_kph'))
    if wc is not None or (t is not None and t <= 5):
        x = wc if wc is not None else t
        clv = 'low' if x > -10 else 'moderate' if x > -28 else 'high' if x > -40 else 'extreme'
        if t is not None and t <= 5 and (_f(cur.get('precip_mm'), 0) or 0) > 0:
            clv = _max_level(clv, 'moderate')
        add('cold', 'Cold stress', clv, f'Wind chill {x} C',
            'Cold and wet weather drains body heat.' if clv == 'low' else 'Cold stress: frostbite and hypothermia are possible.',
            ['Layered, dry clothing, gloves and a warm hat', 'Warm breaks and hot drinks', 'Change out of wet clothes quickly', 'Watch for shivering, confusion and numb fingers'],
            ['Hypothermia', 'Frostbite of fingers, ears and face', 'Slips on ice', 'Loss of grip and dexterity'],
            ['All outdoor work', 'Work at height (grip and footing)', 'Vehicle movements on icy ground'], 'Environment Canada wind chill bands')

    # ── air quality ──
    aq = cur.get('air_quality') if isinstance(cur.get('air_quality'), dict) else {}
    idx = int(_f(aq.get('us-epa-index'), 0) or 0)
    pm25, pm10 = _f(aq.get('pm2_5')), _f(aq.get('pm10'))
    if idx:
        alv = {1: 'low', 2: 'low', 3: 'moderate', 4: 'high', 5: 'extreme', 6: 'extreme'}.get(idx, 'low')
        name = {1: 'Good', 2: 'Moderate', 3: 'Unhealthy for sensitive groups', 4: 'Unhealthy', 5: 'Very unhealthy', 6: 'Hazardous'}.get(idx, '')
        parts = []
        if pm25 is not None:
            parts.append(f'PM2.5 {round(pm25)} ug/m3' + (' (above WHO 24-h guideline 15)' if pm25 > 15 else ''))
        if pm10 is not None:
            parts.append(f'PM10 {round(pm10)} ug/m3' + (' (above WHO 24-h guideline 45)' if pm10 > 45 else ''))
        measures = {
            'low': ['No special measures for most people'] + (['People with asthma or heart conditions should take it easy outdoors'] if idx == 2 else []),
            'moderate': ['Workers with asthma, heart or lung conditions: limit heavy outdoor work and keep reliever inhalers on them',
                         'Damp down dust from your own work (water sprays, covered loads)'],
            'high': ['Cut heavy outdoor work and add more rest breaks', 'Offer fitted particle respirators (N95 / FFP2) to outdoor workers',
                     'Move what you can indoors; keep doors and windows closed and set ventilation to recirculate', 'Damp down site dust'],
            'extreme': ['Postpone non-essential outdoor work', 'Respirators (N95 / FFP2 or better) under a fit-tested respirator programme for any outdoor work',
                        'Keep people indoors with filtered air', 'Check on workers with lung or heart conditions'],
        }[alv]
        add('air', 'Air quality', alv, f'{name} (EPA index {idx})' + (' · ' + ', '.join(parts) if parts else ''),
            {'low': 'Air quality is acceptable.', 'moderate': 'Sensitive people may feel the effects.',
             'high': 'Everyone may feel effects; sensitive people more seriously.', 'extreme': 'Health warning for everyone working outdoors.'}[alv],
            measures,
            ['Breathing problems and asthma attacks', 'Worse heart conditions', 'Eye and throat irritation'] if alv != 'low' else [],
            ['Heavy outdoor labour', 'Dusty tasks (cutting, grinding, earthworks)', 'Workers with health conditions'] if alv != 'low' else [],
            'US EPA AQI categories; WHO 2021 air quality guidelines')

    # ── wind ──
    g_now = _gust_ms(cur)
    g_max, g_when = g_now, 'now'
    for h in upcoming[:12]:
        g = _gust_ms(h)
        if g is not None and (g_max is None or g > g_max):
            g_max, g_when = g, str(h.get('time') or '')[11:16]
    if g_max is not None:
        wlv = 'low' if g_max < 9.8 else 'moderate' if g_max < 12.5 else 'high' if g_max < 20 else 'extreme'
        add('wind', 'Wind', wlv, f'Gusts up to {g_max} m/s ({round(g_max * 3.6)} km/h)' + (f' around {g_when}' if g_when != 'now' else ' now'),
            {'low': 'Wind is not limiting most work.', 'moderate': 'Some crane lifts may be over their wind limit.',
             'high': 'Too windy for MEWPs and most crane lifts.', 'extreme': 'Dangerous wind: stop lifting and work at height; secure the site.'}[wlv],
            {'low': ['Keep checking the wind before lifts'],
             'moderate': ["Check each crane's load chart wind limit before every lift (many charts allow 9.8 m/s)", 'Large flat loads (panels, formwork) need a lower limit',
                          'Use tag lines; secure loose sheets and materials'],
             'high': ['Stop MEWP work (most are rated for 12.5 m/s)', 'Stop crane lifts unless the chart allows this wind for the duty',
                      'Secure loose materials, scaffold sheeting and site signs', 'Keep people away from edges at height'],
             'extreme': ['Stop all lifting and work at height', 'Put cranes into their out-of-service condition (free slew for tower cranes)',
                         'Tie down or remove anything that can blow away', 'Keep people out of the area under scaffolds and fences']}[wlv],
            ['Dropped or swinging loads', 'Falls from height', 'Flying debris and falling materials', 'Scaffold sheeting and fence panels blown over'] if wlv != 'low' else [],
            ['Cranes and lifting', 'MEWPs, scaffolds and roof work', 'Hot work (sparks carried further)'] if wlv != 'low' else [],
            "Common equipment wind ratings; the machine's own chart wins")

    # ── thunderstorms ──
    storm_hours = [str(h.get('time') or '')[11:16] for h in upcoming[:12] if 'thunder' in _cond(h)]
    if 'thunder' in _cond(cur) or storm_hours:
        add('storm', 'Thunderstorms', 'high', 'Thunder now' if 'thunder' in _cond(cur) else f'Possible thunder at {", ".join(storm_hours[:4])}',
            'Lightning can strike well ahead of a storm.',
            ['When thunder is heard, stop outdoor work and go to a building or vehicle', 'Wait 30 minutes after the last thunder before going back',
             'Lower crane booms where the maker says so; keep off scaffolds and roofs', 'Stop refuelling and work near tall metal structures'],
            ['Lightning strike', 'Crane and scaffold strikes', 'Flash flooding'], ['Cranes, work at height, open ground, refuelling'], '30/30 lightning safety rule')

    # ── rain ──
    rain_mm = _f(cur.get('precip_mm'), 0) or 0
    rain_chance = max([_f(h.get('chance_of_rain'), 0) or 0 for h in upcoming[:12]], default=0)
    heavy = max([_f(h.get('precip_mm'), 0) or 0 for h in upcoming[:12]], default=0)
    if rain_mm > 0 or rain_chance >= 60:
        rlv = 'high' if max(heavy, rain_mm) >= 7.6 else 'moderate'
        add('rain', 'Rain', rlv, f'{rain_mm} mm now, up to {round(max(heavy, rain_mm), 1)} mm in an hour, {round(rain_chance)}% chance in the next 12 hours',
            'Wet surfaces, water in excavations and electrical risks.',
            ['Check excavations and trench supports after rain; pump out water', 'Cover electrical equipment and check RCDs',
             'Clear walkways and ladders; use anti-slip mats', 'Slow down site vehicles'],
            ['Slips and falls', 'Trench and excavation collapse', 'Electric shock', 'Vehicles sliding'], ['Earthworks, excavations, electrical work, roofs'],
            'Heavy rain: 7.6 mm per hour or more')

    # ── visibility ──
    vis = _f(cur.get('vis_km'))
    if vis is not None and vis < 2:
        vlv = 'high' if vis < 0.5 else 'moderate'
        add('visibility', 'Poor visibility', vlv, f'{vis} km',
            'Drivers and crane operators may not see people or loads.',
            ['Banksmen for every reversing vehicle and plant move', 'Lights on; high-visibility clothing for everyone',
             'Stop lifts where the operator or signaller cannot see the whole load path'],
            ['Vehicle and pedestrian collisions', 'Loads striking people or structures'], ['Traffic on site, cranes, marine and port work'], 'Site practice')

    # ── UV ──
    uv = _f(cur.get('uv'))
    uv_peak = max([_f(h.get('uv'), 0) or 0 for h in today_hours], default=uv or 0)
    u = max(uv or 0, uv_peak)
    if u >= 3:
        ulv = 'low' if u < 6 else 'moderate' if u < 8 else 'high' if u < 11 else 'extreme'
        add('uv', 'Sun / UV', ulv, f'UV index {round(u)}' + (' (peak today)' if uv_peak > (uv or 0) else ''),
            'Sunburn and long-term skin damage.',
            ['Long sleeves, hat with neck flap and UV-rated safety glasses', 'Sunscreen SPF 30+ reapplied every 2 hours', 'Shade for breaks'],
            ['Sunburn', 'Eye damage', 'Skin cancer over years'], ['All outdoor work around midday'], 'WHO UV index categories')

    # ── dust / sand ──
    cond = _cond(cur)
    if 'dust' in cond or 'sand' in cond or (pm10 is not None and pm10 > 150):
        add('dust', 'Dust / sand', 'high' if (vis or 10) < 1 else 'moderate', f'{cond or "dusty air"}' + (f', PM10 {round(pm10)} ug/m3' if pm10 else ''),
            'Blowing dust affects breathing, eyes and visibility.',
            ['Sealed goggles and particle respirators (N95 / FFP2)', 'Stop lifts if the load cannot be seen', 'Cover stockpiles and wet down haul roads'],
            ['Eye injuries', 'Breathing problems', 'Collisions in low visibility'], ['Earthworks, haul roads, lifting'], 'Site practice')

    # ── fire (hot work) ──
    if t is not None and rh is not None and t >= 30 and rh <= 30 and (_f(cur.get('wind_kph'), 0) or 0) >= 20:
        add('fire', 'Fire spread', 'high', f'{t} C, humidity {rh}%, wind {cur.get("wind_kph")} km/h',
            'Hot, dry and windy: sparks start fires easily and fires spread fast.',
            ['Extra fire watch for hot work and keep it for at least 30 minutes after', 'Clear combustibles and wet down the area', 'Extinguishers at every hot-work point'],
            ['Grass and material fires from sparks', 'Vehicle and plant fires'], ['Hot work: welding, cutting, grinding'], 'Site practice')

    # ── hourly outlook ──
    hourly = []
    for h in upcoming[:24]:
        lvh, hih = _hour_level(h)
        hourly.append({'time': str(h.get('time') or '')[11:16], 'date': str(h.get('time') or '')[:10], 'temp_c': _f(h.get('temp_c')),
                       'feels_c': hih, 'gust_ms': _gust_ms(h), 'rain_pct': _f(h.get('chance_of_rain')), 'uv': _f(h.get('uv')),
                       'thunder': 'thunder' in _cond(h), 'level': lvh})
    best = None
    work = [x for x in hourly if '05:00' <= x['time'] <= '19:00']
    run = []
    for x in work + [None]:
        if x is not None and x['level'] == 'low':
            run.append(x)
            continue
        if len(run) >= 2 and (best is None or len(run) > len(best)):
            best = list(run)
        run = []
    window = f"{best[0]['time']}-{best[-1]['time'][:2]}:59" if best else None

    # ── midday rule ──
    rule = None
    country = (loc.get('country') or '').strip().lower()
    if country in MIDDAY_RULES and today is not None:
        name, start, end, hours, text = MIDDAY_RULES[country]
        md = (today.month, today.day)
        rule = {'country': name, 'active': start <= md <= end, 'hours': hours, 'text': text}

    # ── today's lifts against the wind ──
    lift_flags = []
    for lp in (lifts or []):
        lim = _f(lp.get('wind_limit_ms'))
        if lim is not None and g_max is not None and g_max > lim:
            lift_flags.append({'ref': lp.get('ref'), 'title': lp.get('title'), 'id': lp.get('id'), 'limit_ms': lim, 'gust_ms': g_max,
                               'text': f"{lp.get('ref')} {lp.get('title')}: wind limit {lim} m/s, gusts up to {g_max} m/s expected"})

    overall = _max_level(*[r['level'] for r in risks]) if risks else 'low'
    order = sorted(risks, key=lambda r: -LEVELS.index(r['level']))
    headline = (f"{LEVEL_TEXT[overall]} weather risk for outdoor work" +
                (f": {', '.join(r['label'].lower() for r in order if r['level'] == overall)}" if overall != 'low' else '.'))
    al = data.get('alerts') if isinstance(data.get('alerts'), dict) else {}
    alerts = [{'headline': a.get('headline') or a.get('event'), 'severity': a.get('severity'), 'expires': a.get('expires')}
              for a in (al.get('alert') or [])[:5] if isinstance(a, dict)]
    return {'location': {'name': loc.get('name'), 'region': loc.get('region'), 'country': loc.get('country'), 'localtime': loc.get('localtime')},
            'overall': overall, 'overall_text': LEVEL_TEXT[overall], 'headline': headline, 'risks': order, 'hourly': hourly,
            'best_window': window, 'midday_rule': rule, 'lifts': lift_flags, 'official_alerts': alerts,
            'now': {'temp_c': t, 'feels_c': hi, 'humidity': rh, 'wbgt_est_c': wbgt, 'gust_ms': g_now, 'uv': uv, 'vis_km': vis,
                    'aqi_index': idx or None, 'condition': (cur.get('condition') or {}).get('text')}}


def ai_prompt(a):
    """Compact facts for the AI briefing (rounded so the cache works hour to hour)."""
    lines = [f"Location: {a['location'].get('name')}, {a['location'].get('country')} at {a['location'].get('localtime')}",
             f"Overall: {a['overall_text']}. {a['headline']}"]
    n = a['now']
    lines.append(f"Now: {n.get('condition')}, {n.get('temp_c')} C, feels {n.get('feels_c')} C, humidity {n.get('humidity')}%, "
                 f"gusts {n.get('gust_ms')} m/s, UV {n.get('uv')}, visibility {n.get('vis_km')} km, EPA AQI index {n.get('aqi_index')}, WBGT estimate {n.get('wbgt_est_c')} C")
    for r in a['risks']:
        lines.append(f"- {r['label']}: {r['level_text']} ({r['value']}). Key measures: {'; '.join(r['measures'][:3])}")
    if a.get('best_window'):
        lines.append(f"Best working window today: {a['best_window']}")
    if a.get('midday_rule') and a['midday_rule'].get('active'):
        lines.append(f"Legal midday rule in force: {a['midday_rule']['text']}")
    for lf in a.get('lifts') or []:
        lines.append(f"Lift plan affected: {lf['text']}")
    peak = [h for h in a.get('hourly') or [] if h['level'] in ('high', 'extreme')][:6]
    if peak:
        lines.append('High-risk hours: ' + ', '.join(f"{h['time']} ({h['level']})" for h in peak))
    return '\n'.join(re.sub(r'\s+', ' ', l) for l in lines)[:3500]


AI_SYSTEM = ("You write short weather safety briefings for supervisors of outdoor workers (construction, oil and gas, ports, "
             "mining, utilities). Use ONLY the facts given; never invent numbers, laws or forecasts. Plain English, short "
             "sentences, no emojis. Return JSON: {\"briefing\": string (at most 110 words, what matters today and why), "
             "\"toolbox_points\": [3 to 5 short sentences a supervisor can read out], \"supervisor_actions\": [3 to 6 short "
             "imperative actions, most important first], \"watch_for\": [2 to 4 warning signs or triggers to stop work]}")


# ---- one town, one day: what the forecast of the rest of today means for site work (public home page)
def pick_town(found, rest=''):
    """The best match of the place search. rest = what was typed after the comma (country, region), if anything."""
    rows = [r for r in found or [] if isinstance(r, dict) and _f(r.get('latitude')) is not None and _f(r.get('longitude')) is not None]
    want = (rest or '').strip().lower()
    if want:
        for r in rows:
            if any(want in str(r.get(k) or '').lower() for k in ('country', 'admin1', 'admin2')) or want == str(r.get('country_code') or '').lower():
                return r
        return None
    return rows[0] if rows else None


def town_check(fc, now_utc):
    """Open-Meteo hourly answer (m/s, C, mm) -> wind, heat or cold, rain. Covers the hours left today; after 17:00 it covers tomorrow."""
    from datetime import datetime, timedelta
    h = (fc or {}).get('hourly') or {}
    times = h.get('time') or []
    here = now_utc + timedelta(seconds=int(_f(fc.get('utc_offset_seconds'), 0)))
    day, first = here.date(), here.hour
    when = 'today'
    if first >= 17:
        day, first, when = day + timedelta(days=1), 6, 'tomorrow'
    pick = [i for i, t in enumerate(times) if t[:10] == day.isoformat() and first <= int(t[11:13]) <= 19]
    col = lambda k: [(i, _f((h.get(k) or [])[i])) for i in pick if i < len(h.get(k) or []) and _f((h.get(k) or [])[i]) is not None]
    gust, temp, hum, rain, code = col('wind_gusts_10m') or col('wind_speed_10m'), col('temperature_2m'), dict(col('relative_humidity_2m')), col('precipitation'), col('weather_code')
    if not gust or not temp or not rain:
        return None
    clock = lambda i: times[i][11:16]
    rows = []
    gi, g = max(gust, key=lambda x: x[1])
    if g >= 12.5:
        lv, d = 'stop', f'Above the limit of many cranes and lifting platforms. Strongest around {clock(gi)}. Move the lift to a calmer hour.'
    elif g >= 9.8:
        lv, d = 'watch', f'Near the limit of many cranes. Strongest around {clock(gi)}. Measure the wind at the crane.'
    else:
        lv, d = 'ok', 'Below the limit of most cranes. Check the limit of yours.'
    rows.append({'key': 'wind', 'label': 'Wind gusts', 'value': f'{g:.0f} m/s', 'level': lv, 'advice': d})
    felt = [(i, heat_index_c(t, hum.get(i, 50)) if t >= 26.7 else t) for i, t in temp]
    hi_i, hi = max(felt, key=lambda x: x[1])
    lo_i, lo = min(temp, key=lambda x: x[1])
    band = heat_level(hi)
    if band in ('high', 'extreme'):
        lv, d = 'stop', f'Dangerous heat, worst around {clock(hi_i)}. Move heavy work to the early morning. Water, shade and long breaks.'
    elif band == 'moderate':
        lv, d = 'watch', f'Hot, worst around {clock(hi_i)}. Plan extra breaks, water and shade.'
    elif lo <= 0:
        lv, d = 'watch', 'Frost. Watch for ice on ladders, scaffolds and walkways.'
    else:
        lv, d = 'ok', 'No heat warning. Keep water close to the work.'
    rows.append({'key': 'heat', 'label': 'Cold' if lo <= 0 and band == 'low' else 'Heat', 'value': f'{lo:.0f} °C' if lo <= 0 and band == 'low' else f'feels like {hi:.0f} °C',
                 'level': lv, 'advice': d})
    mm = sum(x for _, x in rain)
    storm = next((i for i, c in code if c in (95, 96, 99)), None)
    if storm is not None:
        lv, d = 'stop', f'Thunderstorms possible from {clock(storm)}. Stop lifting and work at height when you hear thunder.'
    elif mm >= 20:
        lv, d = 'stop', 'Heavy rain. Check trenches, slopes and drains before anyone goes in.'
    elif mm >= 2:
        lv, d = 'watch', 'Wet ladders, decks and ground. Check the trenches after the rain.'
    else:
        lv, d = 'ok', 'Little or no rain expected.'
    rows.append({'key': 'rain', 'label': 'Rain', 'value': f'{mm:.0f} mm' if mm >= 1 or mm == 0 else 'under 1 mm', 'level': lv, 'advice': d})
    return {'when': when, 'date': day.isoformat(), 'from': clock(pick[0]), 'to': clock(pick[-1]), 'rows': rows}
