"""New and changed safety law from official public sources. Reads only; no keys are needed.
US: Federal Register API. EU: Publications Office (EUR-Lex data). UK: legislation.gov.uk Atom feeds.
It finds texts by publisher and by words in the title. It cannot say if a text applies to a company: people decide that."""
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from urllib.parse import urljoin, urlsplit

import requests

UA = {'User-Agent': 'LawUpdateReader/1.0', 'Accept-Language': 'en'}
FR = 'https://www.federalregister.gov/api/v1/documents.json'
SPARQL = 'https://publications.europa.eu/webapi/rdf/sparql'
UK = 'https://www.legislation.gov.uk/'
MAX_BYTES = 8_000_000
SOURCES = {
    'us_osha': ('OSHA', 'USA', 'occupational-safety-and-health-administration'),
    'us_msha': ('MSHA (mines)', 'USA', 'mine-safety-and-health-administration'),
    'us_epa': ('EPA (environment)', 'USA', 'environmental-protection-agency'),
    'us_faa': ('FAA (aviation)', 'USA', 'federal-aviation-administration'),
    'us_uscg': ('Coast Guard (maritime)', 'USA', 'coast-guard'),
    'us_phmsa': ('PHMSA (pipelines and dangerous goods)', 'USA', 'pipeline-and-hazardous-materials-safety-administration'),
    'eu': ('European Union', 'European Union', ''),
    'uk': ('United Kingdom', 'United Kingdom', ''),
}
TOPICS = {
    'safety': ('Health and safety', r'occupational|workplace|\bworkers?\b|health and safety|safety and health|working (time|conditions)|protective equipment|respirat|fall protection|construction|machinery|lifting|scaffold|\bmines?\b|mining|noise|ergonom|first aid|confined'),
    'chemicals': ('Chemicals and dangerous goods', r'chemical|hazardous (substance|material)|dangerous (goods|substance)|\breach\b|1907/2006|1272/2008|asbestos|biocid|carcinogen|toxic|explosive|pesticide|\bpfas\b|persistent organic'),
    'environment': ('Environment and climate', r'environment|emission|\bwaste|water|air quality|pollut|greenhouse|methane|climate|carbon|sustainab|biodivers|deforest|packaging|recycl|industrial emissions'),
    'fire': ('Fire and buildings', r'\bfire\b|building safety|building regulations|construction products|evacuat'),
    'transport': ('Aviation, ships and transport', r'aviation|aircraft|air carrier|airworth|airport|aerodrome|maritime|vessel|ship|seafar|port state|ballast|pipeline|rail safety|road transport|tachograph|drone|unmanned'),
    'energy': ('Energy, oil and gas', r'offshore|oil and gas|petroleum|natural gas|pressure equipment|electric(al|ity) safety|nuclear|radiation|ionising'),
}
AGENCY_TOPIC = {'us_osha': 'safety', 'us_msha': 'safety', 'us_epa': 'environment', 'us_faa': 'transport', 'us_uscg': 'transport', 'us_phmsa': 'transport'}
# Local notices that come out by the hundred and are not law for a company
NOISE = re.compile(r'^(air plan|approval of air|air quality (implementation|state)|approval and promulgation|clean air plans|designation of areas|finding of failure|.*pesticide tolerance|.*exemption from the requirement of a tolerance|safety zone|special local regulation|drawbridge|security zone|amendment of class|establishment of class|revocation of class|modification of class|.*(instrument approach procedures|standard instrument))', re.I)
WORDS_EU = 'occupational|worker|safety|protective equipment|machinery|chemical|hazard|dangerous|1907/2006|1272/2008|asbestos|biocid|toxic|explosive|emission|waste|pollut|greenhouse|methane|climate|sustainab|packaging|construction products|aviation|maritime|ship|seafar|aerodrome|pressure equipment|ionising'


class LawError(Exception):
    pass


def topics_of(text, source=''):
    t = [k for k, (_, rx) in TOPICS.items() if re.search(rx, text, re.I)]
    a = AGENCY_TOPIC.get(source)
    return ([a] if a and a not in t else []) + t


def clean(s, n):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', str(s or '')).replace('\u00a0', ' ')).strip()[:n]


def d_(v):
    try:
        return date.fromisoformat(str(v or '')[:10])
    except ValueError:
        return None


def _get(url, hops=3, **kw):
    """Read a fixed address. A redirect is followed only on the same host, over https."""
    try:
        kw_h = kw.pop('headers', {})
        with requests.get(url, headers={**UA, **kw_h}, timeout=(10, 60), allow_redirects=False, stream=True, **kw) as r:
            if r.status_code in (301, 302, 303, 307, 308) and hops:
                to = urljoin(r.url, r.headers.get('Location') or '').replace('http://', 'https://', 1)
                if urlsplit(to).hostname != urlsplit(url).hostname:
                    raise LawError('the source moved to another address')
                return _get(to, hops - 1, **({'headers': kw_h} if kw_h else {}))
            if r.status_code != 200:
                raise LawError(f'the source answered {r.status_code}')
            body = b''
            for part in r.iter_content(65536):
                body += part
                if len(body) > MAX_BYTES:
                    raise LawError('the answer is too large')
            return body
    except requests.RequestException as e:
        raise LawError(f'the source could not be reached ({type(e).__name__})')


def parse_us(source, j):
    out = []
    for x in (j or {}).get('results') or []:
        title, url = clean(x.get('title'), 400), str(x.get('html_url') or '')
        if not title or NOISE.search(title) or not url.startswith('https://www.federalregister.gov/') or not d_(x.get('publication_date')):
            continue
        cite = ', '.join(dict.fromkeys(f'{c.get("title")} CFR {c.get("part")}' for c in x.get('cfr_references') or [] if c.get('part')))
        out.append({'source': source, 'ext_id': str(x.get('document_number'))[:60], 'title': title, 'kind': 'proposed' if x.get('type') == 'Proposed Rule' else 'final', 'reference': clean(cite, 120),
                    'summary': clean(x.get('abstract'), 1500), 'url': url[:500], 'published': d_(x.get('publication_date')), 'effective': d_(x.get('effective_on')), 'comment_by': d_(x.get('comments_close_on')), 'topics': topics_of(f'{title} {clean(x.get("abstract"), 600)}', source)})
    return out


def fetch_us(source, since):
    import json
    q = [('per_page', 100), ('order', 'newest'), ('conditions[type][]', 'RULE'), ('conditions[type][]', 'PRORULE'), ('conditions[agencies][]', SOURCES[source][2]), ('conditions[publication_date][gte]', since.isoformat())]
    q += [('fields[]', f) for f in ('title', 'type', 'document_number', 'html_url', 'abstract', 'publication_date', 'effective_on', 'comments_close_on', 'cfr_references')]
    return parse_us(source, json.loads(_get(FR, params=q)))


def parse_eu(j):
    seen = {}
    for b in ((j or {}).get('results') or {}).get('bindings') or []:
        celex, title = b.get('celex', {}).get('value', ''), clean(b.get('title', {}).get('value'), 700)
        if not re.fullmatch(r'3\d{4}[RL]\d{4}', celex) or celex in seen or not d_(b.get('date', {}).get('value')):
            continue
        t = topics_of(title)
        if not t:
            continue
        m = re.search(r'\((?:EU|EC|EU, Euratom)\) (?:No )?(\d+/\d+)', title)
        seen[celex] = {'source': 'eu', 'ext_id': celex, 'title': title[:400], 'kind': 'final', 'reference': f'{"Directive" if celex[5] == "L" else "Regulation"} {m.group(1) if m else celex}', 'summary': '',
                       'url': f'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:{celex}', 'published': d_(b['date']['value']), 'effective': d_(b.get('force', {}).get('value')), 'comment_by': None, 'topics': t}
    return list(seen.values())


def fetch_eu(since):
    import json
    rt = 'http://publications.europa.eu/resource/authority/resource-type/'
    types = ','.join(f'<{rt}{t}>' for t in ('DIR', 'REG', 'DIR_DEL', 'DIR_IMPL', 'REG_IMPL', 'REG_DEL'))
    q = (f'PREFIX cdm: <http://publications.europa.eu/ontology/cdm#> SELECT DISTINCT ?celex ?date ?title WHERE {{ ?w cdm:resource_legal_id_celex ?celex ; cdm:work_date_document ?date ; cdm:work_has_resource-type ?t . FILTER(?t IN ({types})) '
         f'FILTER(?date >= "{since.isoformat()}"^^<http://www.w3.org/2001/XMLSchema#date>) ?e cdm:expression_belongs_to_work ?w ; cdm:expression_uses_language <http://publications.europa.eu/resource/authority/language/ENG> ; cdm:expression_title ?title . '
         f'FILTER(regex(str(?title),"{WORDS_EU}","i")) }} ORDER BY DESC(?date) LIMIT 300')
    return parse_eu(json.loads(_get(SPARQL, params={'query': q}, headers={'Accept': 'application/sparql-results+json'})))


def parse_uk(body, kind='final'):
    if b'<!DOCTYPE' in body[:2000] or b'<!ENTITY' in body:
        raise LawError('the answer could not be read')
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        raise LawError('the answer could not be read')
    a = '{http://www.w3.org/2005/Atom}'
    out = []
    for e in root.iter(f'{a}entry'):
        title, ident = clean(e.findtext(f'{a}title'), 400), str(e.findtext(f'{a}id') or '')
        m = re.search(r'legislation\.gov\.uk/(?:id/)?([a-z]+)/(\d{4})/(\d+)', ident)
        day = d_(e.findtext(f'{a}published')) or d_(e.findtext(f'{a}updated'))
        t = topics_of(title)
        if not m or not title or not day or not t:
            continue
        typ, year, num = m.groups()
        out.append({'source': 'uk', 'ext_id': f'{typ}/{year}/{num}', 'title': title, 'kind': kind, 'reference': f'SI {year}/{num}' if typ == 'uksi' else f'{typ.upper()} {year}/{num}', 'summary': clean(e.findtext(f'{a}summary'), 1500),
                    'url': f'{UK}{typ}/{year}/{num}', 'published': day, 'effective': None, 'comment_by': None, 'topics': t})
    return out


def fetch_uk(since):
    got, err = {}, None
    for typ in ('uksi', 'ukpga'):
        try:
            for x in parse_uk(_get(f'{UK}new/{typ}/data.feed')):
                if x['published'] >= since:
                    got[x['ext_id']] = x
        except LawError as e:
            err = e
    if err and not got:
        raise err
    return list(got.values())


def fetch(source, since):
    return fetch_eu(since) if source == 'eu' else fetch_uk(since) if source == 'uk' else fetch_us(source, since)


def wanted(u, prefs):
    """Does this text fit what the company follows? u: dict with source, topics, title, summary."""
    if u['source'] not in (prefs.get('sources') or []):
        return False
    words = [w.lower() for w in prefs.get('words') or []]
    if words and any(w in f'{u["title"]} {u.get("summary") or ""}'.lower() for w in words):
        return True
    return bool(set(prefs.get('topics') or []) & set(u['topics']))


# Fixed dates every year. (key, title, month, day, who it is for, source law)
FILINGS_US = [
    ('osha300a_post', 'Post the OSHA 300A summary (until 30 April)', 2, 1, 'Employers that must keep OSHA injury records', '29 CFR 1904.32'),
    ('osha_ita', 'Send injury data to OSHA online (Injury Tracking Application)', 3, 2, 'Workplaces that must send it, by size and industry', '29 CFR 1904.41'),
    ('tier2', 'Hazardous chemical inventory (Tier II)', 3, 1, 'Sites with chemicals above the reporting amounts', '40 CFR 370.45'),
    ('ghgrp', 'Greenhouse gas report to the EPA', 3, 31, 'Facilities in the reporting programme. Check the date: the EPA can move it', '40 CFR 98.3'),
    ('tri', 'Toxics Release Inventory (TRI)', 7, 1, 'Facilities above the TRI limits', '40 CFR 372.30'),
]


def filings(today, days=366):
    out = []
    for key, title, m, d, who, law in FILINGS_US:
        x = date(today.year, m, d)
        if x < today:
            x = date(today.year + 1, m, d)
        if x <= today + timedelta(days=days):
            out.append({'date': x.isoformat(), 'title': title, 'text': f'{who}. {law}', 'kind': 'filing'})
    return out
