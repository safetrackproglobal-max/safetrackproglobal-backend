"""Refresh the offline IP country / network data (DB-IP Lite, CC BY 4.0) used by ipintel.py.
Run monthly from the backend folder:  python scripts/refresh_ipdata.py   then commit geo/ and deploy.
Downloads this month's files (or last month's if not out yet), checks them, and only then replaces geo/*.mmdb.gz."""
import datetime, gzip, os, shutil, sys, tempfile, urllib.request

GEO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'geo')
BASE = 'https://download.db-ip.com/free/dbip-{kind}-lite-{ym}.mmdb.gz'
CHECKS = {'8.8.8.8': 'US', '1.1.1.1': None, '41.66.200.1': 'GH'}


def months():
    d = datetime.date.today().replace(day=1)
    yield d.strftime('%Y-%m')
    yield (d - datetime.timedelta(days=1)).strftime('%Y-%m')


def fetch(kind, tmp):
    for ym in months():
        url = BASE.format(kind=kind, ym=ym)
        dest = os.path.join(tmp, f'{kind}.mmdb.gz')
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'ipdata-refresh/1.0'})
            with urllib.request.urlopen(req, timeout=120) as r, open(dest, 'wb') as f:
                shutil.copyfileobj(r, f)
            return dest, ym
        except Exception as e:  # noqa
            print(f'  {kind} {ym}: {e}')
    sys.exit(f'could not download the {kind} database')


def main():
    import maxminddb
    tmp = tempfile.mkdtemp()
    new = {}
    for kind in ('country', 'asn'):
        path, ym = fetch(kind, tmp)
        raw = gzip.open(path).read()
        mm = os.path.join(tmp, f'{kind}.mmdb')
        open(mm, 'wb').write(raw)
        r = maxminddb.open_database(mm)
        if kind == 'country':
            for ip, cc in CHECKS.items():
                got = ((r.get(ip) or {}).get('country') or {}).get('iso_code')
                if cc and got != cc:
                    sys.exit(f'check failed: {ip} -> {got}, expected {cc}; nothing replaced')
        else:
            if not (r.get('8.8.8.8') or {}).get('autonomous_system_number'):
                sys.exit('check failed: ASN lookup empty; nothing replaced')
        built = datetime.datetime.utcfromtimestamp(r.metadata().build_epoch).date()
        r.close()
        new[kind] = (path, ym, built)
        print(f'{kind}: {ym} edition, built {built}, {len(raw) // 1_000_000} MB, checks passed')
    for kind, (path, ym, built) in new.items():
        shutil.copyfile(path, os.path.join(GEO, f'dbip-{kind}-lite.mmdb.gz'))
    print('geo/ updated. Commit geo/*.mmdb.gz and deploy.')


if __name__ == '__main__':
    main()
