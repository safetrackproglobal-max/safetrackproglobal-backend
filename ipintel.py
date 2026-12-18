"""IP intelligence, offline: country, network owner (ASN) and network type for an IP address.

Data: DB-IP Lite country + ASN databases (geo/*.mmdb.gz), licensed CC BY 4.0, "IP Geolocation by DB-IP"
https://db-ip.com. No outside calls are made at lookup time. Refresh the two files monthly (see geo/README.txt).

network kind:
  'hosting'  - cloud / data-centre / VPN provider network (a person is very likely using a VPN, proxy or server)
  'isp'      - ordinary home, mobile or business internet provider
  'private'  - local or internal address
  'unknown'  - not in the databases
The hosting label is a strong hint, not proof: VPN services rent space in data centres, and a few companies
route staff traffic through cloud gateways.
"""
import gzip
import ipaddress
import os
import tempfile
import threading
from functools import lru_cache

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'geo')
_LOCK = threading.Lock()
_DB = {'country': None, 'asn': None, 'tried': False}
_SHARED = ipaddress.ip_network('100.64.0.0/10')     # carrier / platform internal range (Railway proxies)

# Cloud, data-centre and VPN networks by ASN number (common ones; the keyword list below catches more).
HOSTING_ASNS = {
    16509, 14618, 8987,            # Amazon
    15169, 396982, 19527,          # Google / Google Cloud
    8075, 8068,                    # Microsoft / Azure
    14061,                         # DigitalOcean
    63949,                         # Linode / Akamai cloud
    20473,                         # Vultr (Choopa)
    16276,                         # OVH
    24940,                         # Hetzner
    51167,                         # Contabo
    60781, 28753,                  # Leaseweb
    9009,                          # M247 (used by many VPN services)
    60068, 212238,                 # Datacamp / CDN77 (used by many VPN services)
    39351,                         # 31173 Services (Mullvad VPN)
    31898,                         # Oracle Cloud
    45102,                         # Alibaba Cloud
    132203,                        # Tencent Cloud
    12876,                         # Scaleway
    36352,                         # ColoCrossing
    13335,                         # Cloudflare (WARP)
}

HOSTING_WORDS = (
    'hosting', 'host ', 'hostinger', 'cloud', 'server', 'datacenter', 'data center', 'data centre', 'datacentre', 'vps',
    'colo', 'vpn', 'proxy', 'dedicated', 'digitalocean', 'linode', 'akamai connected cloud', 'ovh', 'hetzner', 'contabo',
    'vultr', 'choopa', 'leaseweb', 'm247', 'datacamp', 'cdn77', 'oracle', 'alibaba', 'tencent', 'scaleway', 'ionos',
    'colocrossing', 'psychz', 'quadranet', 'zenlayer', 'g-core', 'gcore', 'packethub', 'tefincom', 'clouvider',
    'worldstream', 'frantech', 'ip volume', 'xtom', 'hostroyale', 'stark industries', 'aeza', 'netcup', 'kamatera',
    'upcloud', 'hostwinds', 'ramnode', 'multacom', '31173 services', 'mullvad', 'private internet access', 'nordvpn',
    'expressvpn', 'surfshark', 'proton', 'windscribe', 'cyberghost', 'hide.me', 'ipvanish', 'tzulo', 'performive',
    'buyvm', 'racknerd', 'fastly', 'hivelocity', 'servers.com', 'datapacket', 'cdnext', 'amazon', 'google llc', 'microsoft',
)
# Words that mean an ordinary provider even when a hosting word appears ("Cloud" in a telco brand name).
ISP_WORDS = ('telecom', 'mobile', 'broadband', 'cable', 'wireless', 'ooredoo', 'vodafone', 'mtn', 'airtel', 'etisalat',
             'orange', 'telekom', 'telefonica', 'verizon', 'comcast', 'at&t', 'sky uk', 'bt ', 'vodacom', 'safaricom')
HOSTING_STRICT = ('vpn', 'proxy', 'hosting', 'datacenter', 'data center', 'data centre', 'vps', 'mullvad', 'm247', 'datacamp')


def _open(kind):
    import maxminddb
    gz = os.path.join(_DIR, f'dbip-{kind}-lite.mmdb.gz')
    raw = gzip.open(gz).read()
    return maxminddb.open_database(_write_tmp(kind, raw), maxminddb.MODE_MEMORY)


def _write_tmp(kind, raw):
    p = os.path.join(tempfile.gettempdir(), f'safetrack-dbip-{kind}-{len(raw)}.mmdb')
    if not (os.path.exists(p) and os.path.getsize(p) == len(raw)):
        tmp = p + f'.{os.getpid()}'
        with open(tmp, 'wb') as f:
            f.write(raw)
        os.replace(tmp, p)
    return p


def _load():
    if _DB['tried']:
        return
    with _LOCK:
        if _DB['tried']:
            return
        for kind in ('country', 'asn'):
            try:
                _DB[kind] = _open(kind)
            except Exception:  # noqa: missing file or reader: lookups return 'unknown'
                _DB[kind] = None
        _DB['tried'] = True


def available():
    _load()
    return bool(_DB['country'])


def network_kind(asn, org):
    o = (org or '').lower()
    if asn in HOSTING_ASNS:
        return 'hosting'
    if any(w in o for w in HOSTING_STRICT):
        return 'hosting'
    if any(w in o for w in ISP_WORDS):
        return 'isp'
    if any(w in o for w in HOSTING_WORDS):
        return 'hosting'
    return 'isp' if (asn or o) else 'unknown'


@lru_cache(maxsize=50000)
def lookup(ip):
    """{'ip', 'cc', 'country', 'asn', 'org', 'kind', 'label'} for an IP string; never raises."""
    out = {'ip': ip, 'cc': None, 'country': None, 'asn': None, 'org': None, 'kind': 'unknown', 'label': None}
    try:
        a = ipaddress.ip_address((ip or '').strip())
    except ValueError:
        return out
    if (a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_unspecified or a.is_multicast
            or (a.version == 4 and a in _SHARED)):
        out.update(kind='private', label='Internal / private network')
        return out
    _load()
    try:
        c = _DB['country'].get(str(a)) if _DB['country'] else None
        if c:
            ct = c.get('country') or c.get('continent') or {}
            out['cc'] = ct.get('iso_code') or ct.get('code')
            out['country'] = (ct.get('names') or {}).get('en')
        n = _DB['asn'].get(str(a)) if _DB['asn'] else None
        if n:
            out['asn'] = n.get('autonomous_system_number')
            out['org'] = (n.get('autonomous_system_organization') or '')[:120] or None
    except Exception:  # noqa
        pass
    out['kind'] = network_kind(out['asn'], out['org'])
    parts = [out['country'] or 'Unknown country']
    if out['org']:
        parts.append(out['org'])
    if out['kind'] == 'hosting':
        parts.append('Hosting / VPN network')
    out['label'] = ' · '.join(parts)[:200]
    return out


# ---------------------------------------------------------------- country distance (impossible travel)
# geo/country_centroids.json: label points of countries from Natural Earth (public domain), [lat, lon] per ISO code.
_CENTROIDS = {}


def centroid(cc):
    if not _CENTROIDS:
        try:
            import json
            with open(os.path.join(_DIR, 'country_centroids.json'), encoding='utf-8') as f:
                _CENTROIDS.update(json.load(f))
        except Exception:  # noqa
            _CENTROIDS['_'] = None
    return _CENTROIDS.get((cc or '').upper())


def country_km(cc1, cc2):
    """Great-circle km between two countries' centre points, or None if unknown."""
    import math
    a, b = centroid(cc1), centroid(cc2)
    if not a or not b:
        return None
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return round(2 * 6371 * math.asin(min(1.0, math.sqrt(h))))
