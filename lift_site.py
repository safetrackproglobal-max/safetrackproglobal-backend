"""Real site context for lift plans (2026-12-25).

Coordinates: the plan drawing is in metres, y pointing down the screen; "plan up" points at true bearing `north_deg`
(0 = plan up is north). The crane in the drawing sits at plan point `origin` and at geographic point (lat, lon).

- to_plan / to_geo: geographic <-> plan metres (local flat-earth, good to well under 0.1 % within a few km).
- imagery_png: a satellite image mosaic around the crane from web map tiles (World Imagery), returned as PNG bytes
  with its rectangle in plan metres. Tiles are cached on disk by the caller.
- osm_buildings: building outlines and heights from OpenStreetMap (Overpass API, ODbL: show "(c) OpenStreetMap
  contributors"). Height from `height`, else `building:levels` x 3 m (estimated), else None (unknown).
Pure functions plus two small network calls; no Flask here.
"""
import io
import math

import requests

R_EARTH = 6378137.0
TILE_URL = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'
TILE_ATTRIBUTION = 'Imagery: Esri, Maxar, Earthstar Geographics and the GIS user community'
OVERPASS_URLS = ('https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter')
OSM_ATTRIBUTION = '(c) OpenStreetMap contributors (ODbL)'
UA = {'User-Agent': 'SafetyPlatformLiftPlanner/1.0 (site context; contact via project site)'}
LEVEL_M = 3.0


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def geo_ok(geo):
    if not isinstance(geo, dict):
        return None
    lat, lon = _f(geo.get('lat')), _f(geo.get('lon'))
    if lat is None or lon is None or not (-85 <= lat <= 85) or not (-180 <= lon <= 180):
        return None
    nd = _f(geo.get('north_deg')) or 0.0
    return {'lat': lat, 'lon': lon, 'north_deg': nd % 360}


def en_from_geo(lat0, lon0, lat, lon):
    """East / north metres of (lat, lon) from (lat0, lon0)."""
    e = math.radians(lon - lon0) * R_EARTH * math.cos(math.radians(lat0))
    n = math.radians(lat - lat0) * R_EARTH
    return e, n


def geo_from_en(lat0, lon0, e, n):
    lat = lat0 + math.degrees(n / R_EARTH)
    lon = lon0 + math.degrees(e / (R_EARTH * math.cos(math.radians(lat0))))
    return lat, lon


def to_plan(geo, origin, lat, lon):
    """Geographic point -> plan metres (x right, y down)."""
    e, n = en_from_geo(geo['lat'], geo['lon'], lat, lon)
    t = math.radians(geo['north_deg'])
    dx = e * math.cos(t) - n * math.sin(t)
    dy = -(n * math.cos(t) + e * math.sin(t))
    return origin[0] + dx, origin[1] + dy


def to_geo(geo, origin, px, py):
    dx, dy = px - origin[0], -(py - origin[1])        # dy now "plan up" positive
    t = math.radians(geo['north_deg'])
    e = dx * math.cos(t) + dy * math.sin(t)
    n = -dx * math.sin(t) + dy * math.cos(t)
    return geo_from_en(geo['lat'], geo['lon'], e, n)


# ---------------------------------------------------------------- imagery
def _tile_xy(lat, lon, z):
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
    return x, y


def _tile_latlon(x, y, z):
    n = 2 ** z
    lon = x / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    return lat, lon


def zoom_for(lat, size_m, target_px=1400, max_z=19):
    """Zoom whose ground resolution gives about target_px pixels across size_m."""
    for z in range(max_z, 10, -1):
        mpp = 156543.03392 * math.cos(math.radians(lat)) / (2 ** z)
        if size_m / mpp <= target_px:
            return z
    return 11


def imagery_png(geo, origin, size_m=200.0, fetch=None, tile_cache=None):
    """Mosaic of tiles covering a square of size_m metres around the crane, cropped and rotated so that it lies
    axis-aligned in PLAN coordinates. Returns (png_bytes, rect) where rect = {x, y, w, h} in plan metres, or raises."""
    from PIL import Image
    size_m = max(40.0, min(float(size_m), 1500.0))
    lat0, lon0 = geo['lat'], geo['lon']
    half = size_m / 2 * 1.45                      # margin so the rotated plan square stays covered
    la1, lo1 = geo_from_en(lat0, lon0, -half, half)
    la2, lo2 = geo_from_en(lat0, lon0, half, -half)
    z = zoom_for(lat0, size_m * 1.45)
    x1, y1 = _tile_xy(la1, lo1, z)
    x2, y2 = _tile_xy(la2, lo2, z)
    tx0, tx1, ty0, ty1 = int(math.floor(x1)), int(math.floor(x2)), int(math.floor(y1)), int(math.floor(y2))
    if (tx1 - tx0 + 1) * (ty1 - ty0 + 1) > 64:
        raise ValueError('area too large')
    mosaic = Image.new('RGB', ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256), (40, 48, 56))
    got = 0
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            key = f'{z}_{tx}_{ty}'
            data = tile_cache.get(key) if tile_cache is not None else None
            if data is None:
                url = TILE_URL.format(z=z, x=tx, y=ty)
                try:
                    r = (fetch or requests.get)(url, headers=UA, timeout=20)
                    data = r.content if getattr(r, 'status_code', 200) == 200 else None
                except Exception:  # noqa
                    data = None
                if data and tile_cache is not None:
                    tile_cache[key] = data
            if not data:
                continue
            try:
                mosaic.paste(Image.open(io.BytesIO(data)).convert('RGB'), ((tx - tx0) * 256, (ty - ty0) * 256))
                got += 1
            except Exception:  # noqa
                continue
    if not got:
        raise ValueError('no imagery tiles could be fetched')

    def px_of(lat, lon):
        fx, fy = _tile_xy(lat, lon, z)
        return (fx - tx0) * 256, (fy - ty0) * 256
    # sample the plan square (axis-aligned in plan coords) out of the north-up mosaic
    out_px = 1400
    rect = {'x': origin[0] - size_m / 2, 'y': origin[1] - size_m / 2, 'w': size_m, 'h': size_m}
    corners = [(rect['x'], rect['y']), (rect['x'] + size_m, rect['y']), (rect['x'] + size_m, rect['y'] + size_m), (rect['x'], rect['y'] + size_m)]
    src = [px_of(*to_geo(geo, origin, px, py)) for px, py in corners]
    # affine transform: output (u, v) -> mosaic (X, Y) using three corners
    (X0, Y0), (X1, Y1), _c, (X3, Y3) = src
    a, b, c = (X1 - X0) / out_px, (X3 - X0) / out_px, X0
    d, e, f = (Y1 - Y0) / out_px, (Y3 - Y0) / out_px, Y0
    img = mosaic.transform((out_px, out_px), Image.AFFINE, (a, b, c, d, e, f), resample=Image.BICUBIC)
    buf = io.BytesIO()
    img.save(buf, 'JPEG', quality=86)
    return buf.getvalue(), rect, {'zoom': z, 'tiles': got, 'attribution': TILE_ATTRIBUTION}


# ---------------------------------------------------------------- buildings
def _height(tags):
    h = _f(str(tags.get('height', '')).replace('m', '').strip()) if tags.get('height') else None
    if h and 0 < h < 1000:
        return round(h, 1), 'measured'
    lv = _f(tags.get('building:levels'))
    if lv and 0 < lv < 200:
        roof = _f(tags.get('roof:levels')) or 0
        return round((lv + roof) * LEVEL_M, 1), 'estimated'
    return None, None


def osm_buildings(geo, origin, radius_m=150.0, fetch=None):
    """[{label, points:[[x,y]...] (plan metres), height_m, height_kind, osm_id}] for buildings within radius_m."""
    radius_m = max(30.0, min(float(radius_m), 800.0))
    q = (f'[out:json][timeout:25];(way["building"](around:{radius_m:.0f},{geo["lat"]:.6f},{geo["lon"]:.6f});'
         f'way["building:part"](around:{radius_m:.0f},{geo["lat"]:.6f},{geo["lon"]:.6f}););out tags geom 400;')
    last = None
    for url in OVERPASS_URLS:
        try:
            r = (fetch or requests.post)(url, data={'data': q}, headers=UA, timeout=40)
            if getattr(r, 'status_code', 200) != 200:
                last = f'HTTP {r.status_code}'
                continue
            js = r.json()
            break
        except Exception as e:  # noqa
            last = str(e)[:120]
    else:
        raise ValueError(f'OpenStreetMap is not reachable right now ({last})')
    out = []
    for el in js.get('elements', []):
        g = el.get('geometry') or []
        if el.get('type') != 'way' or len(g) < 4:
            continue
        pts = [list(map(lambda v: round(v, 2), to_plan(geo, origin, p['lat'], p['lon']))) for p in g]
        if pts[0] == pts[-1]:
            pts = pts[:-1]
        if len(pts) < 3:
            continue
        tags = el.get('tags') or {}
        h, kind = _height(tags)
        name = tags.get('name') or tags.get('addr:housename') or ('Building part' if 'building:part' in tags else 'Building')
        out.append({'label': str(name)[:60], 'points': pts[:200], 'height_m': h, 'height_kind': kind, 'osm_id': el.get('id')})
    return out


def convex_hull(points):
    """Monotone chain; the conservative outline used by the clash checks for non-convex buildings."""
    P = sorted(set((round(x, 3), round(y, 3)) for x, y in points))
    if len(P) <= 2:
        return [list(p) for p in P]

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in P:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(P):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return [list(p) for p in lo[:-1] + hi[:-1]]


# ---------------------------------------------------------------- photo GPS (EXIF)
def _rat(v):
    try:
        return float(v[0]) / float(v[1]) if isinstance(v, tuple) else float(v)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def photo_gps(raw):
    """GPS position, compass direction and time from a photo's EXIF. Returns {} when the photo has none."""
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(raw))
        ex = im.getexif()
    except Exception:  # noqa
        return {}
    out = {}
    try:
        gps = ex.get_ifd(0x8825) or {}
    except Exception:  # noqa
        gps = {}
    if gps:
        def dms(vals, ref):
            if not vals or len(vals) < 3:
                return None
            d, m, s = (_rat(x) for x in vals[:3])
            if None in (d, m, s):
                return None
            v = d + m / 60 + s / 3600
            return -v if ref in ('S', 'W') else v
        lat, lon = dms(gps.get(2), gps.get(1)), dms(gps.get(4), gps.get(3))
        if lat is not None and lon is not None and (lat, lon) != (0.0, 0.0) and -90 <= lat <= 90 and -180 <= lon <= 180:
            out['lat'], out['lon'] = round(lat, 7), round(lon, 7)
            alt = _rat(gps.get(6)) if gps.get(6) is not None else None
            if alt is not None:
                out['altitude_m'] = round(-alt if gps.get(5) == 1 else alt, 1)
        direction = _rat(gps.get(17)) if gps.get(17) is not None else None
        if direction is not None:
            out['direction_deg'] = round(direction % 360, 1)
    try:
        exif = ex.get_ifd(0x8769) or {}
        t = exif.get(36867) or ex.get(306)
        if t:
            out['taken_at'] = str(t).replace(':', '-', 2).replace(' ', 'T')[:19]
    except Exception:  # noqa
        pass
    return out
