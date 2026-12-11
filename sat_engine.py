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
            'planet_previews': os.environ.get('PLANET_SHOW_PREVIEWS', '0') == '1',
            'insar': bool(os.environ.get('EARTHDATA_TOKEN') or (os.environ.get('EARTHDATA_USERNAME') and os.environ.get('EARTHDATA_PASSWORD')))}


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


def _blocks(text, tag):
    """Contents of <tag ...>...</tag> blocks, found with one linear scan (no backtracking regex on user files)."""
    low = text.lower()
    open_, close = '<' + tag.lower(), '</' + tag.lower() + '>'
    out, i = [], 0
    while len(out) < 1000:
        a = low.find(open_, i)
        if a < 0:
            break
        nxt = low[a + len(open_): a + len(open_) + 1]
        if nxt not in ('>', ' ', '\n', '\t', '\r', '/'):
            i = a + 1
            continue
        gt = low.find('>', a)
        b = low.find(close, gt) if gt >= 0 else -1
        if b < 0:
            break
        out.append(text[gt + 1:b])
        i = b + len(close)
    return out


def _kml_polygons(text):
    polys = []
    for poly in _blocks(text, 'Polygon'):
        rings = []
        for tag, outer in (('outerBoundaryIs', True), ('innerBoundaryIs', False)):
            for block in _blocks(poly, tag):
                for coords in _blocks(block, 'coordinates')[:1]:
                    pts = []
                    for tok in coords.split():
                        parts = tok.split(',')
                        if len(parts) >= 2:
                            try:
                                pts.append((float(parts[0]), float(parts[1])))
                            except ValueError:
                                raise SatError('The KML has a bad coordinate.')
                    if outer:
                        rings.insert(0, pts)
                    else:
                        rings.append(pts)
        if rings:
            polys.append(rings)
    return polys


def parse_geometry(src):
    """GeoJSON (Polygon, MultiPolygon, Feature, FeatureCollection) or KML text -> normalised MultiPolygon dict."""
    try:
        return _parse_geometry(src)
    except RecursionError:
        raise SatError('The boundary file is nested too deeply.')


def _parse_geometry(src):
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


# ------------------------------------------------------------------------------------------ InSAR ground movement
# Sentinel-1 interferometry processed on demand by ASF HyP3 (NASA, free with an Earthdata login): one pair of radar
# passes from the same orbit track 6-12 days apart gives the line-of-sight (LOS) movement of the ground between them.
# The movement inside the facility boundary is measured against the stable ground around it (the median of the ring),
# which removes most of the orbit and atmosphere signal; pixels with poor coherence are ignored.
ASF_SEARCH = 'https://api.daac.asf.alaska.edu/services/search/param'
HYP3 = 'https://hyp3-api.asf.alaska.edu'
EDL_TOKEN_URL = 'https://urs.earthdata.nasa.gov/api/users/find_or_create_token'
INSAR_MIN_COH = 0.3
_EDL = {'v': None, 'exp': 0}


def insar_configured():
    return bool(os.environ.get('EARTHDATA_TOKEN') or (os.environ.get('EARTHDATA_USERNAME') and os.environ.get('EARTHDATA_PASSWORD')))


def _hide_edl(t):
    t = _hide(t)
    for k in ('EARTHDATA_PASSWORD', 'EARTHDATA_TOKEN', 'EARTHDATA_USERNAME'):
        v = os.environ.get(k)
        if v:
            t = t.replace(v, '[key]')
    return t


def _edl_token():
    if os.environ.get('EARTHDATA_TOKEN'):
        return os.environ['EARTHDATA_TOKEN']
    with _TLOCK:
        if _EDL['v'] and _EDL['exp'] > time.time() + 3600:
            return _EDL['v']
        try:
            r = requests.post(EDL_TOKEN_URL, auth=(os.environ.get('EARTHDATA_USERNAME', ''), os.environ.get('EARTHDATA_PASSWORD', '')), timeout=30)
        except requests.RequestException as e:
            raise SatError('NASA Earthdata cannot be reached: ' + _hide_edl(e))
        if r.status_code != 200:
            raise SatError(f'NASA Earthdata sign-in failed ({r.status_code}): check EARTHDATA_USERNAME / EARTHDATA_PASSWORD.')
        j = r.json()
        _EDL['v'] = j.get('access_token')
        _EDL['exp'] = time.time() + 20 * 86400
        if not _EDL['v']:
            raise SatError('NASA Earthdata returned no token.')
        return _EDL['v']


def asf_scenes(lon, lat, since_iso, until_iso=None):
    """Sentinel-1 IW SLC scenes covering a point (public search, no login)."""
    p = {'platform': 'SENTINEL-1', 'processingLevel': 'SLC', 'beamMode': 'IW', 'intersectsWith': f'POINT({lon:.5f} {lat:.5f})',
         'start': since_iso, 'output': 'jsonlite', 'maxResults': 250}
    if until_iso:
        p['end'] = until_iso
    try:
        r = requests.get(ASF_SEARCH, params=p, timeout=90)
    except requests.RequestException as e:
        raise SatError('ASF search cannot be reached: ' + _hide(e))
    if r.status_code != 200:
        raise SatError(f'ASF search failed ({r.status_code}).')
    out = []
    for x in (r.json().get('results') or []):
        out.append({'granule': x.get('granuleName'), 'time': x.get('startTime'), 'path': x.get('path'), 'frame': x.get('frame'),
                    'direction': x.get('flightDirection'), 'can_insar': x.get('canInSAR', True)})
    return [s for s in out if s['granule'] and s['time'] and s['can_insar']]


def insar_pair(scenes, after_iso=None):
    """Newest pair on the track with the most passes: (reference = earlier, secondary = later). Only pairs whose later
    pass is after after_iso (the last pair processed)."""
    groups = {}
    for s in scenes:      # same satellite, track and frame: frames of different satellites are offset along the orbit and do not co-register
        groups.setdefault((s['granule'][:3], s['path'], s['direction'], s['frame']), []).append(s)
    if not groups:
        return None
    track = max(groups.values(), key=len)
    track.sort(key=lambda s: s['time'])
    if len(track) < 2:
        return None
    sec, ref = track[-1], track[-2]
    if after_iso and sec['time'] <= after_iso:
        return None
    return {'reference': ref, 'secondary': sec, 'track': {'path': sec['path'], 'direction': sec['direction'], 'passes': len(track)}}


def _hyp3(method, path, **kw):
    try:
        r = requests.request(method, HYP3 + path, headers={'Authorization': 'Bearer ' + _edl_token()}, timeout=90, **kw)
    except requests.RequestException as e:
        raise SatError('ASF HyP3 cannot be reached: ' + _hide_edl(e))
    if r.status_code == 401:
        _EDL['v'] = None
        raise SatError('ASF HyP3 refused the login: check the Earthdata account and that HyP3 access is approved.')
    if r.status_code >= 400:
        raise SatError(f'ASF HyP3 refused the request ({r.status_code}): {_hide_edl(r.text[:200])}')
    return r.json()


def hyp3_submit(ref, sec, name):
    j = _hyp3('POST', '/jobs', json={'jobs': [{'job_type': 'INSAR_GAMMA', 'name': name[:100],
                                               'job_parameters': {'granules': [ref, sec], 'looks': '10x2', 'include_displacement_maps': True,
                                                                  'include_look_vectors': False, 'apply_water_mask': False}}]})
    jobs = j.get('jobs') or []
    if not jobs or not jobs[0].get('job_id'):
        raise SatError('ASF HyP3 did not accept the job.')
    return jobs[0]['job_id']


def hyp3_job(job_id):
    if not re.fullmatch(r'[0-9a-f-]{36}', job_id or ''):
        raise SatError('Bad job id.')
    j = _hyp3('GET', f'/jobs/{job_id}')
    return {'status': j.get('status_code'), 'files': [{'url': f.get('url'), 'name': f.get('filename'), 'size': f.get('size')} for f in (j.get('files') or [])],
            'expires': j.get('expiration_time'), 'credits': j.get('credit_cost')}


def hyp3_user():
    j = _hyp3('GET', '/user')
    return {'user_id': j.get('user_id'), 'remaining_credits': j.get('remaining_credits'), 'application_status': j.get('application_status')}


# --- UTM (WGS84) without pyproj: Krueger series, mm-level accuracy within a zone
_A, _F = 6378137.0, 1 / 298.257223563
_K0 = 0.9996


def _utm_consts():
    n = _F / (2 - _F)
    A = _A / (1 + n) * (1 + n ** 2 / 4 + n ** 4 / 64)
    alpha = (n / 2 - 2 * n ** 2 / 3 + 5 * n ** 3 / 16, 13 * n ** 2 / 48 - 3 * n ** 3 / 5, 61 * n ** 3 / 240)
    beta = (n / 2 - 2 * n ** 2 / 3 + 37 * n ** 3 / 96, n ** 2 / 48 + n ** 3 / 15, 17 * n ** 3 / 480)
    delta = (2 * n - 2 * n ** 2 / 3 - 2 * n ** 3, 7 * n ** 2 / 3 - 8 * n ** 3 / 5, 56 * n ** 3 / 15)
    return n, A, alpha, beta, delta


def utm_forward(lat, lon, zone, south):
    n, A, alpha, _b, _d = _utm_consts()
    lam0 = math.radians(zone * 6 - 183)
    phi, lam = math.radians(lat), math.radians(lon)
    t = math.sinh(math.atanh(math.sin(phi)) - 2 * math.sqrt(n) / (1 + n) * math.atanh(2 * math.sqrt(n) / (1 + n) * math.sin(phi)))
    xi = math.atan2(t, math.cos(lam - lam0))
    eta = math.atanh(math.sin(lam - lam0) / math.sqrt(1 + t * t))
    E = 500000 + _K0 * A * (eta + sum(alpha[j] * math.cos(2 * (j + 1) * xi) * math.sinh(2 * (j + 1) * eta) for j in range(3)))
    N = _K0 * A * (xi + sum(alpha[j] * math.sin(2 * (j + 1) * xi) * math.cosh(2 * (j + 1) * eta) for j in range(3)))
    return E, N + (10000000 if south else 0)


def read_geotiff(path):
    """Float GeoTIFF in UTM (HyP3 products) -> (Pillow 'F' image, (x0, y0, sx, sy), zone, south)."""
    im = Image.open(path)
    tags = im.tag_v2
    scale, tie, keys = tags.get(33550), tags.get(33922), tags.get(34735)
    if not scale or not tie or not keys:
        raise SatError('The radar product has no georeferencing.')
    epsg = None
    k = list(keys)
    for i in range(4, len(k), 4):
        if k[i] == 3072:                       # ProjectedCSTypeGeoKey
            epsg = k[i + 3]
    if not epsg or not (32601 <= epsg <= 32660 or 32701 <= epsg <= 32760):
        raise SatError(f'Unsupported projection (EPSG {epsg}).')
    x0 = tie[3] - tie[0] * scale[0]
    y0 = tie[4] + tie[1] * scale[1]
    return im.convert('F') if im.mode != 'F' else im, (x0, y0, scale[0], scale[1]), epsg % 100, epsg >= 32701


def q_(a, p):
    return a[min(len(a) - 1, max(0, int(p * (len(a) - 1))))]


def _fit_plane(pts):
    """Least-squares plane v = a + b*i + c*j through [(i, j, v)]."""
    n = len(pts)
    si = sum(p[0] for p in pts); sj = sum(p[1] for p in pts); sv = sum(p[2] for p in pts)
    sii = sum(p[0] * p[0] for p in pts); sjj = sum(p[1] * p[1] for p in pts); sij = sum(p[0] * p[1] for p in pts)
    siv = sum(p[0] * p[2] for p in pts); sjv = sum(p[1] * p[2] for p in pts)
    m = [[n, si, sj], [si, sii, sij], [sj, sij, sjj]]
    r = [sv, siv, sjv]
    det = lambda a: (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
                     + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    d = det(m)
    if abs(d) < 1e-12:
        return (sv / n if n else 0.0, 0.0, 0.0)
    out = []
    for k in range(3):
        mk = [row[:] for row in m]
        for i in range(3):
            mk[i][k] = r[i]
        out.append(det(mk) / d)
    return tuple(out)


def insar_measure(disp_path, coh_path, geom, watch_bb, out_px=400):
    """Movement inside the boundary relative to the surrounding ring, in mm, plus an RGBA overlay PNG on the watch bbox."""
    disp, (x0, y0, sx, sy), zone, south = read_geotiff(disp_path)
    coh = read_geotiff(coh_path)[0] if coh_path else None
    W, H = disp.size
    dp = disp.load()
    cp = coh.load() if coh is not None else None
    lat_c = (watch_bb[1] + watch_bb[3]) / 2
    ratio = (watch_bb[3] - watch_bb[1]) * 110574 / max(1e-9, (watch_bb[2] - watch_bb[0]) * 111320 * math.cos(math.radians(lat_c)))
    ow = out_px
    oh = max(1, round(out_px * ratio))
    msk = mask(geom, watch_bb, ow, oh).load()
    vals_in, vals_out, pix = [], [], []
    inside_total = 0
    for j in range(oh):
        lat = watch_bb[3] - (j + 0.5) * (watch_bb[3] - watch_bb[1]) / oh
        for i in range(ow):
            lon = watch_bb[0] + (i + 0.5) * (watch_bb[2] - watch_bb[0]) / ow
            E, N = utm_forward(lat, lon, zone, south)
            c, r = int((E - x0) / sx), int((y0 - N) / sy)
            if not (0 <= c < W and 0 <= r < H):
                continue
            inside_total += 1 if msk[i, j] else 0
            v = dp[c, r]
            if v is None or v != v or v == 0.0:
                continue
            if cp is not None:
                q = cp[c, r]
                if q is None or q != q or q < INSAR_MIN_COH:
                    continue
            (vals_in if msk[i, j] else vals_out).append(v)
            pix.append((i, j, v, bool(msk[i, j])))
    if len(vals_out) < 30 or len(vals_in) < 10:
        raise SatError('Too few reliable radar pixels (low coherence: vegetation, water or big changes between the passes).')
    # remove the smooth ramp (orbit / atmosphere) with a plane fitted on the stable ring, then measure against it
    ring = [(i, j, v) for i, j, v, ins in pix if not ins]
    plane = _fit_plane(ring)
    resid = lambda i, j, v: v - (plane[0] + plane[1] * i + plane[2] * j)
    ring_res = sorted(resid(i, j, v) for i, j, v in ring)
    ref = ring_res[len(ring_res) // 2]
    rel = sorted((resid(i, j, v) - ref) * 1000 for i, j, v, ins in pix if ins)
    noise = (q_(ring_res, 0.84) - q_(ring_res, 0.16)) / 2 * 1000
    q = q_
    px_ha = ((watch_bb[2] - watch_bb[0]) * 111320 * math.cos(math.radians(lat_c)) / ow) * ((watch_bb[3] - watch_bb[1]) * 110574 / oh) / 1e4
    over = Image.new('RGBA', (ow, oh), (0, 0, 0, 0))
    op = over.load()
    show = max(5.0, 2 * noise)                 # colour only movement clearly above the noise of the stable ground
    for i, j, v, _ins in pix:
        mm = max(-30.0, min(30.0, (resid(i, j, v) - ref) * 1000))
        if abs(mm) < show:
            continue
        a = int(90 + 140 * abs(mm) / 30)
        op[i, j] = (178, 24, 43, a) if mm > 0 else (33, 102, 172, a)   # red: towards the satellite, blue: away
    buf = io.BytesIO()
    over.save(buf, 'PNG', optimize=True)
    return {'median_mm': round(q(rel, 0.5), 1), 'p05_mm': round(q(rel, 0.05), 1), 'p95_mm': round(q(rel, 0.95), 1),
            'max_abs_mm': round(max(abs(rel[0]), abs(rel[-1])), 1),
            'moving_ha': round(sum(1 for v in rel if abs(v) >= 10) * px_ha, 2), 'reliable_pct': round(100 * len(vals_in) / max(1, inside_total), 1),
            'noise_mm': round(noise, 1), 'shown_from_mm': round(show, 1), 'ramp_removed': True,
            'ring_pixels': len(vals_out), 'inside_pixels': len(vals_in), 'utm_zone': f'{zone}{"S" if south else "N"}'}, buf.getvalue()
