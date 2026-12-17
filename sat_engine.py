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
from datetime import datetime, timedelta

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


def insar_measure(disp_path, coh_path, geom, watch_bb, out_px=400, scale=1.0, want_grid=False, cc_path=None):
    """Movement inside the boundary relative to the surrounding ring, in mm, plus an RGBA overlay PNG on the watch bbox."""
    disp, (x0, y0, sx, sy), zone, south = read_geotiff(disp_path)
    coh = read_geotiff(coh_path)[0] if coh_path else None
    W, H = disp.size
    dp = disp.load()
    cp = coh.load() if coh is not None else None
    ccp, cc_keep = None, None
    if cc_path:
        ccim = read_geotiff(cc_path)[0]
        if ccim.size == disp.size:
            ccp = ccim.load()
    lat_c = (watch_bb[1] + watch_bb[3]) / 2
    ratio = (watch_bb[3] - watch_bb[1]) * 110574 / max(1e-9, (watch_bb[2] - watch_bb[0]) * 111320 * math.cos(math.radians(lat_c)))
    ow = out_px
    oh = max(1, round(out_px * ratio))
    msk = mask(geom, watch_bb, ow, oh).load()
    vals_in, vals_out, pix = [], [], []
    inside_total = 0
    if ccp is not None:            # phase is only consistent inside one unwrapping region: use the biggest one in the area
        cnt = {}
        for j in range(0, oh, 4):
            lat = watch_bb[3] - (j + 0.5) * (watch_bb[3] - watch_bb[1]) / oh
            for i in range(0, ow, 4):
                lon = watch_bb[0] + (i + 0.5) * (watch_bb[2] - watch_bb[0]) / ow
                E, N = utm_forward(lat, lon, zone, south)
                c, r = int((E - x0) / sx), int((y0 - N) / sy)
                if 0 <= c < W and 0 <= r < H:
                    k = int(ccp[c, r] or 0)
                    if k > 0:
                        cnt[k] = cnt.get(k, 0) + 1
        cc_keep = max(cnt, key=cnt.get) if cnt else None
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
            v = v * scale
            if ccp is not None and int(ccp[c, r] or 0) != cc_keep:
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
    grid_mm = None
    if want_grid:
        grid_mm = [None] * (ow * oh)
        for i, j, v, _ins in pix:
            grid_mm[j * ow + i] = round((resid(i, j, v) - ref) * 1000, 1)
    res = {'median_mm': round(q(rel, 0.5), 1), 'p05_mm': round(q(rel, 0.05), 1), 'p95_mm': round(q(rel, 0.95), 1),
            'max_abs_mm': round(max(abs(rel[0]), abs(rel[-1])), 1),
            'moving_ha': round(sum(1 for v in rel if abs(v) >= 10) * px_ha, 2), 'reliable_pct': round(100 * len(vals_in) / max(1, inside_total), 1),
            'noise_mm': round(noise, 1), 'shown_from_mm': round(show, 1), 'ramp_removed': True,
            'ring_pixels': len(vals_out), 'inside_pixels': len(vals_in), 'utm_zone': f'{zone}{"S" if south else "N"}'}
    if want_grid:
        return res, buf.getvalue(), {'w': ow, 'h': oh, 'mm': grid_mm}
    return res, buf.getvalue()


# ================================================================== ENVIRONMENTAL LOCATION CHECKS (2026-12-17)
# Water quality: Sentinel-2 L2A water pixels (scene class 6 and NDWI > 0.1, cloud probability <= 20 %), per-pixel medians of
#   NDCI = (B05 - B04) / (B05 + B04)   chlorophyll-a indicator (Mishra & Mishra 2012)
#   NDTI = (B04 - B03) / (B04 + B03)   turbidity indicator (Lacaux et al. 2007)
# Indices are relative indicators for trends and hotspots, not laboratory values.
_S2_WQ = """//VERSION=3
function setup(){return{input:[{bands:["B03","B04","B05","B08","SCL","CLD","dataMask"]}],output:{bands:4,sampleType:"UINT8"},mosaicking:"ORBIT"}}
function med(a){a.sort(function(x,y){return x-y});return a[Math.floor(a.length/2)]}
function enc(v){return Math.max(1,Math.min(255,Math.round((v+1)*127.5)))}
function evaluatePixel(s){var c=[],t=[];for(var i=0;i<s.length;i++){var p=s[i];if(!p.dataMask||p.SCL!=6||p.CLD>20)continue;
 var w=(p.B03-p.B08)/(p.B03+p.B08+1e-6);if(w<0.1)continue;c.push((p.B05-p.B04)/(p.B05+p.B04+1e-6));t.push((p.B04-p.B03)/(p.B04+p.B03+1e-6))}
 if(!c.length)return[0,0,0,0];return[enc(med(c)),enc(med(t)),Math.min(255,c.length),255]}"""
NDCI_CLASSES = [(-1.0, 'low'), (0.0, 'moderate'), (0.1, 'high'), (0.2, 'very_high')]          # indicative bands, Mishra & Mishra 2012
NDTI_CLASSES = [(-1.0, 'clear'), (-0.05, 'slightly_turbid'), (0.05, 'turbid'), (0.15, 'very_turbid')]


def point_box(lat, lon, radius_m):
    dlat = radius_m / 110574.0
    dlon = radius_m / (111320.0 * max(0.05, math.cos(math.radians(lat))))
    return [lon - dlon, lat - dlat, lon + dlon, lat + dlat]


def s2_water_quality(bb, w, h, d_from, d_to):
    return _process(bb, w, h, [{'type': 'sentinel-2-l2a', 'dataFilter': {'timeRange': {'from': _iso(d_from), 'to': _iso(d_to, True)},
                                                                         'maxCloudCoverage': 80}}], _S2_WQ)


def _cls(v, table):
    out = table[0][1]
    for lim, name in table:
        if v >= lim:
            out = name
    return out


def wq_stats(png, px_ha):
    """Decode the water-quality raster: water area, NDCI / NDTI distribution and class shares, plus a chlorophyll map PNG."""
    im = Image.open(io.BytesIO(png)).convert('RGBA')
    w, h = im.size
    px = list(im.getdata())
    dec = lambda v: v / 127.5 - 1
    c = sorted(dec(p[0]) for p in px if p[3] == 255)
    t = sorted(dec(p[1]) for p in px if p[3] == 255)
    passes = sorted(p[2] for p in px if p[3] == 255)
    if not c:
        return {'water_ha': 0, 'water_px': 0}, None
    q = lambda a, f: round(a[min(len(a) - 1, int(len(a) * f))], 3)
    shares = lambda vals, table: {name: round(100.0 * sum(1 for v in vals if _cls(v, table) == name) / len(vals), 1) for _, name in table}
    out = {'water_ha': round(len(c) * px_ha, 1), 'water_px': len(c), 'passes_median': passes[len(passes) // 2],
           'ndci': {'median': q(c, .5), 'p10': q(c, .1), 'p90': q(c, .9), 'class': _cls(q(c, .5), NDCI_CLASSES), 'shares': shares(c, NDCI_CLASSES)},
           'ndti': {'median': q(t, .5), 'p10': q(t, .1), 'p90': q(t, .9), 'class': _cls(q(t, .5), NDTI_CLASSES), 'shares': shares(t, NDTI_CLASSES)}}
    # chlorophyll map: single-hue sequential green, transparent where there is no clear water
    pal = {'low': (204, 236, 214, 220), 'moderate': (120, 198, 145, 230), 'high': (35, 139, 69, 240), 'very_high': (0, 68, 27, 250)}
    ov = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    ov.putdata([pal[_cls(dec(p[0]), NDCI_CLASSES)] if p[3] == 255 else (0, 0, 0, 0) for p in px])
    b = io.BytesIO()
    ov.save(b, 'PNG')
    return out, b.getvalue()


# Air: Sentinel-5P TROPOMI through the Copernicus Data Space Ecosystem (free, commercial use allowed); our Sentinel Hub plan
# does not carry Sentinel-5P. Values are whole-column amounts (what the satellite sees through the atmosphere), not
# ground-level concentrations. Encoded as 16-bit integers: value = (code - offset) * scale.
S5P_PRODUCTS = {'NO2': (1e-7, 0, 'mol/m²', 'Nitrogen dioxide (traffic, combustion, industry)'),
                'SO2': (1e-6, 20000, 'mol/m²', 'Sulphur dioxide (smelters, power plants, diesel, volcanoes)'),
                'CO': (1e-5, 0, 'mol/m²', 'Carbon monoxide (burning, combustion)'),
                'HCHO': (1e-7, 10000, 'mol/m²', 'Formaldehyde (fires, industry, vegetation)'),
                'AER_AI_340_380': (1e-3, 20000, 'index', 'Aerosol index (smoke, dust)'),
                'CH4': (0.1, 0, 'ppb', 'Methane (oil and gas, landfills, livestock, rice, wetlands); about 7 km pixels, regional only')}
_CDSE_TOK = {'v': None, 'exp': 0}


def cdse_configured():
    return bool(os.environ.get('CDSE_CLIENT_ID') and os.environ.get('CDSE_CLIENT_SECRET'))


def _cdse_token():
    with _TLOCK:
        if _CDSE_TOK['v'] and _CDSE_TOK['exp'] > time.time() + 60:
            return _CDSE_TOK['v']
        try:
            r = requests.post('https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token',
                              data={'grant_type': 'client_credentials', 'client_id': os.environ.get('CDSE_CLIENT_ID', ''),
                                    'client_secret': os.environ.get('CDSE_CLIENT_SECRET', '')}, timeout=30)
        except requests.RequestException as e:
            raise SatError('Copernicus Data Space cannot be reached: ' + _hide(e))
        if r.status_code != 200:
            raise SatError(f'Copernicus Data Space sign-in failed ({r.status_code}): check CDSE_CLIENT_ID / SECRET.')
        j = r.json()
        _CDSE_TOK['v'], _CDSE_TOK['exp'] = j['access_token'], time.time() + int(j.get('expires_in', 600))
        return _CDSE_TOK['v']


def s5p_values(bb, product, d_from, d_to, side=12):
    """Median of the daily Sentinel-5P values per pixel over the period; returns the list of valid pixel values."""
    scale, offset, _, _ = S5P_PRODUCTS[product]
    ev = ('//VERSION=3\nfunction setup(){return{input:[{bands:["%s","dataMask"]}],output:{bands:1,sampleType:"UINT16"},mosaicking:"ORBIT"}}\n'
          'function evaluatePixel(s){var v=[];for(var i=0;i<s.length;i++){if(s[i].dataMask)v.push(s[i].%s)}if(!v.length)return[0];'
          'v.sort(function(a,b){return a-b});var m=v[Math.floor(v.length/2)];return[Math.max(1,Math.min(65535,Math.round(m/%g)+%d))]}'
          % (product, product, scale, offset))
    body = {'input': {'bounds': {'bbox': bb, 'properties': {'crs': CRS84}},
                      'data': [{'type': 'sentinel-5p-l2', 'dataFilter': {'timeRange': {'from': _iso(d_from), 'to': _iso(d_to, True)}, 'timeliness': 'OFFL'}}]},
            'output': {'width': side, 'height': side, 'responses': [{'identifier': 'default', 'format': {'type': 'image/png'}}]}, 'evalscript': ev}
    try:
        r = requests.post('https://sh.dataspace.copernicus.eu/api/v1/process', headers={'Authorization': 'Bearer ' + _cdse_token()}, json=body, timeout=180)
    except requests.RequestException as e:
        raise SatError('Copernicus Data Space did not answer: ' + _hide(e))
    if r.status_code != 200 or 'image' not in (r.headers.get('content-type') or ''):
        raise SatError(f'Copernicus Data Space refused the request ({r.status_code}): {_hide(r.text[:200])}')
    im = Image.open(io.BytesIO(r.content))
    return [(v - offset) * scale for v in im.getdata() if v]



def s5p_here_around(lat, lon, product, d_from, d_to, inner_m=10000, wide_m=60000, side=24):
    """One request for both: the wide box at about 5 km pixels; 'here' = the pixels whose centre lies within inner_m of the
    point, 'around' = every valid pixel. Returns (here_values, around_values)."""
    scale, offset, _, _ = S5P_PRODUCTS[product]
    bb = point_box(lat, lon, wide_m)
    ev = ('//VERSION=3\nfunction setup(){return{input:[{bands:["%s","dataMask"]}],output:{bands:1,sampleType:"UINT16"},mosaicking:"ORBIT"}}\n'
          'function evaluatePixel(s){var v=[];for(var i=0;i<s.length;i++){if(s[i].dataMask)v.push(s[i].%s)}if(!v.length)return[0];'
          'v.sort(function(a,b){return a-b});var m=v[Math.floor(v.length/2)];return[Math.max(1,Math.min(65535,Math.round(m/%g)+%d))]}'
          % (product, product, scale, offset))
    body = {'input': {'bounds': {'bbox': bb, 'properties': {'crs': CRS84}},
                      'data': [{'type': 'sentinel-5p-l2', 'dataFilter': {'timeRange': {'from': _iso(d_from), 'to': _iso(d_to, True)}, 'timeliness': 'OFFL'}}]},
            'output': {'width': side, 'height': side, 'responses': [{'identifier': 'default', 'format': {'type': 'image/png'}}]}, 'evalscript': ev}
    try:
        r = requests.post('https://sh.dataspace.copernicus.eu/api/v1/process', headers={'Authorization': 'Bearer ' + _cdse_token()}, json=body, timeout=240)
    except requests.RequestException as e:
        raise SatError('Copernicus Data Space did not answer: ' + _hide(e))
    if r.status_code != 200 or 'image' not in (r.headers.get('content-type') or ''):
        raise SatError(f'Copernicus Data Space refused the request ({r.status_code}): {_hide(r.text[:200])}')
    im = Image.open(io.BytesIO(r.content))
    w, h = im.size
    here, around = [], []
    for i, v in enumerate(im.getdata()):
        if not v:
            continue
        val = (v - offset) * scale
        around.append(val)
        x, y = i % w, i // w
        plat = bb[3] - (y + 0.5) / h * (bb[3] - bb[1])
        plon = bb[0] + (x + 0.5) / w * (bb[2] - bb[0])
        if haversine_m(lat, lon, plat, plon) <= inner_m:
            here.append(val)
    return here, around

# Ground stations: OpenAQ v3 (free key). Values as reported by the station owner.
OPENAQ_PARAMS = {'pm25': 'PM2.5', 'pm10': 'PM10', 'no2': 'NO2', 'o3': 'O3', 'so2': 'SO2', 'co': 'CO'}


def openaq_configured():
    return bool(os.environ.get('OPENAQ_API_KEY'))


def openaq_nearby(lat, lon, radius_m=25000, limit=8):
    h = {'X-API-Key': os.environ.get('OPENAQ_API_KEY', '')}
    try:
        r = requests.get('https://api.openaq.org/v3/locations', params={'coordinates': f'{lat:.5f},{lon:.5f}', 'radius': int(min(25000, radius_m)),
                                                                        'limit': 1000}, headers=h, timeout=30)
    except requests.RequestException as e:
        raise SatError('OpenAQ cannot be reached: ' + _hide(e))
    if r.status_code != 200:
        raise SatError(f'OpenAQ refused the request ({r.status_code}).')
    out = []
    # Keep stations that reported in the last 7 days and measure something we compare; nearest first.
    fresh = (datetime.utcnow() - timedelta(days=7)).strftime('%Y-%m-%dT%H:%M:%S')
    old_cut = (datetime.utcnow() - timedelta(days=3)).strftime('%Y-%m-%dT%H:%M:%S')
    locs = [l for l in (r.json().get('results') or [])
            if ((l.get('datetimeLast') or {}).get('utc') or '') >= fresh
            and any((s.get('parameter') or {}).get('name') in OPENAQ_PARAMS for s in l.get('sensors') or [])]
    locs.sort(key=lambda l: l.get('distance') if isinstance(l.get('distance'), (int, float)) else 1e12)
    for loc in locs[:limit]:
        sensors = {s.get('id'): ((s.get('parameter') or {}).get('name'), (s.get('parameter') or {}).get('units')) for s in loc.get('sensors') or []}
        try:
            lr = requests.get(f'https://api.openaq.org/v3/locations/{int(loc["id"])}/latest', headers=h, timeout=30)
            latest = lr.json().get('results') or [] if lr.status_code == 200 else []
        except (requests.RequestException, ValueError, KeyError):
            latest = []
        vals = []
        for x in latest:
            p, u = sensors.get(x.get('sensorsId'), (None, None))
            if p in OPENAQ_PARAMS and isinstance(x.get('value'), (int, float)) and ((x.get('datetime') or {}).get('utc') or '') >= old_cut:
                vals.append({'parameter': p, 'label': OPENAQ_PARAMS[p], 'value': x['value'], 'units': u,
                             'at': ((x.get('datetime') or {}).get('utc'))})
        c = loc.get('coordinates') or {}
        sens = {}
        for sid_, (p, u) in sensors.items():
            if p in OPENAQ_PARAMS and sid_ and p not in sens:
                sens[p] = sid_
        out.append({'id': loc.get('id'), 'name': loc.get('name'), 'provider': (loc.get('provider') or {}).get('name'), 'sensors': sens,
                    'distance_m': loc.get('distance'), 'lat': c.get('latitude'), 'lon': c.get('longitude'), 'values': vals,
                    'owner': (loc.get('owner') or {}).get('name')})
    return out


def openaq_daily(sensor_id, d_from, d_to):
    """Daily averages of one OpenAQ sensor: [{date, value, coverage}] (coverage = % of the day's hours measured)."""
    try:
        r = requests.get(f'https://api.openaq.org/v3/sensors/{int(sensor_id)}/days', params={'date_from': d_from.isoformat(), 'date_to': d_to.isoformat(),
                                                                                           'limit': 400},
                         headers={'X-API-Key': os.environ.get('OPENAQ_API_KEY', '')}, timeout=30)
    except requests.RequestException as e:
        raise SatError('OpenAQ cannot be reached: ' + _hide(e))
    if r.status_code != 200:
        raise SatError(f'OpenAQ refused the request ({r.status_code}).')
    out = []
    for x in r.json().get('results') or []:
        v = x.get('value')
        day = (((x.get('period') or {}).get('datetimeFrom') or {}).get('utc') or '')[:10]
        cov = (x.get('coverage') or {}).get('percentCoverage')
        if isinstance(v, (int, float)) and day:
            out.append({'date': day, 'value': round(float(v), 2), 'coverage': cov})
    return out


# Modelled air quality and weather: Open-Meteo (CAMS atmospheric composition model; weather models). The free hosts are for
# non-commercial use; with OPEN_METEO_API_KEY the customer hosts are used (commercial licence).
def _om(host, path, params):
    key = os.environ.get('OPEN_METEO_API_KEY')
    if key:
        params = dict(params, apikey=key)
        host = 'customer-' + host
    try:
        r = requests.get(f'https://{host}{path}', params=params, timeout=40)
    except requests.RequestException as e:
        raise SatError('Open-Meteo cannot be reached: ' + _hide(e))
    if r.status_code != 200:
        raise SatError(f'Open-Meteo refused the request ({r.status_code}): {_hide(r.text[:160])}')
    return r.json()


US_AQI_BANDS = [(0, 'good'), (51, 'moderate'), (101, 'sensitive'), (151, 'unhealthy'), (201, 'very_unhealthy'), (301, 'hazardous')]


def aqi_band(v):
    return _cls(v, US_AQI_BANDS) if isinstance(v, (int, float)) else None


def om_air_forecast(lat, lon, days=4):
    """Daily summary of the CAMS model forecast at the point: today and the next days."""
    j = _om('air-quality-api.open-meteo.com', '/v1/air-quality',
            {'latitude': round(lat, 4), 'longitude': round(lon, 4), 'forecast_days': max(1, min(5, days)), 'timezone': 'auto',
             'hourly': 'pm2_5,pm10,nitrogen_dioxide,ozone,sulphur_dioxide,carbon_monoxide,dust,us_aqi'})
    hh = j.get('hourly') or {}
    by = {}
    for i, t in enumerate(hh.get('time') or []):
        d = by.setdefault(t[:10], {k: [] for k in ('pm2_5', 'pm10', 'nitrogen_dioxide', 'ozone', 'sulphur_dioxide', 'carbon_monoxide', 'dust', 'us_aqi')})
        for k in d:
            v = (hh.get(k) or [None] * (i + 1))[i]
            if isinstance(v, (int, float)):
                d[k].append(v)
    mean = lambda a: round(sum(a) / len(a), 1) if a else None
    mx = lambda a: round(max(a), 1) if a else None
    out = []
    for day, d in sorted(by.items()):
        aqi = mx(d['us_aqi'])
        out.append({'date': day, 'pm25': mean(d['pm2_5']), 'pm10': mean(d['pm10']), 'no2': mean(d['nitrogen_dioxide']), 'o3_max': mx(d['ozone']),
                    'so2': mean(d['sulphur_dioxide']), 'co': mean(d['carbon_monoxide']), 'dust_max': mx(d['dust']), 'us_aqi_max': aqi, 'band': aqi_band(aqi)})
    return {'timezone': j.get('timezone'), 'days': out}


COMPASS = ['north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west']


def compass(deg):
    return COMPASS[int(((deg % 360) + 22.5) // 45) % 8]


def om_weather_past(lat, lon, d_from, d_to):
    """Daily rain, dominant wind direction and max wind over a past period (up to about 92 days back)."""
    today = datetime.utcnow().date()
    d_from = max(d_from, today - timedelta(days=90))
    j = _om('api.open-meteo.com', '/v1/forecast', {'latitude': round(lat, 4), 'longitude': round(lon, 4), 'timezone': 'auto',
                                                  'start_date': d_from.isoformat(), 'end_date': d_to.isoformat(),
                                                  'daily': 'precipitation_sum,wind_direction_10m_dominant,wind_speed_10m_max'})
    dd = j.get('daily') or {}
    rows = []
    for i, t in enumerate(dd.get('time') or []):
        g = lambda k: (dd.get(k) or [None] * (i + 1))[i]
        rows.append({'date': t, 'rain_mm': g('precipitation_sum'), 'wind_from_deg': g('wind_direction_10m_dominant'), 'wind_max_kmh': g('wind_speed_10m_max')})
    dirs = [r['wind_from_deg'] for r in rows if isinstance(r['wind_from_deg'], (int, float))]
    prevailing = None
    if dirs:
        sx = sum(math.sin(math.radians(a)) for a in dirs)
        cx = sum(math.cos(math.radians(a)) for a in dirs)
        steadiness = math.hypot(sx, cx) / len(dirs)          # 1 = always the same direction, 0 = all over the place
        deg = (math.degrees(math.atan2(sx, cx)) + 360) % 360
        prevailing = {'from_deg': round(deg), 'from': compass(deg), 'steadiness': round(steadiness, 2)}
    rain = [r['rain_mm'] for r in rows if isinstance(r['rain_mm'], (int, float))]
    last14 = [r['rain_mm'] for r in rows[-14:] if isinstance(r['rain_mm'], (int, float))]
    return {'days': rows, 'prevailing_wind': prevailing, 'rain_total_mm': round(sum(rain), 1) if rain else None,
            'rain_last14_mm': round(sum(last14), 1) if last14 else None, 'from': d_from.isoformat()}


def bearing_deg(lat1, lon1, lat2, lon2):
    """Direction from point 1 to point 2, degrees from north."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def haversine_m(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 6371000 * 2 * math.asin(min(1, math.sqrt(a)))


def wq_extras(png, bb):
    """Turbidity map PNG and the hotspots to sample: the most chlorophyll-rich and the most turbid clear-water pixels
    (mean position of the top 10 %), plus the clearest water as a reference point."""
    im = Image.open(io.BytesIO(png)).convert('RGBA')
    w, h = im.size
    px = list(im.getdata())
    dec = lambda v: v / 127.5 - 1
    water = [(i % w, i // w, dec(p[0]), dec(p[1])) for i, p in enumerate(px) if p[3] == 255]
    pal = {'clear': (198, 219, 239, 220), 'slightly_turbid': (158, 154, 200, 230), 'turbid': (140, 107, 177, 240), 'very_turbid': (84, 39, 143, 250)}
    ov = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    ov.putdata([pal[_cls(dec(p[1]), NDTI_CLASSES)] if p[3] == 255 else (0, 0, 0, 0) for p in px])
    b = io.BytesIO()
    ov.save(b, 'PNG')
    spots = {}
    if len(water) >= 5:
        to_ll = lambda x, y: (round(bb[3] - (y + 0.5) / h * (bb[3] - bb[1]), 5), round(bb[0] + (x + 0.5) / w * (bb[2] - bb[0]), 5))
        n = max(1, len(water) // 10)
        for key, idx, rev in (('chlorophyll', 2, True), ('turbidity', 3, True), ('reference', 3, False)):
            top = sorted(water, key=lambda r: r[idx], reverse=rev)[:n]
            # the pixel of the group nearest to the group's mean position (so the point lies on water)
            mx_, my_ = sum(r[0] for r in top) / len(top), sum(r[1] for r in top) / len(top)
            best = min(top, key=lambda r: (r[0] - mx_) ** 2 + (r[1] - my_) ** 2)
            lat, lon = to_ll(best[0], best[1])
            spots[key] = {'lat': lat, 'lon': lon, 'ndci': round(sum(r[2] for r in top) / len(top), 3), 'ndti': round(sum(r[3] for r in top) / len(top), 3)}
    return b.getvalue(), spots


def wq_month_summary(png, px_ha):
    st, _ = wq_stats(png, px_ha)
    if not st.get('water_px'):
        return {'water_ha': 0}
    return {'water_ha': st['water_ha'], 'ndci': st['ndci']['median'], 'ndti': st['ndti']['median'], 'ndci_class': st['ndci']['class'],
            'ndti_class': st['ndti']['class'], 'passes': st['passes_median']}



# ================================================================== SATELLITE PRO (2026-12-19)
# Rain and flood forecast for pits and tailings, ground movement rates (InSAR bursts, mm/year, measurement points),
# protected areas near the site (OpenStreetMap), methane super-emitter screening (Sentinel-2 SWIR), flare records
# (FIRMS), possible oil slicks (Sentinel-1) and yearly land history. All screening tools: each result says what it is
# based on and what to check on the ground.

# ---------------------------------------------------------------- rain and river forecast (Open-Meteo)
def om_rain_forecast(lat, lon, days=7):
    """Hourly rain forecast summed into the next 24 h / 48 h / 72 h / 7 days from now, and daily totals."""
    j = _om('api.open-meteo.com', '/v1/forecast', {'latitude': round(lat, 4), 'longitude': round(lon, 4), 'timezone': 'auto',
                                                  'forecast_days': max(3, min(8, days + 1)), 'hourly': 'precipitation',
                                                  'daily': 'precipitation_sum,precipitation_probability_max,precipitation_hours'})
    hh, dd = j.get('hourly') or {}, j.get('daily') or {}
    off = int(j.get('utc_offset_seconds') or 0)
    now_local = (datetime.utcnow() + timedelta(seconds=off)).strftime('%Y-%m-%dT%H:00')
    times = hh.get('time') or []
    rain = hh.get('precipitation') or []
    start = next((i for i, t in enumerate(times) if t >= now_local), 0)
    nums = [v if isinstance(v, (int, float)) else 0.0 for v in rain[start:]]
    win = {}
    for k, hours in (('24h', 24), ('48h', 48), ('72h', 72), ('7d', 168)):
        part = nums[:hours]
        win[k] = {'rain_mm': round(sum(part), 1), 'max_hour_mm': round(max(part), 1) if part else 0.0, 'hours': len(part)}
    daily = []
    for i, t in enumerate(dd.get('time') or []):
        g = lambda k: (dd.get(k) or [None] * (i + 1))[i]
        daily.append({'date': t, 'rain_mm': g('precipitation_sum'), 'chance_pct': g('precipitation_probability_max'), 'rain_hours': g('precipitation_hours')})
    return {'windows': win, 'daily': daily[:days], 'timezone': j.get('timezone'), 'from_local': now_local}


def om_river(lat, lon, days=7):
    """GloFAS river discharge (m3/s) of the river cell nearest the point (about 5 km cells): forecast days."""
    j = _om('flood-api.open-meteo.com', '/v1/flood', {'latitude': round(lat, 4), 'longitude': round(lon, 4), 'forecast_days': max(1, min(30, days)),
                                                     'daily': 'river_discharge,river_discharge_max'})
    dd = j.get('daily') or {}
    out = []
    for i, t in enumerate(dd.get('time') or []):
        v = (dd.get('river_discharge') or [None] * (i + 1))[i]
        mx = (dd.get('river_discharge_max') or [None] * (i + 1))[i]
        out.append({'date': t, 'flow': v, 'flow_max': mx if isinstance(mx, (int, float)) else v})
    return {'days': out, 'cell': [j.get('latitude'), j.get('longitude')]}


def om_river_climate(lat, lon, years=3):
    """Daily river discharge over the last years at the same cell: median, 95th percentile and highest."""
    end = datetime.utcnow().date() - timedelta(days=10)
    start = end - timedelta(days=365 * years)
    j = _om('flood-api.open-meteo.com', '/v1/flood', {'latitude': round(lat, 4), 'longitude': round(lon, 4), 'daily': 'river_discharge',
                                                     'start_date': start.isoformat(), 'end_date': end.isoformat()})
    v = sorted(x for x in ((j.get('daily') or {}).get('river_discharge') or []) if isinstance(x, (int, float)))
    if len(v) < 300:
        return None
    return {'p50': round(q_(v, 0.5), 2), 'p95': round(q_(v, 0.95), 2), 'max': round(v[-1], 2), 'days': len(v),
            'from': start.isoformat(), 'to': end.isoformat()}


FLOOD_ORDER = ('low', 'medium', 'high')
FLOOD_ACTIONS = {
    'tailings': {'low': ['Normal operation. Keep the decant and spillway clear.'],
                 'medium': ['Check freeboard, beach width and the spillway / decant now.', 'Start pre-emptive pumping from the pond if the water balance allows.',
                            'Tell the Engineer of Record; check the TARP triggers for rain.'],
                 'high': ['Start pre-emptive dewatering of the pond now.', 'Inspect the embankment, seepage points and piezometers before and after the rain.',
                          'Call the Engineer of Record and move to the TARP level for heavy rain.', 'Check the downstream warning and evacuation plan is ready.']},
    'mine': {'low': ['Normal operation. Keep sumps and drains clear.'],
             'medium': ['Pump sumps down and check pump fuel and spares.', 'Clear drains and bunds on haul roads and benches.',
                        'Plan to stop work in low pit areas if the rain is heavy.'],
             'high': ['Start pre-emptive pit dewatering now.', 'Stop work on the pit floor and below unstable walls during heavy rain; move equipment to high ground.',
                      'Inspect walls, berms and waste dumps after the rain before people return.', 'Check road conditions and slow-down rules.']},
    'construction': {'low': ['Normal work. Keep site drains clear.'],
                     'medium': ['Secure excavations and trenches: covers, edge protection, pumps ready.', 'Clear drains and silt fences; protect stockpiles.'],
                     'high': ['Stop work in excavations, trenches and low ground during the rain.', 'Inspect excavations, shoring and scaffolds before work restarts.',
                              'Move plant and materials out of flood paths.']},
    'other': {'low': ['No action needed.'],
              'medium': ['Check drains, bunds and sumps; protect chemical and fuel storage from flooding.', 'Plan for staff travel in heavy rain.'],
              'high': ['Move chemicals, fuel and equipment out of low areas.', 'Check bunds and interceptors; have spill kits ready.',
                       'Review who needs to be on site; stop outdoor work in heavy rain.']}}


def flood_assess(win, kind, catchment_ha=None, runoff=None, storage_m3=None, pump_m3_day=None, rain_alert_mm=50.0, river=None, river_clim=None,
                 pond=None):
    """Rain forecast -> water reaching the pit / pond against the storage the engineer entered. Returns level and reasons.
    win: om_rain_forecast windows. pond: {'pct_above_median': x, 'alert_pct': y} for tailings. A screening estimate: the
    rational-method volume (rain x catchment x runoff coefficient) is not a dam-safety or dewatering design."""
    state = {'lvl': 0}
    reasons, calc = [], {}

    def up(n, why):
        reasons.append(why)
        state['lvl'] = max(state['lvl'], n)
    rain_alert_mm = rain_alert_mm or 50.0
    r24, r48, r72 = (win[k]['rain_mm'] for k in ('24h', '48h', '72h'))
    if catchment_ha and runoff:
        for k, hours in (('24h', 24), ('48h', 48), ('72h', 72), ('7d', 168)):
            inflow = win[k]['rain_mm'] / 1000 * catchment_ha * 10000 * runoff
            pumped = (pump_m3_day or 0) * hours / 24
            net = max(0.0, inflow - pumped)
            calc[k] = {'rain_mm': win[k]['rain_mm'], 'inflow_m3': round(inflow), 'pumped_m3': round(pumped), 'net_m3': round(net),
                       'storage_used_pct': round(100 * net / storage_m3, 1) if storage_m3 else None}
        if storage_m3:
            worst = max(calc[k]['storage_used_pct'] for k in ('24h', '48h', '72h'))
            if worst >= 100:
                up(2, f'Forecast inflow in the next 3 days is {worst:g}% of the storage you entered ({storage_m3:,.0f} m³): it could overflow.')
            elif worst >= 50:
                up(1, f'Forecast inflow in the next 3 days uses {worst:g}% of the storage you entered ({storage_m3:,.0f} m³).')
            elif calc['7d']['storage_used_pct'] >= 100:
                up(1, f'Over 7 days the forecast inflow is {calc["7d"]["storage_used_pct"]:g}% of the storage: plan dewatering now.')
    if r24 >= 2 * rain_alert_mm:
        up(2, f'{r24:g} mm of rain forecast in the next 24 hours (twice your {rain_alert_mm:g} mm alert level).')
    elif r24 >= rain_alert_mm:
        up(1, f'{r24:g} mm of rain forecast in the next 24 hours (your alert level is {rain_alert_mm:g} mm).')
    elif r72 >= 1.5 * rain_alert_mm:
        up(1, f'{r72:g} mm of rain forecast over the next 3 days.')
    if pond and pond.get('pct_above_median') is not None and pond['pct_above_median'] >= (pond.get('alert_pct') or 20):
        if state['lvl'] >= 1:
            up(2, f'The tailings pond is already {pond["pct_above_median"]:g}% larger than usual (radar) before this rain.')
        elif r48 >= 0.5 * rain_alert_mm:
            up(1, f'The tailings pond is already {pond["pct_above_median"]:g}% larger than usual and {r48:g} mm of rain is forecast in 48 hours.')
    if river and river_clim and river.get('days'):
        peak = max((d.get('flow_max') or 0) for d in river['days'])
        if river_clim.get('max') and peak >= river_clim['max'] and peak > 1:
            up(2, f'The nearest modelled river is forecast to reach {peak:g} m³/s, above the highest daily flow of the last {river_clim["days"] // 365} years.')
        elif river_clim.get('p95') and peak >= river_clim['p95'] and peak > 1:
            up(1, f'The nearest modelled river is forecast to reach {peak:g} m³/s, a flow seen on fewer than 5% of days in recent years.')
    lvl = FLOOD_ORDER[state['lvl']]
    acts = FLOOD_ACTIONS.get(kind) or FLOOD_ACTIONS['other']
    return {'level': lvl, 'reasons': reasons, 'calc': calc, 'actions': acts[lvl],
            'basis': 'Rain: weather model forecast (Open-Meteo). Volume = rain x catchment x runoff coefficient minus pumping (rational method). '
                     'River: GloFAS model of the nearest large river (about 5 km cells; small streams are not modelled). '
                     'A screening estimate, not a dam-safety or dewatering design.'}


# ---------------------------------------------------------------- InSAR: burst pairs, rates, measurement points
S1_WAVELENGTH_M = 0.05546576


def asf_bursts(lon, lat, since_iso, until_iso=None):
    """Sentinel-1 IW VV bursts covering a point (public search). One entry per burst and date (newest processing kept)."""
    p = {'platform': 'SENTINEL-1', 'processingLevel': 'BURST', 'beamMode': 'IW', 'polarization': 'VV', 'intersectsWith': f'POINT({lon:.5f} {lat:.5f})',
         'start': since_iso, 'output': 'jsonlite', 'maxResults': 1000}
    if until_iso:
        p['end'] = until_iso
    try:
        r = requests.get(ASF_SEARCH, params=p, timeout=90)
    except requests.RequestException as e:
        raise SatError('ASF search cannot be reached: ' + _hide(e))
    if r.status_code != 200:
        raise SatError(f'ASF search failed ({r.status_code}).')
    best = {}
    for x in (r.json().get('results') or []):
        b = x.get('burst') or {}
        g, t = x.get('granuleName'), x.get('startTime')
        if not g or not t or not b.get('fullBurstID') or x.get('canInSAR') is False:
            continue
        cx = cy = None
        m = re.findall(r'(-?\d+\.?\d*) (-?\d+\.?\d*)', x.get('wkt') or '')
        if m:
            cx = sum(float(a) for a, _ in m) / len(m)
            cy = sum(float(b_) for _, b_ in m) / len(m)
        k = (b['fullBurstID'], t[:10])
        rec = {'granule': g, 'time': t, 'date': t[:10], 'burst_id': b['fullBurstID'], 'direction': x.get('flightDirection'), 'path': x.get('path'),
               'center': [cy, cx] if cx is not None else None, 'dist': haversine_m(lat, lon, cy, cx) if cx is not None else 1e9}
        if k not in best or g > best[k]['granule']:
            best[k] = rec
    return list(best.values())


def burst_track(bursts, burst_id=None):
    """The burst stack to use: the given id, else the one with the most dates (ties: centre nearest the point)."""
    groups = {}
    for b in bursts:
        groups.setdefault(b['burst_id'], []).append(b)
    if not groups:
        return None, []
    if burst_id and burst_id in groups:
        bid = burst_id
    else:
        bid = max(groups, key=lambda k: (len(groups[k]), -min(x['dist'] for x in groups[k])))
    return bid, sorted(groups[bid], key=lambda x: x['date'])


def burst_chain_pairs(stack, after_date=None, max_pairs=30):
    """Consecutive pairs (each pass with the one before) whose later pass is after after_date, oldest first."""
    out = [(a, b) for a, b in zip(stack, stack[1:]) if not (after_date and b['date'] <= after_date)]
    return out[-max_pairs:]


def hyp3_submit_bursts(pairs, name_prefix, looks='5x1'):
    """Submit INSAR_ISCE_BURST jobs (1 credit each) in one request; returns job ids in the same order."""
    jobs = [{'job_type': 'INSAR_ISCE_BURST', 'name': f'{name_prefix}-{b["date"]}'[:100],
             'job_parameters': {'granules': [a['granule'], b['granule']], 'looks': looks, 'apply_water_mask': False}} for a, b in pairs]
    if not jobs:
        return []
    j = _hyp3('POST', '/jobs', json={'jobs': jobs})
    ids = [x.get('job_id') for x in (j.get('jobs') or [])]
    if len(ids) != len(jobs) or not all(ids):
        raise SatError('ASF HyP3 did not accept the jobs.')
    return ids


def grid_targets(grid_mm, w, h, bb, targets):
    """Median movement (mm) of the reliable cells within each target's radius. targets: {id: (lat, lon, radius_m)}."""
    out = {}
    lat_c = (bb[1] + bb[3]) / 2
    cw = (bb[2] - bb[0]) * 111320 * math.cos(math.radians(lat_c)) / w
    ch = (bb[3] - bb[1]) * 110574 / h
    for tid, (lat, lon, rad) in targets.items():
        ci = (lon - bb[0]) / (bb[2] - bb[0]) * w
        cj = (bb[3] - lat) / (bb[3] - bb[1]) * h
        ri, rj = int(rad / cw) + 1, int(rad / ch) + 1
        vals = []
        for j in range(max(0, int(cj) - rj), min(h, int(cj) + rj + 1)):
            for i in range(max(0, int(ci) - ri), min(w, int(ci) + ri + 1)):
                if ((i + 0.5 - ci) * cw) ** 2 + ((j + 0.5 - cj) * ch) ** 2 > max(rad, 0.75 * max(cw, ch)) ** 2:
                    continue
                v = grid_mm[j * w + i]
                if v is not None:
                    vals.append(v)
        vals.sort()
        out[str(tid)] = {'mm': round(vals[len(vals) // 2], 1) if vals else None, 'cells': len(vals)}
    return out


def grid_pack(g):
    """Grid of mm (or None) -> compact bytes (int16 tenths of a mm, -32768 = no value), zlib."""
    import struct
    import zlib
    vals = [-32768 if v is None else max(-32767, min(32767, int(round(v * 10)))) for v in g['mm']]
    return zlib.compress(struct.pack('<II', g['w'], g['h']) + struct.pack(f'<{len(vals)}h', *vals), 6)


def grid_unpack(b):
    import struct
    import zlib
    raw = zlib.decompress(b)
    w, h = struct.unpack('<II', raw[:8])
    vals = struct.unpack(f'<{w * h}h', raw[8:8 + 2 * w * h])
    return {'w': w, 'h': h, 'mm': [None if v == -32768 else v / 10 for v in vals]}


def insar_chain(pairs):
    """pairs: [(from_date, to_date, mm)] sorted by to_date -> the latest unbroken chain as [(date, cumulative_mm)]."""
    chains, cur = [], []
    for f, t, mm in pairs:
        if mm is None:
            if cur:
                chains.append(cur)
            cur = []
            continue
        if cur and cur[-1][0] != f:
            chains.append(cur)
            cur = []
        if not cur:
            cur = [(f, 0.0)]
        cur.append((t, round(cur[-1][1] + mm, 2)))
    if cur:
        chains.append(cur)
    return chains[-1] if chains else []


def insar_rate(series, min_epochs=6, min_days=90):
    """series: [(date, cumulative_mm)] of one unbroken chain of consecutive pairs (first epoch 0). Least-squares rate in
    mm/year with its standard error. Atmospheric noise does not add up along a chain (each pass appears once), so the
    scatter of the epochs about the line is the uncertainty. Also the rate over the last 120 days."""
    if len(series) < min_epochs:
        return None
    t0 = series[0][0]
    span = (series[-1][0] - t0).days
    if span < min_days:
        return None
    xs = [(d - t0).days / 365.25 for d, _ in series]
    ys = [v for _, v in series]

    def fit(xs_, ys_):
        n = len(xs_)
        mx, my = sum(xs_) / n, sum(ys_) / n
        sxx = sum((x - mx) ** 2 for x in xs_)
        if sxx <= 0:
            return None
        b = sum((x - mx) * (y - my) for x, y in zip(xs_, ys_)) / sxx
        a = my - b * mx
        s = math.sqrt(sum((y - (a + b * x)) ** 2 for x, y in zip(xs_, ys_)) / max(1, n - 2))
        return b, a, s / math.sqrt(sxx), s
    f = fit(xs, ys)
    if not f:
        return None
    rate, icpt, se, s = f
    out = {'rate_mm_yr': round(rate, 1), 'se_mm_yr': round(se, 1), 'scatter_mm': round(s, 1), 'epochs': len(series), 'span_days': span,
           'from': t0.isoformat(), 'to': series[-1][0].isoformat(), 'intercept_mm': round(icpt, 2)}
    last_d = series[-1][0]
    rec = [(x, y) for (d, _), x, y in zip(series, xs, ys) if (last_d - d).days <= 120]
    if len(rec) >= 5:
        fr = fit([x for x, _ in rec], [y for _, y in rec])
        if fr:
            out['recent_rate_mm_yr'] = round(fr[0], 1)
            out['recent_se_mm_yr'] = round(fr[2], 1)
    return out


# ---------------------------------------------------------------- protected areas (OpenStreetMap, ODbL)
OVERPASS = 'https://overpass-api.de/api/interpreter'
UA = {'User-Agent': 'SafeTrackPro-satellite/1.0 (site screening)'}
ZONE_KINDS = {'ramsar': 'Ramsar wetland', 'national_park': 'National park', 'forest_reserve': 'Forest reserve', 'world_heritage': 'World Heritage site',
              'nature_reserve': 'Nature / wildlife reserve', 'protected_area': 'Protected area', 'kba': 'Key Biodiversity Area',
              'community': 'Community area', 'water_source': 'Water source / intake', 'other': 'Other sensitive area'}


def _zone_kind(t):
    txt = ' '.join(str(t.get(k) or '') for k in ('name', 'protection_title', 'designation', 'boundary', 'leisure')).lower()
    if 'ramsar' in txt:
        return 'ramsar'
    if 'world heritage' in txt:
        return 'world_heritage'
    if t.get('boundary') == 'national_park' or 'national park' in txt:
        return 'national_park'
    if 'forest reserve' in txt or 'forest_reserve' in txt:
        return 'forest_reserve'
    if t.get('leisure') == 'nature_reserve' or 'nature reserve' in txt or 'wildlife' in txt or 'sanctuary' in txt:
        return 'nature_reserve'
    return 'protected_area'


def _join_ways(ways):
    """Join way coordinate lists into closed rings by matching end points."""
    ways = [list(w) for w in ways if len(w) >= 2]
    rings = []
    while ways:
        cur = ways.pop(0)
        changed = True
        while cur[0] != cur[-1] and changed:
            changed = False
            for i, w in enumerate(ways):
                if w[0] == cur[-1]:
                    cur = cur + w[1:]
                elif w[-1] == cur[-1]:
                    cur = cur + w[::-1][1:]
                elif w[-1] == cur[0]:
                    cur = w[:-1] + cur
                elif w[0] == cur[0]:
                    cur = w[::-1][:-1] + cur
                else:
                    continue
                ways.pop(i)
                changed = True
                break
        if cur[0] == cur[-1] and len(cur) >= 4:
            rings.append(cur)
    return rings


def simplify_ring(ring, max_pts=1500):
    if len(ring) <= max_pts:
        return ring
    step = len(ring) / (max_pts - 1)
    out = [ring[int(i * step)] for i in range(max_pts - 1)]
    out.append(out[0])
    return out


def osm_protected(bb):
    """Protected areas whose shape touches the bbox: national parks, forest and nature reserves, Ramsar sites.
    Returns [{osm_id, name, kind, protect_class, designation, geometry (MultiPolygon)}]."""
    box = f'({bb[1]:.5f},{bb[0]:.5f},{bb[3]:.5f},{bb[2]:.5f})'
    q = (f'[out:json][timeout:90];(way["boundary"="protected_area"]{box};relation["boundary"="protected_area"]{box};'
         f'way["leisure"="nature_reserve"]{box};relation["leisure"="nature_reserve"]{box};'
         f'way["boundary"="national_park"]{box};relation["boundary"="national_park"]{box};);out geom;')
    last, r = None, None
    for attempt in range(3):
        try:
            r = requests.post(OVERPASS, data={'data': q}, headers=UA, timeout=120)
        except requests.RequestException as ex:
            last, r = str(ex), None
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code == 200:
            break
        last, r = str(r.status_code), None
        time.sleep(10 * (attempt + 1))
    if r is None:
        raise SatError('OpenStreetMap (Overpass) did not answer: ' + _hide(last))
    out = []
    for el in r.json().get('elements') or []:
        t = el.get('tags') or {}
        if el['type'] == 'way':
            ring = [[p['lon'], p['lat']] for p in el.get('geometry') or []]
            polys = [[simplify_ring(ring)]] if len(ring) >= 4 and ring[0] == ring[-1] else []
        elif el['type'] == 'relation':
            mem = el.get('members') or []
            outer = [[[p['lon'], p['lat']] for p in m.get('geometry') or []] for m in mem if m.get('type') == 'way' and m.get('role') in ('outer', '')]
            inner = [[[p['lon'], p['lat']] for p in m.get('geometry') or []] for m in mem if m.get('type') == 'way' and m.get('role') == 'inner']
            holes = _join_ways(inner)
            polys = []
            for o in _join_ways(outer):
                polys.append([simplify_ring(o)] + [simplify_ring(hh, 500) for hh in holes if _in_ring(hh[0][0], hh[0][1], o)])
        else:
            polys = []
        if not polys:
            continue
        out.append({'osm_id': f'{el["type"][0]}{el["id"]}', 'name': (t.get('name:en') or t.get('name') or 'Unnamed protected area')[:160],
                    'kind': _zone_kind(t), 'protect_class': t.get('protect_class'), 'designation': (t.get('protection_title') or t.get('designation') or '')[:120] or None,
                    'geometry': {'type': 'MultiPolygon', 'coordinates': polys}})
    return out


def _segs(geom):
    for poly in geom['coordinates']:
        for ring in poly:
            for i in range(len(ring) - 1):
                yield ring[i], ring[i + 1]


def _cross(a, b, c, d):
    def o(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return (v > 0) - (v < 0)
    return o(a, b, c) != o(a, b, d) and o(c, d, a) != o(c, d, b)


def geom_distance_m(g1, g2):
    """0 when the shapes touch or overlap, else metres between their nearest edges (flat local projection)."""
    for a, b in ((g1, g2), (g2, g1)):
        for poly in a['coordinates']:
            x, y = poly[0][0]
            if contains(b, x, y):
                return 0.0
    b1, b2 = bbox(g1), bbox(g2)
    if not (b1[2] < b2[0] or b2[2] < b1[0] or b1[3] < b2[1] or b2[3] < b1[1]):
        s1, s2 = list(_segs(g1)), list(_segs(g2))
        if len(s1) * len(s2) <= 4_000_000:
            for a, b in s1:
                for c, d in s2:
                    if _cross(a, b, c, d):
                        return 0.0
    best = float('inf')
    for a, b in ((g1, g2), (g2, g1)):
        for poly in a['coordinates']:
            for ring in poly:
                for x, y in ring[::max(1, len(ring) // 400)]:
                    best = min(best, distance_m(b, x, y))
    return best


def overlap_ha(g1, g2, px=400):
    """Area of the site (g1) inside the zone (g2), by rasterising both on the site's bbox."""
    bb = bbox(g1)
    lat = (bb[1] + bb[3]) / 2
    wm = (bb[2] - bb[0]) * 111320 * math.cos(math.radians(lat))
    hm = (bb[3] - bb[1]) * 110574
    w = max(1, int(px * wm / max(wm, hm, 1)))
    h = max(1, int(px * hm / max(wm, hm, 1)))
    a, b = _flat(mask(g1, bb, w, h)), _flat(mask(g2, bb, w, h))
    n = sum(1 for x, y in zip(a, b) if x and y)
    return round(n * (wm / w) * (hm / h) / 1e4, 2)


def disturbed_pixels(change_png, bb):
    """Lon/lat of the 'newly disturbed' pixels of a change overlay, with the pixel area in ha."""
    im = Image.open(io.BytesIO(change_png)).convert('RGBA')
    w, h = im.size
    lat = (bb[1] + bb[3]) / 2
    px_ha = ((bb[2] - bb[0]) * 111320 * math.cos(math.radians(lat)) / w) * ((bb[3] - bb[1]) * 110574 / h) / 1e4
    pts = []
    for i, p in enumerate(_flat(im)):
        if p[3] > 0 and p[:3] == COL_DISTURB[:3]:
            x, y = i % w, i // w
            pts.append((bb[0] + (x + 0.5) / w * (bb[2] - bb[0]), bb[3] - (y + 0.5) / h * (bb[3] - bb[1])))
    return pts, px_ha


# ---------------------------------------------------------------- methane screening (Sentinel-2 SWIR, multi-pass)
# Methane absorbs at 2.2 um (band 12) more than at 1.6 um (band 11). For each pixel the ratio B12/B11 on the newest clear
# pass is compared with its median over earlier passes, both normalised by the scene median (multi-band multi-pass
# method, Varon et al. 2021). A plume shows as a patch a few % darker in the ratio. Sentinel-2 only sees large point
# sources (published detection limits of the order of a tonne of methane an hour or more); surface changes, cloud edges
# and wet ground give look-alikes, so pixels whose band-11 brightness changed by more than 25 % are left out and every
# result says "possible plume: verify".
_S2_CH4_DAY = """//VERSION=3
function setup(){return{input:[{bands:["B11","B12","SCL","dataMask"]}],output:{bands:4,sampleType:"UINT8"},mosaicking:"SIMPLE"}}
function evaluatePixel(s){if(!s.dataMask||[4,5,7].indexOf(s.SCL)<0||s.B11<0.02)return[0,0,0,0];
 var v=Math.max(1,Math.min(65535,Math.round(s.B12/s.B11*30000)));return[Math.floor(v/256),v%256,Math.min(255,Math.round(s.B11*250)),255]}"""
_S2_CH4_REF = """//VERSION=3
function setup(){return{input:[{bands:["B11","B12","SCL","dataMask"]}],output:{bands:4,sampleType:"UINT8"},mosaicking:"ORBIT"}}
function med(a){a.sort(function(x,y){return x-y});return a[Math.floor(a.length/2)]}
function evaluatePixel(ss){var r=[],b=[];for(var i=0;i<ss.length;i++){var s=ss[i];if(!s.dataMask||[4,5,7].indexOf(s.SCL)<0||s.B11<0.02)continue;r.push(s.B12/s.B11);b.push(s.B11)}
 if(r.length<2)return[0,0,0,0];var v=Math.max(1,Math.min(65535,Math.round(med(r)*30000)));return[Math.floor(v/256),v%256,Math.min(255,Math.round(med(b)*250)),255]}"""


def sh_catalog_dates(bb, d_from, d_to, collection='sentinel-2-l2a', max_cloud=40):
    """Acquisition dates over the bbox (Sentinel Hub Catalog, no processing units), newest first."""
    body = {'bbox': bb, 'datetime': f'{_iso(d_from)}/{_iso(d_to, True)}', 'collections': [collection], 'limit': 100}
    r, _ = _sh_post('/api/v1/catalog/1.0.0/search', body)
    out = {}
    for f in r.json().get('features') or []:
        p = f.get('properties') or {}
        dt = p.get('datetime')
        cc = p.get('eo:cloud_cover')
        if not dt:
            continue
        if collection.startswith('sentinel-2') and isinstance(cc, (int, float)) and cc > max_cloud:
            continue
        d = dt[:10]
        if d not in out or (isinstance(cc, (int, float)) and cc < (out[d].get('cloud') if out[d].get('cloud') is not None else 101)):
            out[d] = {'date': d, 'time': dt, 'cloud': cc}
    return sorted(out.values(), key=lambda x: x['date'], reverse=True)


def _ratio_img(png):
    im = Image.open(io.BytesIO(png)).convert('RGBA')
    return im.size, [((p[0] * 256 + p[1]) / 30000, p[2] / 250) if p[3] == 255 else None for p in _flat(im)]


def s2_methane(bb, w, h, day, ref_from, ref_to):
    """Newest-pass and reference ratio rasters for the bbox: (target_png, reference_png, pu)."""
    d = datetime.strptime(day, '%Y-%m-%d').date()
    data_t = [{'type': 'sentinel-2-l2a', 'dataFilter': {'timeRange': {'from': _iso(d), 'to': _iso(d, True)}}}]
    data_r = [{'type': 'sentinel-2-l2a', 'dataFilter': {'timeRange': {'from': _iso(ref_from), 'to': _iso(ref_to, True)}, 'maxCloudCoverage': 60}}]
    t, pu1 = _process(bb, w, h, data_t, _S2_CH4_DAY)
    r, pu2 = _process(bb, w, h, data_r, _S2_CH4_REF)
    return t, r, pu1 + pu2


def _components(cand, w, h, min_px):
    seen, comps = set(), []
    for start in cand:
        if start in seen:
            continue
        stack, comp = [start], []
        seen.add(start)
        while stack:
            i = stack.pop()
            comp.append(i)
            x, y = i % w, i // w
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h:
                        k = ny * w + nx
                        if k in cand and k not in seen:
                            seen.add(k)
                            stack.append(k)
        if len(comp) >= min_px:
            comps.append(comp)
    return comps


CH4_MIN_VALID_PCT = 30.0
CH4_MAX_NOISE = 0.025
CH4_MAX_DROP = 0.20


def methane_detect(t_png, r_png, bb, geom=None, min_px=8):
    """Possible plumes: connected patches where the normalised B12/B11 ratio dropped. Returns (result, overlay PNG or None)."""
    (w, h), T = _ratio_img(t_png)
    _, R = _ratio_img(r_png)
    both = [(i, a, b) for i, (a, b) in enumerate(zip(T, R)) if a and b and b[0] > 0]
    out = {'valid_pct': round(100 * len(both) / max(1, w * h), 1), 'plumes': []}
    if len(both) < 200 or out['valid_pct'] < CH4_MIN_VALID_PCT:
        out['note'] = 'Too few clear land pixels on the newest pass (cloud, water or haze): no check this time.'
        out['usable'] = False
        return out, None
    mt = sorted(a[0] for _, a, _ in both)[len(both) // 2]
    mr = sorted(b[0] for _, _, b in both)[len(both) // 2]
    d = {}
    for i, a, b in both:
        if b[1] > 0 and abs(a[1] / b[1] - 1) > 0.25:        # surface brightness changed: not a gas signal
            continue
        d[i] = a[0] / mt - b[0] / mr
    vals = sorted(d.values())
    if len(vals) < 200:
        out['note'] = 'Too much surface change between the passes to compare.'
        return out, None
    med = vals[len(vals) // 2]
    mad = sorted(abs(v - med) for v in vals)[len(vals) // 2] * 1.4826
    if mad > CH4_MAX_NOISE:
        out.update({'note': f'The scene is too noisy to see gas (spread {100 * mad:.1f}%: haze, thin cloud or mixed ground): no check this time.',
                    'usable': False, 'noise_pct': round(100 * mad, 2)})
        return out, None
    out['usable'] = True
    thr = min(-0.04, med - 4 * mad)
    comps = _components({i for i, v in d.items() if v <= thr}, w, h, min_px)
    # a patch darker than CH4_MAX_DROP on average is a surface or cloud artefact, not gas
    comps = [c for c in comps if -sum(d[i] for i in c) / len(c) <= CH4_MAX_DROP]
    lat = (bb[1] + bb[3]) / 2
    cw = (bb[2] - bb[0]) * 111320 * math.cos(math.radians(lat)) / w
    chh = (bb[3] - bb[1]) * 110574 / h
    ov = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    op = ov.load()
    plumes = []
    for comp in comps:
        xs, ys = [i % w for i in comp], [i // w for i in comp]
        cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
        lon_, lat_ = bb[0] + (cx + 0.5) / w * (bb[2] - bb[0]), bb[3] - (cy + 0.5) / h * (bb[3] - bb[1])
        depth = sum(d[i] for i in comp) / len(comp)
        p = {'lat': round(lat_, 5), 'lon': round(lon_, 5), 'pixels': len(comp), 'area_ha': round(len(comp) * cw * chh / 1e4, 2),
             'mean_drop_pct': round(-100 * depth, 1), 'max_drop_pct': round(-100 * min(d[i] for i in comp), 1),
             'length_m': round(max((max(xs) - min(xs) + 1) * cw, (max(ys) - min(ys) + 1) * chh))}
        if geom:
            p['distance_m'] = round(distance_m(geom, lon_, lat_))
        plumes.append(p)
        for i in comp:
            op[i % w, i // w] = (204, 121, 167, int(min(255, 140 + 115 * min(1.0, (thr - d[i]) / 0.08))))
    plumes.sort(key=lambda p: -p['pixels'] * p['mean_drop_pct'])
    out.update({'plumes': plumes[:5], 'threshold_pct': round(-100 * thr, 1), 'noise_pct': round(100 * mad, 2), 'compared_px': len(vals)})
    if not comps:
        return out, None
    buf = io.BytesIO()
    ov.save(buf, 'PNG', optimize=True)
    return out, buf.getvalue()


# ---------------------------------------------------------------- flares (FIRMS hotspots at known heat sources)
def firms_day(bb, day, sources=FIRMS_SOURCES):
    """Hotspots in the 5 days ending on a past date. NRT products keep about the last two months."""
    key = os.environ.get('FIRMS_MAP_KEY')
    if not key:
        raise SatError('FIRMS_MAP_KEY is not set.')
    area = ','.join(f'{v:.4f}' for v in bb)
    out, seen = [], set()
    for src in sources:
        try:
            r = requests.get(f'https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/{src}/{area}/5/{day}', timeout=60)
        except requests.RequestException as e:
            raise SatError('NASA FIRMS cannot be reached: ' + _hide(e))
        if r.status_code != 200 or not r.text.startswith('latitude'):
            continue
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
            out.append({'lat': lat, 'lon': lon, 'date': row.get('acq_date'), 'time': (row.get('acq_time') or '').zfill(4), 'source': src,
                        'frp_mw': float(frp) if frp not in (None, '') else None, 'daynight': row.get('daynight')})
    return out


def recurring_spots(points, radius_m=500, min_days=3):
    """Group hotspots [(lat, lon, date)] into places seen on at least min_days different days."""
    groups = []
    for lat, lon, day in points:
        for g in groups:
            if haversine_m(lat, lon, g['lat'], g['lon']) <= radius_m:
                g['pts'].append((lat, lon, day))
                g['lat'] = sum(p[0] for p in g['pts']) / len(g['pts'])
                g['lon'] = sum(p[1] for p in g['pts']) / len(g['pts'])
                break
        else:
            groups.append({'lat': lat, 'lon': lon, 'pts': [(lat, lon, day)]})
    out = []
    for g in groups:
        days = sorted({p[2] for p in g['pts']})
        if len(days) >= min_days:
            out.append({'lat': round(g['lat'], 5), 'lon': round(g['lon'], 5), 'days': len(days), 'first': days[0], 'last': days[-1]})
    return out


# ---------------------------------------------------------------- possible oil slicks (Sentinel-1 VV dark patches on water)
# Oil damps the small waves that return radar, so a slick is a patch much darker than the sea around it. Look-alikes:
# calm water (wind below about 3 m/s), rain cells, algae films, wind shadow behind land. Above about 12 m/s slicks mix in.
_S1_VV_DAY = """//VERSION=3
function setup(){return{input:[{bands:["VV","dataMask"]}],output:{bands:1,sampleType:"UINT8"},mosaicking:"SIMPLE"}}
function evaluatePixel(s){if(!s.dataMask||s.VV<=0)return[0];var db=10*Math.log(s.VV)/Math.LN10;return[Math.max(1,Math.min(255,Math.round((db+40)*6)))]}"""


def s1_vv_day(bb, w, h, day):
    d = datetime.strptime(day, '%Y-%m-%d').date()
    raw, pu = _process(bb, w, h, [{'type': 'sentinel-1-grd', 'dataFilter': {'timeRange': {'from': _iso(d), 'to': _iso(d, True)},
                                                                            'acquisitionMode': 'IW', 'polarization': 'DV'},
                                   'processing': {'backCoeff': 'SIGMA0_ELLIPSOID', 'orthorectify': True}}], _S1_VV_DAY)
    return Image.open(io.BytesIO(raw)).convert('L'), pu


def slick_detect(vv_img, water_cls_img, bb, geom=None, dark_db=6.0, min_ha=2.0):
    """Dark patches on water: VV at least dark_db below the median of the water in the scene, grouped, from min_ha."""
    w, h = vv_img.size
    vv, wc = _flat(vv_img), _flat(water_cls_img.resize((w, h), Image.NEAREST))
    water = [i for i, (v, c) in enumerate(zip(vv, wc)) if v and c == 1]
    lat = (bb[1] + bb[3]) / 2
    cw = (bb[2] - bb[0]) * 111320 * math.cos(math.radians(lat)) / w
    chh = (bb[3] - bb[1]) * 110574 / h
    px_ha = cw * chh / 1e4
    out = {'water_ha': round(len(water) * px_ha, 1), 'slicks': []}
    if len(water) < 500:
        out['note'] = 'Too little open water in the watched area to look for slicks.'
        return out, None
    db = lambda v: v / 6 - 40
    sea = sorted(db(vv[i]) for i in water)
    med = sea[len(sea) // 2]
    out['sea_median_db'] = round(med, 1)
    comps = _components({i for i in water if db(vv[i]) <= med - dark_db}, w, h, max(4, int(min_ha / px_ha)))
    ov = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    op = ov.load()
    for comp in comps:
        xs, ys = [i % w for i in comp], [i // w for i in comp]
        cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
        lon_, lat_ = bb[0] + (cx + 0.5) / w * (bb[2] - bb[0]), bb[3] - (cy + 0.5) / h * (bb[3] - bb[1])
        s = {'lat': round(lat_, 5), 'lon': round(lon_, 5), 'area_ha': round(len(comp) * px_ha, 1),
             'contrast_db': round(med - sum(db(vv[i]) for i in comp) / len(comp), 1),
             'length_m': round(max((max(xs) - min(xs) + 1) * cw, (max(ys) - min(ys) + 1) * chh))}
        if geom:
            s['distance_m'] = round(distance_m(geom, lon_, lat_))
        out['slicks'].append(s)
        for i in comp:
            op[i % w, i // w] = (17, 17, 17, 210)
    out['slicks'].sort(key=lambda s: -s['area_ha'])
    out['slicks'] = out['slicks'][:8]
    if not comps:
        return out, None
    buf = io.BytesIO()
    ov.save(buf, 'PNG', optimize=True)
    return out, buf.getvalue()


def om_wind_at(lat, lon, when_iso):
    """Wind speed (m/s) and direction at 10 m at an hour in the past (Open-Meteo, last ~90 days)."""
    d = when_iso[:10]
    j = _om('api.open-meteo.com', '/v1/forecast', {'latitude': round(lat, 4), 'longitude': round(lon, 4), 'timezone': 'UTC', 'start_date': d, 'end_date': d,
                                                  'hourly': 'wind_speed_10m,wind_direction_10m', 'wind_speed_unit': 'ms'})
    hh = j.get('hourly') or {}
    try:
        hr = int(when_iso[11:13])
    except ValueError:
        hr = 12
    sp, di = hh.get('wind_speed_10m') or [], hh.get('wind_direction_10m') or []
    return {'speed_ms': sp[hr] if hr < len(sp) else None, 'from_deg': di[hr] if hr < len(di) else None}


# ---------------------------------------------------------------- yearly land history
CLASS_RGBA = {1: (0, 114, 178, 200), 2: (213, 94, 0, 200), 3: (230, 159, 0, 170), 4: (0, 158, 115, 170)}


def classes_png(cls_img):
    """Colour picture of a class raster (water blue, bare vermillion, sparse orange, dense green; no data clear)."""
    ov = Image.new('RGBA', cls_img.size, (0, 0, 0, 0))
    ov.putdata([CLASS_RGBA.get(v, (0, 0, 0, 0)) for v in _flat(cls_img)])
    buf = io.BytesIO()
    ov.save(buf, 'PNG', optimize=True)
    return buf.getvalue()


def png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, 'PNG', optimize=True)
    return buf.getvalue()


# ---------------------------------------------------------------- HyP3 products: read only the files needed (HTTP range)
class _HttpFile(io.RawIOBase):
    """Seekable read-only file over HTTP range requests (zip members can be read without the whole 200 MB product)."""
    def __init__(self, url):
        self.url, self.pos = url, 0
        r = requests.head(url, timeout=60, allow_redirects=True)
        self.n = int(r.headers.get('Content-Length') or 0)
        if r.status_code != 200 or not self.n or 'bytes' not in (r.headers.get('Accept-Ranges') or 'bytes'):
            raise SatError('No range reads')

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, o, whence=0):
        self.pos = o if whence == 0 else self.pos + o if whence == 1 else self.n + o
        return self.pos

    def readinto(self, b):
        if self.pos >= self.n or not len(b):
            return 0
        end = min(self.n, self.pos + len(b)) - 1
        r = requests.get(self.url, headers={'Range': f'bytes={self.pos}-{end}'}, timeout=300)
        if r.status_code != 206:
            raise SatError(f'Range read refused ({r.status_code}).')
        d = r.content
        b[:len(d)] = d
        self.pos += len(d)
        return len(d)


def hyp3_fetch(url, suffixes, out_dir):
    """Extract the zip members ending with the given suffixes into out_dir: {suffix: path}. Reads only those members
    over HTTP range requests; falls back to downloading the whole zip."""
    import shutil
    import zipfile
    out = {}

    def take(z):
        for suf in suffixes:
            n = next((x for x in z.namelist() if x.endswith(suf)), None)
            if n:
                p = os.path.join(out_dir, suf.strip('_').replace('.', '_') + '.bin')
                with z.open(n) as src, open(p, 'wb') as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
                out[suf] = p
    try:
        with zipfile.ZipFile(io.BufferedReader(_HttpFile(url), buffer_size=4 << 20)) as z:
            take(z)
        return out
    except (SatError, zipfile.BadZipFile, requests.RequestException):
        out.clear()
    zpath = os.path.join(out_dir, 'p.zip')
    with requests.get(url, stream=True, timeout=900) as r:
        if r.status_code != 200:
            raise SatError(f'HyP3 product download failed ({r.status_code}).')
        with open(zpath, 'wb') as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
    with zipfile.ZipFile(zpath) as z:
        take(z)
    os.remove(zpath)
    return out


# ---------------------------------------------------------------- flood: day-by-day prediction, thresholds, scenarios
def _day_level(rain, pct, alert):
    if (pct is not None and pct >= 100) or rain >= 2 * alert:
        return 'high'
    if (pct is not None and pct >= 50) or rain >= alert:
        return 'medium'
    return 'low'


def flood_days(daily, catchment_ha, runoff, storage_m3, pump_m3_day, rain_alert_mm=50.0, scale=1.0, start_used_m3=0.0):
    """Day-by-day prediction: water held in the spare storage carried from day to day (inflow minus pumping, never below
    zero), the share of the storage used and a level per day. scale multiplies the forecast rain (what-if)."""
    out, used = [], start_used_m3
    alert = rain_alert_mm or 50.0
    for d in daily:
        rain = round((d.get('rain_mm') or 0) * scale, 1)
        inflow = rain / 1000 * (catchment_ha or 0) * 10000 * (runoff or 0) if catchment_ha and runoff else 0.0
        used = max(0.0, used + inflow - (pump_m3_day or 0))
        pct = round(100 * used / storage_m3, 1) if storage_m3 else None
        out.append({'date': d.get('date'), 'rain_mm': rain, 'chance_pct': d.get('chance_pct'), 'inflow_m3': round(inflow), 'held_m3': round(used),
                    'storage_used_pct': pct, 'level': _day_level(rain, pct, alert)})
    return out


def flood_prediction(daily, kind, catchment_ha=None, runoff=None, storage_m3=None, pump_m3_day=None, rain_alert_mm=50.0, past=None):
    """Predictive part of the flood analysis: day by day, the first day storage would be full, the rain in 24 hours that
    would fill the spare storage, a drier / wetter what-if (forecast rain -50% / +50%), and how wet the ground already is."""
    alert = rain_alert_mm or 50.0
    days = flood_days(daily, catchment_ha, runoff, storage_m3, pump_m3_day, alert)
    order = {'low': 0, 'medium': 1, 'high': 2}
    peak = max(days, key=lambda d: (order[d['level']], d['storage_used_pct'] or 0, d['rain_mm']), default=None)
    out = {'days': days, 'peak': peak, 'full_on': next((d['date'] for d in days if (d['storage_used_pct'] or 0) >= 100), None)}
    if storage_m3 and catchment_ha and runoff:
        # rain in one day that fills the storage after a day of pumping
        out['fill_rain_mm'] = round((storage_m3 + (pump_m3_day or 0)) / (catchment_ha * 10000 * runoff) * 1000, 1)
    sc = []
    for name, f in (('drier', 0.5), ('forecast', 1.0), ('wetter', 1.5)):
        dd = flood_days(daily, catchment_ha, runoff, storage_m3, pump_m3_day, alert, scale=f)
        top = max(dd, key=lambda d: (order[d['level']], d['storage_used_pct'] or 0, d['rain_mm']), default=None)
        sc.append({'scenario': name, 'rain_factor': f, 'total_rain_mm': round(sum(d['rain_mm'] for d in dd), 1),
                   'peak_storage_pct': max((d['storage_used_pct'] or 0) for d in dd) if storage_m3 and dd else None,
                   'level': top['level'] if top else 'low'})
    out['scenarios'] = sc
    if past:
        r7 = sum((d.get('rain_mm') or 0) for d in past[-7:])
        r14 = sum((d.get('rain_mm') or 0) for d in past[-14:])
        wet = 'wet' if r7 >= 2 * alert else 'damp' if r7 >= alert * 0.6 else 'dry'
        out['antecedent'] = {'rain_7d_mm': round(r7, 1), 'rain_14d_mm': round(r14, 1), 'ground': wet,
                             'note': {'wet': 'The ground is already wet: more of the next rain will run off than the coefficient assumes.',
                                      'damp': 'Some rain in the last week: runoff may be a little higher than assumed.',
                                      'dry': 'Little rain in the last week: the ground can soak up some of the next rain.'}[wet]}
    return out


def flood_merge(a, pred, kind, days=3, rain_alert_mm=50.0):
    """The 3-day level is never lower than the worst single day in the next 3 days (a very wet day after a dry one)."""
    order = {'low': 0, 'medium': 1, 'high': 2}
    near = (pred or {}).get('days', [])[:days]
    if not near:
        return a
    worst = max(near, key=lambda d: (order[d['level']], d.get('storage_used_pct') or 0, d['rain_mm']))
    if order[worst['level']] > order[a['level']]:
        why = (f"{worst['storage_used_pct']:g}% of the storage would be used on {worst['date']}." if (worst.get('storage_used_pct') or 0) >= 50
               else f"{worst['rain_mm']:g} mm of rain forecast on {worst['date']} (your alert level is {rain_alert_mm:g} mm).")
        a = dict(a, level=worst['level'], reasons=[why] + list(a.get('reasons') or []))
        a['actions'] = (FLOOD_ACTIONS.get(kind) or FLOOD_ACTIONS['other'])[worst['level']]
    return a
