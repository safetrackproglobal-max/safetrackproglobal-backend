"""Safety rules on top of the detector: turns per-frame detections into violations and incidents.

The detector only says *what* is in a frame. Most real safety events need time, space and context, which this module adds:
tracking (same person / vehicle across frames), persistence (an event must last N seconds, so one bad frame is not an alarm),
speed, zones drawn per camera, and relations between objects (person under a load, phone in a forklift cab, welding with no
extinguisher). Works for fixed CCTV (frames over time) and for single phone photos (use `check_photo`).

No web framework or model code here: input is plain detections, output is plain event dicts, so it can be unit-tested and
reused by the platform, the public API and an edge box.

Detection: {'cls': str, 'conf': float, 'box': [x1, y1, x2, y2]} in pixels.
Zone: {'id', 'name', 'kind', 'polygon': [[x, y], ...] in pixels or 0-1 fractions, optional 'max_people', 'ppe': [...]}
  kinds: 'restricted' (nobody allowed), 'pedestrian' (walkway: no vehicles), 'vehicle' (vehicle lane: no people on foot),
         'ppe' (extra PPE required inside), 'exit' (keep clear), 'height' (edge / roof: harness required), 'hot_work'.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

# ------------------------------------------------------------------ catalogue
# key -> (title, category, severity 1-5, controls in hierarchy order, reference)
RULES = {
    'no_hardhat': ('Person without a hard hat', 'PPE', 4, ['Stop and fit a hard hat before re-entering', 'Secure overhead work and materials', 'Hard hats mandatory at the entrance'], 'OSHA 1926.100 / 1910.135'),
    'no_vest': ('Person without a high-visibility vest', 'PPE', 3, ['Issue a hi-vis vest', 'Separate people from vehicles', 'Hi-vis mandatory where vehicles move'], 'ANSI/ISEA 107'),
    'no_goggles': ('Person without eye protection', 'PPE', 3, ['Issue eye protection for the task', 'Guard the source of particles or splashes'], 'OSHA 1910.133'),
    'no_gloves': ('Person without gloves', 'PPE', 2, ['Issue gloves suited to the hazard'], 'OSHA 1910.138'),
    'no_mask': ('Person without a mask / respirator', 'PPE', 3, ['Issue and fit-check the respirator', 'Control dust or fumes at the source'], 'OSHA 1910.134'),
    'no_face_shield': ('Person without a face shield', 'PPE', 3, ['Issue a face shield for splash / grinding work'], 'OSHA 1910.133'),
    'no_gown': ('Person without a gown / coverall', 'PPE', 3, ['Gown or coverall before entering the area', 'Keep clean and dirty areas separate'], 'OSHA 1910.1030 bloodborne pathogens; 1910.132'),
    'no_ear_protection': ('Person without hearing protection', 'PPE', 2, ['Issue ear defenders in marked noise zones', 'Reduce noise at the source'], 'OSHA 1910.95'),
    'height_no_harness': ('Work at height with no harness seen', 'Work at height', 5, ['Stop the work until fall protection is in place', 'Guardrails or a platform first', 'Harness clipped to an anchor'], 'OSHA 1926.501 / 1926.502(d)'),
    'person_down': ('Person down', 'Emergency', 5, ['Send help now and check the person', 'Secure the area', 'Report and investigate'], 'OSHA 1910.151'),
    'vehicle_near_person': ('Vehicle too close to a person (near miss)', 'Vehicles and people', 5, ['Separate walkways from vehicle routes with barriers', 'Speed limits and horns at blind corners', 'Eye contact rule before passing'], 'OSHA 1910.178 powered industrial trucks; 1926.601'),
    'person_in_vehicle_lane': ('Person on foot in a vehicle lane', 'Vehicles and people', 4, ['Use the marked walkway', 'Add barriers where people take short cuts'], 'OSHA 1910.178(n); ISO 45001 8.1.2'),
    'vehicle_in_walkway': ('Vehicle in a pedestrian walkway', 'Vehicles and people', 4, ['Keep vehicles to marked routes', 'Physical barriers between walkways and lanes'], 'OSHA 1910.178(n)'),
    'vehicle_speeding': ('Vehicle moving too fast', 'Vehicles and people', 4, ['Enforce the site speed limit', 'Speed limiters, speed bumps at crossings'], 'OSHA 1910.178(n)(8)'),
    'phone_while_driving': ('Phone use while driving a vehicle', 'Vehicles and people', 4, ['Stop and park before using a phone', 'Phone-free driving rule in the site induction'], 'OSHA 1910.178(n); site traffic plan'),
    'phone_use': ('Phone use in an operating area', 'Behaviour', 2, ['Use phones only in safe areas', 'Remind in the toolbox talk'], 'Site rules'),
    'restricted_zone': ('Person in a restricted zone', 'Access', 4, ['Leave the zone; entry only with a permit', 'Interlocked or locked access'], 'OSHA 1910.147 / 1910.212; site permit rules'),
    'zone_overcrowded': ('Too many people in a zone', 'Access', 3, ['Limit entry to the posted number'], 'Site rules'),
    'person_under_load': ('Person under a suspended load', 'Lifting and loads', 5, ['Nobody under or in the swing path of a load', 'Tag lines and a banksman', 'Mark the lift exclusion zone'], 'OSHA 1926.1425'),
    'smoking': ('Smoking or vaping on site', 'Fire and emergency', 3, ['Smoke only in the marked smoking area', 'Remind in the induction'], 'OSHA 1910.106 / site fire plan'),
    'smoking_near_flammables': ('Smoking near gas or chemicals', 'Fire and emergency', 5, ['Put it out now', 'No ignition sources near gas or flammables'], 'OSHA 1910.106 / 1926.151'),
    'hot_work_no_extinguisher': ('Hot work with no fire extinguisher in view', 'Fire and emergency', 4, ['Place an extinguisher within reach before hot work', 'Hot work permit and fire watch'], 'OSHA 1910.252(a)(2)'),
    'blocked_exit': ('Fire exit or extinguisher blocked', 'Fire and emergency', 4, ['Clear the exit / extinguisher now', 'Mark a keep-clear area on the floor'], 'OSHA 1910.37(a)(3) / 1910.157(c)(1)'),
    'fire': ('Fire', 'Fire and emergency', 5, ['Raise the alarm and evacuate', 'Fight only small fires if trained'], 'OSHA 1910.38 / 1910.157'),
    'smoke': ('Smoke', 'Fire and emergency', 3, ['Find the source; raise the alarm if it is a fire'], 'OSHA 1910.38'),
    'spill_unattended': ('Spill with no warning sign or cone', 'Walkways and housekeeping', 3, ['Cone it off and clean it', 'Fix the source'], 'OSHA 1910.22'),
    'sharps_unattended': ('Sharps left exposed', 'Health', 4, ['Put sharps in a sharps container straight after use', 'Container within arm\'s reach of the work'], 'OSHA 1910.1030(d)(4)(iii)'),
    'running': ('Person running in the work area', 'Behaviour', 2, ['Walk; remind in the toolbox talk', 'Check why people are rushing'], 'Site rules'),
    'cluttered_walkway': ('Blocked or cluttered walkway', 'Walkways and housekeeping', 3, ['Clear the walkway now'], 'OSHA 1910.22'),
    # movement over time (2026-12-07)
    'near_miss_vehicle_person': ('Near miss: vehicle closing fast on a person', 'Vehicles and people', 5, ['Stop the vehicle; check the person', 'Separate walkways and vehicle routes with barriers', 'Report it as a near miss and look at the route and speed'], 'OSHA 1910.178(n); ISO 45001 10.2 (near miss reporting)'),
    'vehicle_collision_risk': ('Two vehicles closing on each other', 'Vehicles and people', 4, ['Slow down and give way; one-way routes in tight aisles', 'Mirrors and warning lights at blind corners'], 'OSHA 1910.178(n)(4); site traffic plan'),
    'possible_collision': ('Possible collision between vehicles', 'Vehicles and people', 5, ['Stop both vehicles and check people and loads', 'Inspect the vehicles before further use', 'Report and investigate'], 'OSHA 1910.178(p); incident reporting'),
    'vehicle_near_hazard': ('Vehicle moving fast next to a hazard', 'Vehicles and people', 4, ['Slow down near hot work, gas cylinders and stacked loads', 'Barrier the hazard off from vehicle routes'], 'OSHA 1910.178(n)(8); NFPA 51B'),
    'falling_object': ('Object or load falling', 'Lifting and loads', 5, ['Keep people clear; check nobody was hit', 'Find out why it fell: stacking, securing, handling', 'Report it as an incident or near miss'], 'OSHA 1910.176(b) secure storage; 1926.250'),
    'unstable_stack': ('Leaning or too-tall stack', 'Storage and stacking', 4, ['Restack it square and stable; heaviest at the bottom', 'Limit stack height for the load and the base', 'Keep people out of the fall zone until it is fixed'], 'OSHA 1910.176(b); 1926.250(a)(1)'),
}
DIRECT = {   # detector class -> rule key, reported when it lasts `persist` seconds
    'NO-Hardhat': 'no_hardhat', 'NO-Safety Vest': 'no_vest', 'NO-Goggles': 'no_goggles', 'NO-Gloves': 'no_gloves', 'NO-Mask': 'no_mask',
    'Fall-Detected': 'person_down', 'Fire': 'fire', 'Smoke': 'smoke', 'Smoking': 'smoking', 'Cluttered-Walkway': 'cluttered_walkway',
}
PPE = {   # requirement key -> (positive class, negative class, rule key)
    'hardhat': ('Hardhat', 'NO-Hardhat', 'no_hardhat'), 'vest': ('Safety Vest', 'NO-Safety Vest', 'no_vest'),
    'goggles': ('Goggles', 'NO-Goggles', 'no_goggles'), 'gloves': ('Gloves', 'NO-Gloves', 'no_gloves'), 'mask': ('Mask', 'NO-Mask', 'no_mask'),
    'face_shield': ('Face-Shield', None, 'no_face_shield'), 'gown': ('Protective-Clothing', None, 'no_gown'),
    'ear': ('Ear-Protection', None, 'no_ear_protection'), 'harness': ('Safety-Harness', 'Missing-Harness', 'height_no_harness'),
}
SITE_PPE = {   # default PPE per industry (each site / zone can override)
    'construction': ['hardhat', 'vest'], 'oil_gas': ['hardhat', 'vest', 'goggles'], 'mining': ['hardhat', 'vest'],
    'manufacturing': ['goggles'], 'warehouse': ['vest'], 'aviation': ['vest'], 'maritime': ['hardhat', 'vest'],
    'hospital': ['mask', 'gloves'], 'lab': ['goggles', 'gloves', 'gown'], 'office': [],
}
VEHICLES = ('Forklift', 'Pallet-Truck', 'Site-Vehicle', 'Heavy-Machinery', 'Mobile-Robot')
HEIGHT = ('Aerial-Lift', 'Scaffolding')
FLAMMABLE = ('Gas-Cylinder', 'Chemical-Placard', 'Chemical-Spill')
BLOCKERS = ('Pallet', 'Construction-Debris', 'Cluttered-Walkway', 'Forklift', 'Pallet-Truck')
LEVEL_LIK = {'found': 4, 'inferred': 3, 'possible': 2}


# ------------------------------------------------------------------ geometry
def area(b):
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def inter(a, b):
    return area([max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])])


def iou(a, b):
    i = inter(a, b)
    return i / (area(a) + area(b) - i + 1e-9)


def foot(b):
    return ((b[0] + b[2]) / 2, b[3])


def center(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def gap(a, b):
    """Shortest distance between two boxes (0 if they touch)."""
    dx = max(b[0] - a[2], a[0] - b[2], 0)
    dy = max(b[1] - a[3], a[1] - b[3], 0)
    return math.hypot(dx, dy)


def in_poly(pt, poly):
    x, y = pt
    ok = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            ok = not ok
        j = i
    return ok


def center_in(inner, outer, pad=0.08):
    cx, cy = center(inner)
    w, h = outer[2] - outer[0], outer[3] - outer[1]
    return outer[0] - pad * w <= cx <= outer[2] + pad * w and outer[1] - pad * h <= cy <= outer[3] + pad * h


def risk(key, level):
    s = RULES[key][2] * LEVEL_LIK[level]
    return s, ('critical' if s >= 15 else 'high' if s >= 10 else 'medium' if s >= 5 else 'low')


# ------------------------------------------------------------------ tracking (IoU + distance, no extra packages)
@dataclass
class Track:
    id: int
    cls: str
    box: list
    conf: float
    first: float
    last: float
    hist: list = field(default_factory=list)       # [(t, box)]
    misses: int = 0

    def speed(self, window=1.5):
        """Body-heights (or box-heights) per second over the last `window` seconds, from the foot point."""
        pts = [(t, b) for t, b in self.hist if t >= self.last - window]
        if len(pts) < 3:
            return 0.0
        (t0, b0), (t1, b1) = pts[0], pts[-1]
        if t1 - t0 < 0.4:
            return 0.0
        h = max(1.0, sum(b[3] - b[1] for _, b in pts) / len(pts))
        (x0, y0), (x1, y1) = foot(b0), foot(b1)
        return math.hypot(x1 - x0, y1 - y0) / h / (t1 - t0)


class Tracker:
    def __init__(self, max_misses=15):
        self.tracks: dict[int, Track] = {}
        self.next_id = 1
        self.max_misses = max_misses

    def update(self, dets, t):
        used = set()
        for tr in sorted(self.tracks.values(), key=lambda x: -x.conf):
            best, bs = None, 0.0
            for i, d in enumerate(dets):
                if i in used or d['cls'] != tr.cls:
                    continue
                s = iou(tr.box, d['box'])
                if s < 0.2:   # allow a fast mover: centre within one box size
                    (cx, cy), (dx, dy) = center(tr.box), center(d['box'])
                    size = max(tr.box[2] - tr.box[0], tr.box[3] - tr.box[1], 1)
                    s = 0.19 if math.hypot(cx - dx, cy - dy) < size else 0
                if s > bs:
                    best, bs = i, s
            if best is not None:
                d = dets[best]
                used.add(best)
                tr.box, tr.conf, tr.last, tr.misses = d['box'], d['conf'], t, 0
                tr.hist.append((t, d['box']))
                tr.hist = tr.hist[-90:]
                d['track'] = tr.id
            else:
                tr.misses += 1
        for i, d in enumerate(dets):
            if i not in used:
                tr = Track(self.next_id, d['cls'], d['box'], d['conf'], t, t, [(t, d['box'])])
                self.tracks[tr.id] = tr
                d['track'] = tr.id
                self.next_id += 1
        for k in [k for k, v in self.tracks.items() if v.misses > self.max_misses]:
            del self.tracks[k]
        return dets


# ------------------------------------------------------------------ per-frame checks (shared by photo and video)
def _zones_px(zones, w, h):
    out = []
    for z in zones or []:
        poly = z.get('polygon') or []
        if poly and all(0 <= p[0] <= 1.0001 and 0 <= p[1] <= 1.0001 for p in poly):
            poly = [[p[0] * w, p[1] * h] for p in poly]
        out.append(dict(z, polygon=poly))
    return out


def frame_findings(dets, w, h, site_type='construction', required=None, zones=None, conf_min=0.35, opts=None):
    """Candidate findings in one frame. Each: {'key', 'level', 'box', 'subject' (track id or None), 'why'}."""
    # mining: haul trucks and loaders need far more room than a forklift (and the driver sees less)
    o = dict(near_vehicle=1.5 if site_type == 'mining' else 0.6, under_load_pad=0.15, min_person_px=60, blocked_frac=0.25)
    o.update(opts or {})
    good = [d for d in dets if d['conf'] >= conf_min]
    by = {}
    for d in good:
        by.setdefault(d['cls'], []).append(d)
    people = by.get('Person', [])
    vehicles = [d for c in VEHICLES for d in by.get(c, [])]
    zs = _zones_px(zones, w, h)
    req = list(SITE_PPE.get(site_type, []) if required is None else required)
    out = []

    def add(key, level, box, subject=None, why=''):
        out.append({'key': key, 'level': level, 'box': [round(v, 1) for v in box], 'subject': subject, 'why': why})

    for d in good:                                         # direct classes
        if d['cls'] in DIRECT:
            add(DIRECT[d['cls']], 'found', d['box'], d.get('track'), f"{d['cls']} {d['conf']:.2f}")

    for p in people:
        pb = p['box']
        ph = pb[3] - pb[1]
        pid = p.get('track')
        fp = foot(pb)
        mine = {d['cls'] for d in dets if d['cls'] != 'Person' and d['conf'] >= 0.25 and center_in(d['box'], pb)}
        driving = next((v for v in vehicles if center_in(pb, v['box'], 0.0) and inter(pb, v['box']) > 0.5 * area(pb)), None)
        pz = [z for z in zs if z['polygon'] and in_poly(fp, z['polygon'])]
        need = set(req)
        for z in pz:
            if z.get('kind') == 'ppe':
                need |= set(z.get('ppe') or [])
        # PPE: inferred when the positive class is not seen on a large enough person
        if ph >= o['min_person_px'] and not driving:
            for k in need:
                if k not in PPE or k == 'harness':
                    continue
                pos, neg, key = PPE[k]
                if pos in mine or (neg and neg in mine):
                    continue                                   # seen, or already reported directly
                hb = [pb[0], pb[1], pb[2], pb[1] + 0.3 * ph] if k == 'hardhat' else pb
                add(key, 'inferred', hb, pid, f'no {pos.lower()} seen on this person')
        # work at height without harness (scaffold / aerial lift / height zone)
        at_height = any(inter(pb, hgt['box']) > 0.4 * area(pb) for c in HEIGHT for hgt in by.get(c, [])) or any(z.get('kind') == 'height' for z in pz)
        if at_height and 'Safety-Harness' not in mine and ph >= o['min_person_px'] * 0.7:
            add('height_no_harness', 'inferred', pb, pid, 'person at height, no harness seen')
        # vehicles near people (not the driver)
        if not driving:
            for v in vehicles:
                if gap(pb, v['box']) < o['near_vehicle'] * ph and inter(pb, v['box']) < 0.5 * area(pb):
                    add('vehicle_near_person', 'inferred', [min(pb[0], v['box'][0]), min(pb[1], v['box'][1]), max(pb[2], v['box'][2]), max(pb[3], v['box'][3])],
                        pid, f"{v['cls'].lower()} within {gap(pb, v['box']) / max(ph, 1):.1f} body heights", )
                    break
        # person under a suspended load / crane hook
        for c in ('Suspended-Load', 'Crane-Hook'):
            for l in by.get(c, []):
                lb = l['box']
                pad = o['under_load_pad'] * (lb[2] - lb[0] + ph)
                if pb[1] >= lb[1] and min(pb[2], lb[2] + pad) - max(pb[0], lb[0] - pad) > 0:
                    add('person_under_load', 'inferred' if c == 'Suspended-Load' else 'possible', lb, pid, f'person below a {c.lower()}')
        # zones
        for z in pz:
            k = z.get('kind')
            if k == 'restricted':
                add('restricted_zone', 'found', pb, pid, f"inside '{z.get('name', 'zone')}'")
            elif k == 'vehicle' and not driving:
                add('person_in_vehicle_lane', 'found', pb, pid, f"on foot in '{z.get('name', 'vehicle lane')}'")
    for z in zs:
        if z.get('max_people') and z['polygon']:
            n = sum(1 for p in people if in_poly(foot(p['box']), z['polygon']))
            if n > z['max_people']:
                xs, ys = [q[0] for q in z['polygon']], [q[1] for q in z['polygon']]
                add('zone_overcrowded', 'found', [min(xs), min(ys), max(xs), max(ys)], None, f"{n} people, limit {z['max_people']}")
        if z.get('kind') == 'pedestrian' and z['polygon']:
            for v in vehicles:
                if in_poly(foot(v['box']), z['polygon']):
                    add('vehicle_in_walkway', 'found', v['box'], v.get('track'), f"{v['cls'].lower()} in '{z.get('name', 'walkway')}'")
    # phone use: while driving is worse
    for ph_ in by.get('Phone-Use', []):
        drv = any(inter(ph_['box'], v['box']) > 0.4 * area(ph_['box']) for v in vehicles)
        add('phone_while_driving' if drv else 'phone_use', 'found', ph_['box'], ph_.get('track'), 'phone use' + (' in a vehicle' if drv else ''))
    # smoking near gas / chemicals
    for s in by.get('Smoking', []):
        for f in (d for c in FLAMMABLE for d in by.get(c, [])):
            if gap(s['box'], f['box']) < 3 * max(s['box'][3] - s['box'][1], 20) or gap(s['box'], f['box']) < 0.15 * w:
                add('smoking_near_flammables', 'inferred', s['box'], s.get('track'), f"smoking near {f['cls'].lower()}")
                break
    # hot work: welding with no extinguisher anywhere in view (persisted over time by the engine)
    if by.get('Welding') and not by.get('Fire-Extinguisher'):
        add('hot_work_no_extinguisher', 'inferred', by['Welding'][0]['box'], None, 'welding, no extinguisher in view')
    # blocked exits and extinguishers: something big standing in front of / below them
    for c in ('Exit-Sign', 'Fire-Extinguisher'):
        for e in by.get(c, []):
            eb = e['box']
            ew, eh = eb[2] - eb[0], eb[3] - eb[1]
            front = [eb[0] - ew, eb[1], eb[2] + ew, min(h, eb[3] + (6 if c == 'Exit-Sign' else 2) * eh)]
            for b in (d for k in BLOCKERS for d in by.get(k, [])):
                if inter(front, b['box']) > o['blocked_frac'] * area(front):
                    add('blocked_exit', 'inferred', front, None, f"{b['cls'].lower()} in front of the {c.lower()}")
                    break
    # spills with no cone or sign nearby
    for c in ('Chemical-Spill', 'Wet-Floor'):
        for s in by.get(c, []):
            cones = by.get('Safety Cone', [])
            if not any(gap(s['box'], k['box']) < max(s['box'][2] - s['box'][0], s['box'][3] - s['box'][1]) for k in cones):
                add('spill_unattended', 'found' if c == 'Chemical-Spill' else 'inferred', s['box'], None, f'{c.lower()} with no cone or sign')
    # sharps with nobody working nearby
    for s in by.get('Sharps', []):
        if not any(gap(s['box'], p['box']) < 0.5 * (p['box'][3] - p['box'][1]) for p in people):
            add('sharps_unattended', 'inferred', s['box'], None, 'sharps with nobody working at them')
    return out


def check_photo(dets, w, h, site_type='construction', required=None, zones=None):
    """One phone photo: findings with risk, no time rules (no persistence, speed or dwell)."""
    seen, res = set(), []
    for f in frame_findings(dets, w, h, site_type, required, zones):
        k = (f['key'], tuple(round(v / 20) for v in f['box']))
        if k in seen:
            continue
        seen.add(k)
        s, lvl = risk(f['key'], f['level'])
        t, cat, sev, ctrl, ref = RULES[f['key']]
        res.append(dict(f, title=t, category=cat, severity=sev, risk_score=s, risk_level=lvl, controls=ctrl, reference=ref))
    return sorted(res, key=lambda x: -x['risk_score'])


# ------------------------------------------------------------------ video / CCTV engine
DEFAULT_PERSIST = {   # seconds a finding must last before it becomes an event
    'near_miss_vehicle_person': 0.2, 'vehicle_collision_risk': 0.4, 'possible_collision': 0.0, 'vehicle_near_hazard': 0.4,
    'falling_object': 0.0, 'unstable_stack': 8,
    'fire': 2, 'smoke': 4, 'person_down': 6, 'vehicle_near_person': 0.6, 'person_under_load': 1.5, 'restricted_zone': 2,
    'person_in_vehicle_lane': 2, 'vehicle_in_walkway': 1.5, 'phone_while_driving': 2, 'blocked_exit': 60, 'spill_unattended': 20,
    'sharps_unattended': 30, 'hot_work_no_extinguisher': 20, 'cluttered_walkway': 60, 'zone_overcrowded': 10,
}
COOLDOWN = 120          # seconds before the same rule on the same subject is reported again


STACKABLE = ('Pallet', 'Box', 'Parcel')
NEAR_HAZARDS = ('Welding', 'Fire', 'Gas-Cylinder', 'Chemical-Spill', 'Pallet', 'Box')


def stacks(dets, min_items=3):
    """Columns of boxes / pallets standing on each other: [(items bottom-up, leaning offset in widths, height / base width)]."""
    items = sorted((d for d in dets if d['cls'] in STACKABLE), key=lambda d: -d['box'][3])
    used, out = set(), []
    for i, d in enumerate(items):
        if i in used:
            continue
        col, cur = [d], d
        for j in range(i + 1, len(items)):
            if j in used:
                continue
            e = items[j]
            a, b = cur['box'], e['box']
            ov = min(a[2], b[2]) - max(a[0], b[0])
            touching = abs(b[3] - a[1]) < 0.35 * max(a[3] - a[1], b[3] - b[1])
            if ov > 0.3 * min(a[2] - a[0], b[2] - b[0]) and touching:
                col.append(e); used.add(j); cur = e
        if len(col) >= min_items:
            w0 = col[0]['box'][2] - col[0]['box'][0]
            lean = abs(center(col[-1]['box'])[0] - center(col[0]['box'])[0]) / max(w0, 1)
            tall = (col[0]['box'][3] - col[-1]['box'][1]) / max(w0, 1)
            out.append((col, lean, tall))
    return out


class CameraEngine:
    """Feed it frames in time order: `events = engine.step(dets, t)`. Returns new events only (already persisted,
    de-duplicated and cooled down). Keeps everything in memory: one engine per camera stream."""

    def __init__(self, w, h, site_type='construction', required=None, zones=None, persist=None, fps_hint=5,
                 speed_limits=None, opts=None):
        self.w, self.h = w, h
        self.site_type, self.required, self.zones = site_type, required, zones
        self.persist = dict(DEFAULT_PERSIST, **(persist or {}))
        self.tracker = Tracker(max_misses=max(5, int(3 * fps_hint)))
        self.pending = {}    # (key, subject or cell) -> {'first', 'last', 'seen', 'f'}
        self.reported = {}   # same key -> time reported
        self.speed = dict(running=2.2, vehicle=2.5, **(speed_limits or {}))   # body / box heights per second
        self.opts = opts or {}
        self.down_since = {}

    def _closing(self, a, b, window=1.0):
        """Gap between two tracks now and how fast it shrinks (in units of a's height per second)."""
        pa = [(t, bx) for t, bx in a.hist if t >= a.last - window]
        pb = dict((round(t, 3), bx) for t, bx in b.hist if t >= b.last - window)
        pairs = [(t, bx, pb[round(t, 3)]) for t, bx in pa if round(t, 3) in pb]
        if len(pairs) < 2:
            return gap(a.box, b.box), 0.0
        (t0, a0, b0), (t1, a1, b1) = pairs[0], pairs[-1]
        h = max(1.0, a1[3] - a1[1])
        if t1 - t0 < 0.3:
            return gap(a1, b1), 0.0
        return gap(a1, b1), (gap(a0, b0) - gap(a1, b1)) / h / (t1 - t0)

    def _motion(self, t):
        """Near misses, collisions, vehicles at speed next to hazards, falling objects: need tracks over time."""
        out = []
        tr = [x for x in self.tracker.tracks.values() if x.last == t]
        people = [x for x in tr if x.cls == 'Person']
        vehicles = [x for x in tr if x.cls in VEHICLES]
        for v in vehicles:
            vs = v.speed()
            for pp in people:
                if inter(pp.box, v.box) > 0.5 * area(pp.box):
                    continue                                              # the driver
                g, close = self._closing(pp, v)
                ph = max(1, pp.box[3] - pp.box[1])
                if g < 1.0 * ph and close > 0.8:
                    b = [min(pp.box[0], v.box[0]), min(pp.box[1], v.box[1]), max(pp.box[2], v.box[2]), max(pp.box[3], v.box[3])]
                    out.append({'key': 'near_miss_vehicle_person', 'level': 'inferred', 'box': b, 'subject': ('nm', v.id, pp.id),
                                'why': f'{v.cls.lower()} closing at {close:.1f} body heights/s, {g / ph:.1f} away'})
            for w in vehicles:
                if w.id <= v.id:
                    continue
                g, close = self._closing(v, w)
                L = max(1, max(v.box[2] - v.box[0], v.box[3] - v.box[1]))
                b = [min(v.box[0], w.box[0]), min(v.box[1], w.box[1]), max(v.box[2], w.box[2]), max(v.box[3], w.box[3])]
                if g <= 0 and self._stopped_after_moving(v) and self._stopped_after_moving(w, need=0.0):
                    out.append({'key': 'possible_collision', 'level': 'inferred', 'box': b, 'subject': ('col', v.id, w.id), 'why': 'vehicles touching and stopped suddenly'})
                elif close > 0.6 and g < 1.5 * L and g / (close * max(1, v.box[3] - v.box[1])) < 1.5:
                    ttc = g / (close * max(1, v.box[3] - v.box[1]))
                    out.append({'key': 'vehicle_collision_risk', 'level': 'inferred', 'box': b, 'subject': ('vv', v.id, w.id),
                                'why': f'closing at {close:.1f} lengths/s, contact in about {ttc:.1f} s'})
            if vs > 0.5:
                for h_ in (x for x in tr if x.cls in NEAR_HAZARDS and x.id != v.id):
                    L = max(1, max(v.box[2] - v.box[0], v.box[3] - v.box[1]))
                    if gap(v.box, h_.box) < 0.3 * L and inter(v.box, h_.box) < 0.5 * area(h_.box):
                        out.append({'key': 'vehicle_near_hazard', 'level': 'inferred', 'box': v.box, 'subject': ('vh', v.id, h_.id),
                                    'why': f'{v.cls.lower()} at {vs:.1f} lengths/s next to {h_.cls.lower()}'})
                        break
        for o in (x for x in tr if x.cls in ('Pallet', 'Box', 'Parcel', 'Unsecured-Load', 'Suspended-Load')):
            pts = [(tt, bx) for tt, bx in o.hist if tt >= o.last - 0.8]
            if len(pts) >= 3 and pts[-1][0] - pts[0][0] >= 0.3:
                h = max(1.0, o.box[3] - o.box[1])
                vy = (pts[-1][1][3] - pts[0][1][3]) / h / (pts[-1][0] - pts[0][0])
                if vy > 1.2:
                    out.append({'key': 'falling_object', 'level': 'inferred', 'box': o.box, 'subject': ('fall', o.id), 'why': f'{o.cls.lower()} dropping at {vy:.1f} heights/s'})
        return out

    def _stopped_after_moving(self, tr, need=0.8):
        """Moving (>= need lengths/s) in the last 1.5 s and now nearly still."""
        recent = [(t, b) for t, b in tr.hist if t >= tr.last - 0.4]
        before = [(t, b) for t, b in tr.hist if tr.last - 1.5 <= t < tr.last - 0.4]
        if len(recent) < 2 or len(before) < 2:
            return False
        L = max(1.0, max(tr.box[2] - tr.box[0], tr.box[3] - tr.box[1]))
        sp = lambda pts: math.hypot(*(a - b for a, b in zip(center(pts[-1][1]), center(pts[0][1])))) / L / max(1e-3, pts[-1][0] - pts[0][0])
        return sp(before) >= need and sp(recent) < 0.15

    def _subject(self, f):
        if f['subject'] is not None:
            return f['subject']
        b = f['box']
        return ('cell', int(center(b)[0] // (self.w / 8)), int(center(b)[1] // (self.h / 6)))

    def step(self, dets, t):
        dets = [dict(d) for d in dets]
        self.tracker.update(dets, t)
        found = frame_findings(dets, self.w, self.h, self.site_type, self.required, self.zones, opts=self.opts)
        # time-based rules from tracks
        for tr in self.tracker.tracks.values():
            if tr.last != t:
                continue
            sp = tr.speed()
            if tr.cls == 'Person' and sp > self.speed['running']:
                found.append({'key': 'running', 'level': 'inferred', 'box': tr.box, 'subject': tr.id, 'why': f'{sp:.1f} body heights/s'})
            if tr.cls in ('Forklift', 'Pallet-Truck', 'Site-Vehicle') and sp > self.speed['vehicle']:
                found.append({'key': 'vehicle_speeding', 'level': 'inferred', 'box': tr.box, 'subject': tr.id, 'why': f'{sp:.1f} lengths/s'})
            if tr.cls == 'Person':   # lying still: wide box, no movement for a while (backs up the Fall-Detected class)
                bw, bh = tr.box[2] - tr.box[0], tr.box[3] - tr.box[1]
                if bw > 1.3 * bh and sp < 0.1 and t - tr.first >= 1.0:   # the persistence timer below adds the waiting time
                    found.append({'key': 'person_down', 'level': 'inferred', 'box': tr.box, 'subject': tr.id, 'why': 'person lying still'})
        found += self._motion(t)
        for col, lean, tall in stacks(dets):
            if lean > 0.35 or tall > 4.0:
                b = [min(d['box'][0] for d in col), min(d['box'][1] for d in col), max(d['box'][2] for d in col), max(d['box'][3] for d in col)]
                found.append({'key': 'unstable_stack', 'level': 'inferred', 'box': b, 'subject': ('stack', int(center(b)[0] // (self.w / 8))),
                              'why': f'{len(col)} items, leaning {lean:.0%} of the base' if lean > 0.35 else f'{len(col)} items, {tall:.1f} times as tall as the base'})
        events = []
        live = set()
        for f in found:
            k = (f['key'], self._subject(f))
            live.add(k)
            p = self.pending.get(k)
            if p is None:
                p = self.pending[k] = {'first': t, 'last': t, 'seen': 0, 'f': f}
            p['last'], p['seen'], p['f'] = t, p['seen'] + 1, f
            need = self.persist.get(f['key'], 1.0)
            if t - p['first'] >= need - 1e-6 and t - self.reported.get(k, -1e9) >= COOLDOWN:
                self.reported[k] = t
                s, lvl = risk(f['key'], f['level'])
                title, cat, sev, ctrl, ref = RULES[f['key']]
                events.append(dict(f, t=t, started=p['first'], duration=round(t - p['first'], 1), title=title, category=cat,
                                   severity=sev, risk_score=s, risk_level=lvl, controls=ctrl, reference=ref))
        for k in [k for k, p in self.pending.items() if k not in live and t - p['last'] > 1.5]:
            del self.pending[k]    # gap of more than 1.5 s restarts the persistence timer
        return events
