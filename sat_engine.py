"""Satellite engine for SafeTrackPro (2026-12-12).

Geometry (site boundaries), Sentinel Hub (Sentinel-2 L2A land cover and cloud-free images, Sentinel-1 radar water),
NASA FIRMS active fires and the Planet Data API (daily PlanetScope scene finder and previews). Pure Python + Pillow:
no GDAL. Rasters are requested in WGS84 (lon/lat) and compared pixel by pixel here, so one request per period covers
the site and its surroundings, and the boundary mask is drawn locally.

Land classes (Sentinel-2, median of the cloud-free passes in the window, Scene Classification used as cloud mask):
  1 water (NDWI > 0.1), 2 bare / disturbed (NDVI < 0.2), 3 sparse vegetation (0.2-0.5), 4 dense vegetation (>= 0.5), 0 no clear view.
Radar water (Sentinel-1 GRD, terrain-flattened gamma0, median VV of the window): water when VV < -18 dB.
Keys come from the environment: SENTINELHUB_CLIENT_ID / SENTINELHUB_CLIENT_SECRET, PLANET_API_KEY, FIRMS_MAP_KEY.
"""
import csv
import io
import json
import math
import os
import re
import threading
import time

import requests
from PIL import Image, ImageDraw, ImageFilter

CLASS_NAMES = {1: 'water', 2: 'bare', 3: 'sparse', 4: 'dense'}
FIRMS_SOURCES = ('VIIRS_SNPP_NRT', 'VIIRS_NOAA20_NRT', 'VIIRS_NOAA21_NRT', 'MODIS_NRT')
MAX_SIDE_PX = 1400
MAX_VERTICES = 5000
WATER_DB = -18.0
CRS84 = 'http://www.opengis.net/def/crs/OGC/1.3/CRS84'
# Okabe-Ito colours for the change overlay
COL_DISTURB = (213, 94, 0, 210)     # vegetation -> bare
COL_REHAB = (0, 158, 115, 210)      # bare -> vegetation
COL_WATER = (0, 114, 178, 200)      # new water


class SatError(Exception):
    pass


def configured():
    return {'sentinel': bool(os.environ.get('SENTINELHUB_CLIENT_ID') and os.environ.get('SENTINELHUB_CLIENT_SECRET')),
            'planet': bool(os.environ.get('PLANET_API_KEY')), 'firms': bool(os.environ.get('FIRMS_MAP_KEY')),
            'planet_previews': os.environ.get('PLANET_SHOW_PREVIEWS', '0') == '1'}


def _hide(text):
    """Remove any key from an error message before it is logged or shown."""
    t = str(text or '')
    for k in ('SENTINELHUB_CLIENT_SECRET', 'SENTINELHUB_CLIENT_ID', 'PLANET_API_KEY', 'FIRMS_MAP_KEY'):
        v = os.environ.get(k)
        if v:
            t = t.replace(v, '[key]')
    return t[:300]


# ------------------------------------------------------------------------------------------ geometry
def _close(ring):
    pts = [(float(p[0]), float(p[1])) for p in ring]
    if len(pts) >= 3 and pts[0] != pts[-1]:
        pts.append(pts[0])
    return pts


def _kml_polygons(text):
    polys = []
    for poly in re.findall(r'<Polygon\b.*?</Polygon>', text, flags=re.S | re.I):
        rings = []
        for tag in ('outerBoundaryIs', 'innerBoundaryIs'):
            for block in re.findall(rf'<{tag}\b.*?</{tag}>', poly, flags=re.S | re.I):
                m = re.search(r'<coordinates>(.*?)</coordinates>', block, flags=re.S | re.I)
                if m:
                    pts = []
                    for tok in m.group(1).split():
                        parts = tok.split(',')
                        if len(parts) >= 2:
                            pts.append((float(parts[0]), float(parts[1])))
                    if tag == 'outerBoundaryIs':
                        rings.insert(0, pts)
                    else:
                        rings.append(pts)
        if rings:
            polys.append(rings)
    return polys


def parse_geometry(src):
    """GeoJSON (Polygon, MultiPolygon, Feature, FeatureCollection) or KML text -> normalised MultiPolygon dict."""
    polys = []
    if isinstance(src, str):
        s = src.strip()
        if s.startswith('<') or '<kml' in s[:500].lower():
            polys = _kml_polygons(s)
            src = None
        else:
            try:
                src = json.loads(s)
            except ValueError:
                raise SatError('The boundary is not valid GeoJSON or KML.')
    if src is not None:
        def walk(g):
            if not isinstance(g, dict):
                return
            t = g.get('type')
            if t == 'FeatureCollection':
                for f in g.get('features') or []:
                    walk(f)
            elif t == 'Feature':
                walk(g.get('geometry'))
            elif t == 'Polygon':
                polys.append(g.get('coordinates') or [])
            elif t == 'MultiPolygon':
                polys.extend(g.get('coordinates') or [])
            elif t == 'GeometryCollection':
                for x in g.get('geometries') or []:
                    walk(x)
        walk(src)
    if not polys:
        raise SatError('No polygon found. Draw the boundary, or upload a GeoJSON or KML file with a polygon.')
    if len(polys) > 50:
        raise SatError('Up to 50 polygons per site.')
    out, n = [], 0
    for rings in polys:
        clean = []
        for ring in rings:
            try:
                pts = _close(ring)
            except (TypeError, ValueError, IndexError):
                raise SatError('The boundary has a bad coordinate.')
            if len(pts) < 4:
                raise SatError('Each boundary needs at least 3 corners.')
            for lon, lat in pts:
                if not (-180 <= lon <= 180 and -90 <= lat <= 90) or lon != lon or lat != lat:
                    raise SatError('Coordinates must be longitude, latitude (WGS84).')
            n += len(pts)
            clean.append([[round(x, 7), round(y, 7)] for x, y in pts])
        if clean:
            out.append(clean)
    if n > MAX_VERTICES:
        raise SatError(f'The boundary has {n} points; simplify it to {MAX_VERTICES} or fewer.')
    g = {'type': 'MultiPolygon', 'coordinates': out}
    if area_ha(g) < 0.1:
        raise SatError('The boundary is too small (under 0.1 ha). Check the coordinates are longitude, latitude.')
    return g


def bbox(geom):
    xs = [p[0] for poly in geom['coordinates'] for ring in poly for p in ring]
    ys = [p[1] for poly in geom['coordinates'] for ring in poly for p in ring]
    return [min(xs), min(ys), max(xs), max(ys)]


def expand(bb, meters):
    lat = (bb[1] + bb[3]) / 2
    dy = meters / 110574.0
    dx = meters / (111320.0 * max(0.05, math.cos(math.radians(lat))))
    return [max(-180, bb[0] - dx), max(-90, bb[1] - dy), min(180, bb[2] + dx), min(90, bb[3] + dy)]


def _proj(lat0):
    kx, ky = 111320.0 * math.cos(math.radians(lat0)), 110574.0
    return lambda lon, lat: (lon * kx, lat * ky)


def _ring_area(ring, P):
    pts = [P(x, y) for x, y in ring]
    return abs(sum(pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1] for i in range(len(pts) - 1))) / 2


def area_ha(geom):
    bb = bbox(geom)
    P = _proj((bb[1] + bb[3]) / 2)
    tot = 0.0
    for poly in geom['coordinates']:
        tot += _ring_area(poly[0], P) - sum(_ring_area(h, P) for h in poly[1:])
    return round(tot / 1e4, 2)


def centroid(geom):
    bb = bbox(geom)
    return round((bb[1] + bb[3]) / 2, 6), round((bb[0] + bb[2]) / 2, 6)


def _in_ring(x, y, ring):
    inside = False
    for i in range(len(ring) - 1):
        x1, y1 = ring[i]
        x2, y2 = ring[i + 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-15) + x1:
            inside = not inside
    return inside


def contains(geom, lon, lat):
    for poly in geom['coordinates']:
        if _in_ring(lon, lat, poly[0]) and not any(_in_ring(lon, lat, h) for h in poly[1:]):
            return True
    return False


def distance_m(geom, lon, lat):
    """0 inside the boundary, otherwise metres to the nearest edge (local flat projection: fine at site scale)."""
    if contains(geom, lon, lat):
        return 0.0
    P = _proj(lat)
    px, py = P(lon, lat)
    best = float('inf')
    for poly in geom['coordinates']:
        for ring in poly:
            for i in range(len(ring) - 1):
                ax, ay = P(*ring[i])
                bx, by = P(*ring[i + 1])
                dx, dy = bx - ax, by - ay
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / ((dx * dx + dy * dy) or 1e-12)))
                best = min(best, math.hypot(px - (ax + t * dx), py - (ay + t * dy)))
    return best


def grid(bb, min_res=10):
    """Pixel grid for a bbox: (width, height, res_m, pixel_ha). Resolution grows for big areas (max MAX_SIDE_PX a side)."""
    lat = (bb[1] + bb[3]) / 2
    wm = (bb[2] - bb[0]) * 111320.0 * math.cos(math.radians(lat))
    hm = (bb[3] - bb[1]) * 110574.0
    res = max(min_res, math.ceil(max(wm, hm) / MAX_SIDE_PX / 10) * 10)
    w, h = max(1, round(wm / res)), max(1, round(hm / res))
    return w, h, res, (wm / w) * (hm / h) / 1e4


def mask(geom, bb, w, h):
    """'L' image: 1 inside the boundary, 0 outside."""
    m = Image.new('L', (w, h), 0)
    d = ImageDraw.Draw(m)
    sx, sy = w / (bb[2] - bb[0]), h / (bb[3] - bb[1])
    pix = lambda ring: [((x - bb[0]) * sx, (bb[3] - y) * sy) for x, y in ring]
    for poly in geom['coordinates']:
        d.polygon(pix(poly[0]), fill=1)
        for hole in poly[1:]:
            d.polygon(pix(hole), fill=0)
    return m


def _flat(img):
    return list(img.get_flattened_data()) if hasattr(img, 'get_flattened_data') else list(img.getdata())


def class_areas(cls_img, msk, px_ha):
    """Hectares per class inside and outside the boundary (outside = rest of the requested area)."""
    c = _flat(cls_img)
    m = _flat(msk)
    ins, out = {k: 0 for k in range(5)}, {k: 0 for k in range(5)}
    for v, k in zip(c, m):
        (ins if k else out)[v if v in ins else 0] += 1
    def pack(d):
        tot = sum(d.values())
        clear = tot - d[0]
        return {**{CLASS_NAMES[k]: round(d[k] * px_ha, 2) for k in CLASS_NAMES}, 'clear_pct': round(100 * clear / tot, 1) if tot else 0.0,
                'area_ha': round(tot * px_ha, 2)}
    return {'inside': pack(ins), 'outside': pack(out)}


def change(before, after, msk, px_ha):
    """Pixel-by-pixel change between two class rasters. Returns hectares inside / outside and an RGBA overlay PNG."""
    b, a, m = _flat(before), _flat(after), _flat(msk)
    keys = ('new_disturbed', 'rehabilitated', 'vegetation_thinned', 'new_water', 'water_lost', 'compared')
    res = {'inside': dict.fromkeys(keys, 0), 'outside': dict.fromkeys(keys, 0)}
    over = Image.new('RGBA', before.size, (0, 0, 0, 0))
    op = over.load()
    w = before.size[0]
    for i, (x, y, k) in enumerate(zip(b, a, m)):
        if not x or not y:
            continue
        r = res['inside' if k else 'outside']
        r['compared'] += 1
        col = None
        if x in (3, 4) and y == 2:
            r['new_disturbed'] += 1; col = COL_DISTURB
        elif x == 2 and y in (3, 4):
            r['rehabilitated'] += 1; col = COL_REHAB
        elif x == 4 and y == 3:
            r['vegetation_thinned'] += 1
        if y == 1 and x != 1:
            r['new_water'] += 1; col = COL_WATER
        elif x == 1 and y != 1:
            r['water_lost'] += 1
        if col:
            op[i % w, i // w] = col
    for side in res.values():
        for k in keys:
            side[k] = round(side[k] * px_ha, 2)
    buf = io.BytesIO()
    over.save(buf, 'PNG', optimize=True)
    return res, buf.getvalue()


def outline_png(geom, bb, w, h):
    """Transparent PNG with the boundary drawn, laid over the images in the PDF / previews."""
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    sx, sy = w / (bb[2] - bb[0]), h / (bb[3] - bb[1])
    for poly in geom['coordinates']:
        d.line([((x - bb[0]) * sx, (bb[3] - y) * sy) for x, y in poly[0]], fill=(255, 255, 0, 255), width=3)
    buf = io.BytesIO()
    im.save(buf, 'PNG')
    return buf.getvalue()


# ------------------------------------------------------------------------------------------ Sentinel Hub
_TOK = {'v': None, 'exp': 0}
_TLOCK = threading.Lock()


def _sh_base():
    return (os.environ.get('SENTINELHUB_BASE_URL') or 'https://services.sentinel-hub.com').rstrip('/')


def _token():
    with _TLOCK:
        if _TOK['v'] and _TOK['exp'] > time.time() + 60:
            return _TOK['v']
        url = os.environ.get('SENTINELHUB_TOKEN_URL') or _sh_base() + '/auth/realms/main/protocol/openid-connect/token'
        try:
            r = requests.post(url, data={'grant_type': 'client_credentials', 'client_id': os.environ.get('SENTINELHUB_CLIENT_ID', ''),
                                         'client_secret': os.environ.get('SENTINELHUB_CLIENT_SECRET', '')}, timeout=30)
        except requests.RequestException as e:
            raise SatError('Sentinel Hub cannot be reached: ' + _hide(e))
        if r.status_code != 200:
            raise SatError(f'Sentinel Hub sign-in failed ({r.status_code}): check SENTINELHUB_CLIENT_ID / SECRET.')
        j = r.json()
        _TOK['v'], _TOK['exp'] = j['access_token'], time.time() + int(j.get('expires_in', 3600))
        return _TOK['v']


def _sh_post(path, body):
    last = None
    for attempt in range(3):
        try:
            r = requests.post(_sh_base() + path, headers={'Authorization': 'Bearer ' + _token()}, json=body, timeout=300)
        except requests.RequestException as e:
            last = 'connection: ' + _hide(e)
            time.sleep(3 * (attempt + 1))
            continue
        if r.status_code == 200:
            try:
                pu = float(r.headers.get('x-processingunits-spent') or 0)
            except ValueError:
                pu = 0.0
            return r, pu
        if r.status_code == 401:
            _TOK['v'] = None
        if r.status_code in (401, 429, 500, 502, 503, 504):
            last = f'{r.status_code} {_hide(r.text)}'
            time.sleep(int(r.headers.get('retry-after') or 3 * (attempt + 1)))
            continue
        raise SatError(f'Sentinel Hub refused the request ({r.status_code}): {_hide(r.text)}')
    raise SatError('Sentinel Hub did not answer: ' + str(last))


_S2_CLASS = """//VERSION=3
function setup(){return{input:[{bands:["B03","B04","B08","SCL","CLD","dataMask"]}],output:{bands:1,sampleType:"UINT8"},mosaicking:"ORBIT"}}
function med(a){if(!a.length)return null;a.sort(function(x,y){return x-y});return a[Math.floor(a.length/2)]}
function evaluatePixel(samples){var n=[],w=[];for(var i=0;i<samples.length;i++){var s=samples[i];
 if(!s.dataMask||[4,5,6,7].indexOf(s.SCL)<0||s.CLD>20)continue;
 n.push((s.B08-s.B04)/(s.B08+s.B04+1e-6));w.push((s.B03-s.B08)/(s.B03+s.B08+1e-6))}
 var N=med(n),W=med(w);if(N===null)return[0];if(W>0.1)return[1];if(N<0.2)return[2];if(N<0.5)return[3];return[4]}"""

_S2_RGB = """//VERSION=3
function setup(){return{input:[{bands:["B02","B03","B04","SCL","CLD","dataMask"]}],output:{bands:4,sampleType:"UINT8"},mosaicking:"ORBIT"}}
function med(a){a.sort(function(x,y){return x-y});return a[Math.floor(a.length/2)]}
function g(v){return Math.max(0,Math.min(255,Math.round(255*Math.pow(Math.min(1,v*2.8),0.9))))}
function pick(samples,scl,cld){var r=[],gg=[],b=[];for(var i=0;i<samples.length;i++){var s=samples[i];
 if(!s.dataMask||scl.indexOf(s.SCL)<0||s.CLD>cld)continue;r.push(s.B04);gg.push(s.B03);b.push(s.B02)}return r.length?[r,gg,b]:null}
function evaluatePixel(samples){var p=pick(samples,[4,5,6,11],10)||pick(samples,[4,5,6,7,11],40);
 if(!p)return[0,0,0,0];return[g(med(p[0])),g(med(p[1])),g(med(p[2])),255]}"""

_S1_WATER = """//VERSION=3
function setup(){return{input:[{bands:["VV","dataMask"]}],output:{bands:1,sampleType:"UINT8"},mosaicking:"ORBIT"}}
function evaluatePixel(samples){var v=[];for(var i=0;i<samples.length;i++){if(samples[i].dataMask&&samples[i].VV>0)v.push(samples[i].VV)}
 if(!v.length)return[0];v.sort(function(a,b){return a-b});var db=10*Math.log(v[Math.floor(v.length/2)])/Math.LN10;return[db<%s?2:1]}""" % WATER_DB


def _process(bb, w, h, data, evalscript, fmt='image/png'):
    body = {'input': {'bounds': {'bbox': bb, 'properties': {'crs': CRS84}}, 'data': data},
            'output': {'width': w, 'height': h, 'responses': [{'identifier': 'default', 'format': {'type': fmt}}]}, 'evalscript': evalscript}
    r, pu = _sh_post('/api/v1/process', body)
    if 'image' not in (r.headers.get('content-type') or ''):
        raise SatError('Sentinel Hub returned no image.')
    return r.content, pu


def _iso(d, end=False):
    return f'{d.isoformat()}T{"23:59:59" if end else "00:00:00"}Z'


def s2_classes(bb, w, h, d_from, d_to):
    """Land classes; a 3x3 majority filter removes single-pixel speckle (no-data is kept as is)."""
    raw, pu = _process(bb, w, h, [{'type': 'sentinel-2-l2a', 'dataFilter': {'timeRange': {'from': _iso(d_from), 'to': _iso(d_to, True)},
                                                                            'maxCloudCoverage': 90}}], _S2_CLASS)
    img = Image.open(io.BytesIO(raw)).convert('L')
    sm = img.filter(ImageFilter.ModeFilter(3))
    o, f = _flat(img), _flat(sm)
    img.putdata([0 if a == 0 else (b or a) for a, b in zip(o, f)])
    return img, pu


def s2_truecolor(bb, w, h, d_from, d_to):
    raw, pu = _process(bb, w, h, [{'type': 'sentinel-2-l2a', 'dataFilter': {'timeRange': {'from': _iso(d_from), 'to': _iso(d_to, True)},
                                                                            'maxCloudCoverage': 90}}], _S2_RGB)
    return raw, pu


def s1_water(bb, w, h, d_from, d_to):
    raw, pu = _process(bb, w, h, [{'type': 'sentinel-1-grd', 'dataFilter': {'timeRange': {'from': _iso(d_from), 'to': _iso(d_to, True)},
                                                                            'acquisitionMode': 'IW', 'polarization': 'DV'},
                                   'processing': {'backCoeff': 'GAMMA0_TERRAIN', 'orthorectify': True}}], _S1_WATER)
    return Image.open(io.BytesIO(raw)).convert('L'), pu


def water_areas(img, msk, px_ha):
    """Radar water: hectares inside / outside the boundary and the share of the area the radar saw."""
    v, m = _flat(img), _flat(msk)
    ins, out = [0, 0, 0], [0, 0, 0]
    for x, k in zip(v, m):
        (ins if k else out)[x if x in (0, 1, 2) else 0] += 1
    pack = lambda c: {'water': round(c[2] * px_ha, 2), 'seen_pct': round(100 * (c[1] + c[2]) / sum(c), 1) if sum(c) else 0.0}
    return {'inside': pack(ins), 'outside': pack(out)}


def water_overlay(before, after):
    """RGBA PNG: radar water now that was not water in the baseline."""
    b, a = _flat(before), _flat(after)
    over = Image.new('RGBA', before.size, (0, 0, 0, 0))
    op = over.load()
    w = before.size[0]
    for i, (x, y) in enumerate(zip(b, a)):
        if y == 2 and x == 1:
            op[i % w, i // w] = COL_WATER
    buf = io.BytesIO()
    over.save(buf, 'PNG', optimize=True)
    return buf.getvalue()


# ------------------------------------------------------------------------------------------ NASA FIRMS
def firms_fires(bb, days=1, sources=FIRMS_SOURCES):
    key = os.environ.get('FIRMS_MAP_KEY')
    if not key:
        raise SatError('FIRMS_MAP_KEY is not set.')
    days = max(1, min(10, int(days)))
    area = ','.join(f'{v:.4f}' for v in bb)
    out, seen = [], set()
    for src in sources:
        try:
            r = requests.get(f'https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/{src}/{area}/{days}', timeout=60)
        except requests.RequestException as e:
            raise SatError('NASA FIRMS cannot be reached: ' + _hide(e))
        if r.status_code != 200 or not r.text.startswith('latitude'):
            raise SatError(f'NASA FIRMS refused the request ({r.status_code}): {_hide(r.text[:120])}')
        for row in csv.DictReader(io.StringIO(r.text)):
            try:
                lat, lon = float(row['latitude']), float(row['longitude'])
            except (KeyError, ValueError):
                continue
            k = (round(lat, 3), round(lon, 3), row.get('acq_date'), row.get('acq_time'))
            if k in seen:
                continue
            seen.add(k)
            frp = row.get('frp')
            out.append({'lat': lat, 'lon': lon, 'date': row.get('acq_date'), 'time': (row.get('acq_time') or '').zfill(4),
                        'satellite': row.get('satellite'), 'instrument': row.get('instrument'), 'source': src,
                        'confidence': row.get('confidence'), 'frp_mw': float(frp) if frp not in (None, '') else None,
                        'daynight': row.get('daynight')})
    return out


# ------------------------------------------------------------------------------------------ Planet
PLANET_ID_RX = re.compile(r'^[0-9]{8}_[0-9]{6}(_[0-9]{2})?_[0-9a-z]{4}$')


def planet_search(bb, since_iso, max_cloud=0.3, limit=40):
    key = os.environ.get('PLANET_API_KEY')
    if not key:
        raise SatError('PLANET_API_KEY is not set.')
    poly = {'type': 'Polygon', 'coordinates': [[[bb[0], bb[1]], [bb[2], bb[1]], [bb[2], bb[3]], [bb[0], bb[3]], [bb[0], bb[1]]]]}
    f = {'type': 'AndFilter', 'config': [{'type': 'GeometryFilter', 'field_name': 'geometry', 'config': poly},
                                         {'type': 'DateRangeFilter', 'field_name': 'acquired', 'config': {'gte': since_iso}},
                                         {'type': 'RangeFilter', 'field_name': 'cloud_cover', 'config': {'lte': max_cloud}}]}
    try:
        r = requests.post('https://api.planet.com/data/v1/quick-search?_sort=acquired%20desc&_page_size=' + str(limit), auth=(key, ''),
                          json={'item_types': ['PSScene'], 'filter': f}, timeout=60)
    except requests.RequestException as e:
        raise SatError('Planet cannot be reached: ' + _hide(e))
    if r.status_code != 200:
        raise SatError(f'Planet refused the search ({r.status_code}).')
    out = []
    for x in (r.json().get('features') or [])[:limit]:
        p = x.get('properties') or {}
        out.append({'id': x.get('id'), 'acquired': p.get('acquired'), 'cloud_pct': round(100 * (p.get('cloud_cover') or 0)),
                    'clear_pct': p.get('clear_percent'), 'gsd_m': p.get('gsd') or p.get('pixel_resolution'), 'satellite': p.get('satellite_id'),
                    'can_download': bool(x.get('_permissions'))})
    out.sort(key=lambda s: s['acquired'] or '', reverse=True)
    return out


def planet_thumbnail(item_id, width=512):
    key = os.environ.get('PLANET_API_KEY')
    if not key or not PLANET_ID_RX.match(item_id or ''):
        raise SatError('Unknown image.')
    try:
        r = requests.get(f'https://tiles.planet.com/data/v1/item-types/PSScene/items/{item_id}/thumb?width={int(width)}', auth=(key, ''), timeout=60)
        if r.status_code != 200:
            r = requests.get(f'https://api.planet.com/data/v1/item-types/PSScene/items/{item_id}/thumb?width={int(width)}', auth=(key, ''), timeout=60)
    except requests.RequestException as e:
        raise SatError('Planet cannot be reached: ' + _hide(e))
    if r.status_code != 200 or 'image' not in (r.headers.get('content-type') or ''):
        raise SatError(f'Planet preview not available ({r.status_code}).')
    return r.content
