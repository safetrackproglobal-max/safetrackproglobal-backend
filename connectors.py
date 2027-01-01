"""Connections to other systems: chat channels, HR / ERP lists, maintenance work orders and badge readers.

Pure functions (no database, no app), so they can be tested alone. app.py keeps the tables and the routes.
Nothing here is certified by, or made together with, the companies whose systems can be connected: the ready-made
settings are starting points with the standard field names, and every one of them can be changed.
"""
import base64
import hashlib
import html
import json
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlparse

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 2000
MAX_PAGES = 60
LEVELS = {'critical': 2, 'high': 1}


class ConnError(ValueError):
    """A problem the person can act on. retry=False: trying again will not help."""

    def __init__(self, text, retry=True, code=None):
        super().__init__(text)
        self.retry, self.code = retry, code


# ---------------------------------------------------------------- chat channels
CHAT = {
    'slack': {'label': 'Slack', 'hosts': ('hooks.slack.com', 'hooks.slack-gov.com'),
              'help': 'In Slack: make an app for your workspace, switch on Incoming Webhooks, add one to the channel and copy its address.'},
    'teams': {'label': 'Microsoft Teams', 'hosts': ('.logic.azure.com', '.powerplatform.com', '.powerautomate.com', '.webhook.office.com'),
              'help': 'In Teams: open the channel menu, choose Workflows, pick the one that posts to a channel when a webhook request is received, and copy its address.'},
    'google': {'label': 'Google Chat', 'hosts': ('chat.googleapis.com',),
               'help': 'In Google Chat: open the space menu, choose Apps and integrations, add a webhook and copy its address.'},
}
# page prefix in the app -> topic. A notice of a page that is not listed never goes to a channel.
TOPICS = {
    'sites': ('Site warnings (weather, fire, flood, ground)', ('/site-alert', '/site-index', '/site-emergency', '/project-planner')),
    'lifting': ('Lifting', ('/lifting',)),
    'incidents': ('Incidents', ('/incidents',)),
    'actions': ('Corrective actions', ('/capa',)),
    'inspections': ('Inspections and equipment', ('/inspections', '/site-check')),
    'work': ('Ready Check, permits and site work', ('/ready-check', '/today', '/site-sign-in', '/hse-management')),
    'environment': ('Environment', ('/environmental-management',)),
}
# health, whistle-blower and personal matters stay inside SafeTrack, whatever the page
PRIVATE = re.compile(r'injur|exposure|needlestick|health|medical|hospital|patient|first.?aid|fatigue|pregnan|drug|alcohol|workplace.?voice|anonymous|'
                     r'speak.?up|harass|password|sign-in code|verification|two-factor|payment|invoice', re.I)


def chat_url_ok(provider, url):
    p = urlparse(str(url or '').strip())
    spec = CHAT.get(provider)
    h = (p.hostname or '').lower()
    return bool(spec and p.scheme == 'https' and not p.username and len(p.path) > 5
                and any(h == x or (x[0] == '.' and h.endswith(x)) for x in spec['hosts']))


def topic_of(path):
    path = str(path or '')
    if PRIVATE.search(path):
        return None
    return next((k for k, (_l, pre) in TOPICS.items() if any(path == x or path.startswith((x + '/', x + '?')) for x in pre)), None)


def safe_text(title, text, topic):
    """A notice that speaks about a person's health or a private report goes to the channel without its details."""
    if PRIVATE.search(f'{title} {text}'):
        return f'New notice: {TOPICS[topic][0].lower()}', 'The details are private. Open SafeTrack to read them.'
    return title, text


def english_only(title, text):
    """A translated notice keeps its English lines marked; the channel gets the English."""
    en = [x[9:].strip() for x in str(text or '').split('\n') if x.startswith('English: ')]
    return (en[0][:200], '\n'.join(en[1:]) or en[0]) if en else (title, text)


def chat_payload(provider, title, text, link, level='high', company=''):
    title, text = str(title or '')[:200], str(text or '')[:1500]
    mark = {'critical': 'URGENT', 'high': 'Important'}.get(level, 'Message')
    if provider == 'teams':
        body = [{'type': 'TextBlock', 'text': mark, 'weight': 'Bolder', 'color': 'Attention' if level == 'critical' else 'Warning', 'wrap': True},
                {'type': 'TextBlock', 'text': _md(title), 'weight': 'Bolder', 'size': 'Medium', 'wrap': True}]
        if text:
            body.append({'type': 'TextBlock', 'text': _md(text).replace('\n', '\n\n'), 'wrap': True})
        body.append({'type': 'TextBlock', 'text': _md(f'SafeTrack Pro{" · " + company if company else ""}'), 'isSubtle': True, 'size': 'Small', 'wrap': True})
        card = {'$schema': 'http://adaptivecards.io/schemas/adaptive-card.json', 'type': 'AdaptiveCard', 'version': '1.4', 'body': body}
        if link:
            card['actions'] = [{'type': 'Action.OpenUrl', 'title': 'Open in SafeTrack', 'url': link}]
        return {'type': 'message', 'attachments': [{'contentType': 'application/vnd.microsoft.card.adaptive', 'contentUrl': None, 'content': card}]}
    e = (lambda s: html.escape(s, quote=False))          # Slack and Google Chat: & < > are the special signs (also stops @channel pings)
    return {'text': f'*{mark}: {e(title)}*' + (f'\n{e(text)}' if text else '') + (f'\n<{link}|Open in SafeTrack>' if link else '')}


def _md(s):
    return re.sub(r'([\\*_\[\]`])', r'\\\1', str(s))


def dedupe_key(path, title, text):
    """One message for a channel, although every person gets a notice of their own."""
    base = path if re.search(r'\d', str(path or '')) else f'{path}|{title}|{text}'
    return hashlib.sha256(str(base).encode()).hexdigest()[:40]


# ---------------------------------------------------------------- reading values out of any JSON
def get_path(obj, path):
    """'names.0.DisplayName', 'a | b' (first that has a value), 'first + last' (joined with a space)."""
    path = str(path or '').strip()
    if not path:
        return None
    if '|' in path:
        for p in path.split('|'):
            v = get_path(obj, p)
            if v not in (None, ''):
                return v
        return None
    if ' + ' in path:
        vals = [get_path(obj, p) for p in path.split(' + ')]
        return ' '.join(str(v).strip() for v in vals if v not in (None, '')) or None
    if isinstance(obj, dict) and path in obj:            # names with a dot inside, e.g. @odata.nextLink
        return obj[path]
    cur = obj
    for part in path.split('.'):
        if isinstance(cur, list):
            if part.isdigit():
                cur = cur[int(part)] if int(part) < len(cur) else None
                continue
            cur = cur[0] if cur else None
        cur = cur.get(part) if isinstance(cur, dict) else None
        if cur is None:
            return None
    return cur


def fields_of(rec, limit=120):
    """{path: sample value} of one record, so a person can pick fields from a list."""
    out = {}

    def walk(v, p, depth):
        if len(out) >= limit:
            return
        if isinstance(v, dict) and depth < 5:
            for k, x in v.items():
                if k in ('__metadata', 'links', '@odata.etag'):
                    continue
                walk(x, f'{p}.{k}' if p else str(k), depth + 1)
        elif isinstance(v, list):
            if v and depth < 5:
                walk(v[0], f'{p}.0', depth + 1)
        elif p:
            out[p] = str(v)[:80] if v is not None else ''
    walk(rec, '', 0)
    return out


ROW_KEYS = ('value', 'items', 'data', 'results', 'd.results', 'records', 'rows', 'events', 'employees', 'workers')


def rows_of(doc, path=''):
    got = get_path(doc, path) if path else None
    if path:
        if not isinstance(got, list):
            raise ConnError(f'There is no list at "{path}" in the answer.', retry=False)
    elif isinstance(doc, list):
        got = doc
    else:
        got = next((v for v in (get_path(doc, k) for k in ROW_KEYS) if isinstance(v, list)), None)
        if got is None:
            raise ConnError('No list of records was found in the answer. Fill in where the list is.', retry=False)
    return [r for r in got if isinstance(r, dict)]


def next_page(doc, url, got):
    """Address of the next page, or None. Only ever on the same host: the sign-in details go with it."""
    nxt = None
    if isinstance(doc, dict):
        for k in ('@odata.nextLink', 'd.__next', 'nextLink', 'next', 'links.next', 'paging.next'):
            v = get_path(doc, k)
            if isinstance(v, dict):
                v = v.get('href')
            if isinstance(v, str) and v:
                nxt = urljoin(url, v)
                break
        if not nxt and doc.get('hasMore') is True and got:
            try:
                off = int(doc.get('offset') or 0) + int(doc.get('count') or got)
            except (TypeError, ValueError):
                return None
            base = re.sub(r'([?&])offset=\d+&?', r'\1', url).rstrip('?&')
            nxt = f'{base}{"&" if "?" in base else "?"}offset={off}'
    if not nxt or nxt == url:
        return None
    a, b = urlparse(url), urlparse(nxt)
    if b.scheme != 'https' or (a.hostname, a.port or 443) != (b.hostname, b.port or 443):
        raise ConnError('The next page is on another address, so reading stopped.', retry=False)
    return nxt


# ---------------------------------------------------------------- calling the other system
AUTHS = {'none': 'No sign-in', 'bearer': 'Token (Bearer)', 'basic': 'User name and password', 'header': 'Key in a header', 'oauth2': 'OAuth 2.0 client (client ID and secret)'}


def auth_headers(conf, secret, http, check):
    kind = conf.get('auth') or 'none'
    if kind == 'none':
        return {}
    if not secret:
        raise ConnError('The password, key or token is missing.', retry=False)
    if kind == 'bearer':
        return {'Authorization': f'Bearer {secret}'}
    if kind == 'basic':
        return {'Authorization': 'Basic ' + base64.b64encode(f'{conf.get("username") or ""}:{secret}'.encode()).decode()}
    if kind == 'header':
        return {conf.get('header') or 'X-API-Key': secret}
    if kind == 'oauth2':
        check(conf.get('token_url'))
        form = {'grant_type': 'client_credentials', 'client_id': conf.get('username') or '', 'client_secret': secret}
        if conf.get('scope'):
            form['scope'] = conf['scope']
        try:
            r = http.post(conf['token_url'], data=form, headers={'Accept': 'application/json', 'User-Agent': 'SafeTrack-Connections/1.0'}, timeout=15, allow_redirects=False)
        except Exception:
            raise ConnError('The sign-in address did not answer.')
        try:
            tok = r.json().get('access_token') if r.status_code == 200 else None
        except Exception:
            tok = None
        if not tok:
            raise ConnError(f'Sign-in was refused (HTTP {r.status_code}). Check the client ID, the secret and the scope.', retry=r.status_code >= 500, code=r.status_code)
        return {'Authorization': f'Bearer {tok}'}
    raise ConnError('Unknown way to sign in.', retry=False)


def _status_text(code):
    return {401: 'The other system refused the sign-in details (HTTP 401).', 403: 'The account has no right to read this (HTTP 403).',
            404: 'Nothing was found at this address (HTTP 404).', 429: 'The other system asked us to slow down (HTTP 429).'}.get(
        code, f'The other system answered with an error (HTTP {code}).' if code >= 400 else f'The address points somewhere else (HTTP {code}). Use the final address.')


def call(http, check, method, url, headers, body=None, timeout=20):
    """One request -> (status, parsed answer or text). No redirects, at most 5 MB."""
    check(url)
    h = {'Accept': 'application/json, text/csv;q=0.8', 'User-Agent': 'SafeTrack-Connections/1.0', **headers}
    kw = {'headers': h, 'timeout': timeout, 'allow_redirects': False, 'stream': True}
    if body is not None:
        h['Content-Type'] = 'application/json'
        kw['data'] = json.dumps(body, ensure_ascii=False).encode()
    try:
        r = http.request(method, url, **kw)
        raw, t0 = b'', time.time()
        for part in r.iter_content(65536):
            raw += part
            if len(raw) > MAX_BYTES:
                raise ConnError('The answer is larger than 5 MB. Ask for fewer fields or a smaller page.', retry=False)
            if time.time() - t0 > 60:
                raise ConnError('The answer took too long.')
        r.close()
    except ConnError:
        raise
    except Exception:
        raise ConnError('The other system did not answer. Check the address, or try again later.')
    if not 200 <= r.status_code < 300:
        raise ConnError(_status_text(r.status_code), retry=r.status_code in (408, 425, 429) or r.status_code >= 500, code=r.status_code)
    text = raw.decode('utf-8-sig', errors='replace')
    if not text.strip():
        return r.status_code, None
    try:
        return r.status_code, json.loads(text)
    except ValueError:
        return r.status_code, text


def csv_rows(text):
    import csv
    import io
    try:
        dialect = csv.Sniffer().sniff(text[:4000], delimiters=',;\t')
    except csv.Error:
        dialect = csv.excel
    return [{str(k): v for k, v in r.items() if k is not None} for r in csv.DictReader(io.StringIO(text), dialect=dialect)]


def fetch(conf, secret, http, check, since=None, one_page=False, max_rows=MAX_ROWS):
    """-> (records, more). more = the other system has records beyond the limit."""
    url = str(conf.get('url') or '').strip()
    if '{since}' in url:
        url = url.replace('{since}', (since or datetime.utcnow() - timedelta(days=1)).strftime('%Y-%m-%dT%H:%M:%SZ'))
    if 'YOUR-' in url or 'YOUR-' in str(conf.get('token_url') or ''):
        raise ConnError('Replace the parts of the address that start with YOUR- by your own.', retry=False)
    check(url)
    head, out = auth_headers(conf, secret, http, check), []
    for _ in range(MAX_PAGES):
        _s, doc = call(http, check, 'GET', url, head)
        if isinstance(doc, str):
            if doc.lstrip()[:1] == '<':
                raise ConnError('The answer is a web page or XML, not JSON or CSV. Check the address, or ask for JSON (often $format=json).', retry=False)
            out += csv_rows(doc)
            return out[:max_rows], len(out) > max_rows
        rows = rows_of(doc, conf.get('items_path') or '') if doc is not None else []
        out += rows
        nxt = next_page(doc, url, len(rows)) if rows else None
        if one_page or not nxt or len(out) >= max_rows:
            return out[:max_rows], bool(nxt) or len(out) > max_rows
        url = nxt
    return out[:max_rows], True


def text_of(v):
    """A field value as text. Dates of older SAP services (/Date(ms)/) become 2027-01-31."""
    if v is None:
        return ''
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (dict, list)):
        return ''
    s = str(v).strip()
    m = re.fullmatch(r'/Date\((-?\d+)(?:[+-]\d+)?\)/', s)
    if m:
        return (datetime(1970, 1, 1) + timedelta(milliseconds=int(m.group(1)))).date().isoformat()
    m = re.fullmatch(r'(\d{4}-\d\d-\d\d)T\d\d:\d\d.*', s)
    return m.group(1) if m else s


def map_row(rec, mapping):
    return {k: text_of(get_path(rec, p)) for k, p in (mapping or {}).items() if p}


def same(v, wanted):
    return str(v if v is not None else '').strip().lower() in {w.strip().lower() for w in str(wanted or '').split(',') if w.strip()}


def row_hash(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:40]


# ---------------------------------------------------------------- ready-made settings
# The standard names of each system, as its maker documents them. A company's own system can differ: "Test" shows the real fields.
_PEOPLE_BC = {'name': 'displayName', 'email': 'email | personalEmail', 'position': 'jobTitle', 'employee_id': 'number', 'phone': 'mobilePhone | phoneNumber'}
PRESETS = [
    {'key': 'sap_sf_people', 'system': 'SAP', 'label': 'SAP SuccessFactors: people', 'kind': 'people', 'auth': 'basic',
     'url': 'https://YOUR-API-SERVER/odata/v2/User?$format=json&$top=1000&$select=userId,defaultFullName,email,title,department,cellPhone,location,status',
     'items_path': 'd.results', 'ext_path': 'userId', 'left_path': 'status', 'left_values': 'f, inactive',
     'mapping': {'name': 'defaultFullName', 'email': 'email', 'position': 'title', 'department': 'department', 'employee_id': 'userId', 'phone': 'cellPhone', 'site': 'location'},
     'note': 'The user name is written as user@company ID. The account needs the right to export people.'},
    {'key': 'sap_s4_suppliers', 'system': 'SAP', 'label': 'SAP S/4HANA: suppliers as contractors', 'kind': 'contractors', 'auth': 'basic',
     'url': 'https://YOUR-SAP-HOST/sap/opu/odata/sap/API_BUSINESS_PARTNER/A_Supplier?$format=json&$top=500&$select=Supplier,SupplierName',
     'items_path': 'd.results', 'ext_path': 'Supplier', 'mapping': {'name': 'SupplierName'}, 'note': 'Add a $filter if you want only the suppliers who work on your sites.'},
    {'key': 'oracle_people', 'system': 'Oracle', 'label': 'Oracle Fusion HCM: people', 'kind': 'people', 'auth': 'basic',
     'url': 'https://YOUR-ORACLE-HOST/hcmRestApi/resources/11.13.18.05/workers?expand=names,emails&limit=200&onlyData=true',
     'items_path': 'items', 'ext_path': 'PersonNumber',
     'mapping': {'name': 'names.0.DisplayName | names.0.FirstName + names.0.LastName', 'email': 'emails.0.EmailAddress', 'employee_id': 'PersonNumber'},
     'note': 'The account needs the right to read workers.'},
    {'key': 'oracle_suppliers', 'system': 'Oracle', 'label': 'Oracle Fusion: suppliers as contractors', 'kind': 'contractors', 'auth': 'basic',
     'url': 'https://YOUR-ORACLE-HOST/fscmRestApi/resources/11.13.18.05/suppliers?limit=200&onlyData=true', 'items_path': 'items', 'ext_path': 'SupplierNumber',
     'mapping': {'name': 'Supplier'}, 'note': ''},
    {'key': 'bc_people', 'system': 'Microsoft Dynamics', 'label': 'Dynamics 365 Business Central: people', 'kind': 'people', 'auth': 'oauth2',
     'url': 'https://api.businesscentral.dynamics.com/v2.0/YOUR-TENANT-ID/production/api/v2.0/companies(YOUR-COMPANY-ID)/employees',
     'token_url': 'https://login.microsoftonline.com/YOUR-TENANT-ID/oauth2/v2.0/token', 'scope': 'https://api.businesscentral.dynamics.com/.default',
     'items_path': 'value', 'ext_path': 'number', 'left_path': 'status', 'left_values': 'Inactive, Terminated', 'mapping': _PEOPLE_BC,
     'note': 'Register an app in Microsoft Entra and give it access to Business Central.'},
    {'key': 'bc_suppliers', 'system': 'Microsoft Dynamics', 'label': 'Dynamics 365 Business Central: vendors as contractors', 'kind': 'contractors', 'auth': 'oauth2',
     'url': 'https://api.businesscentral.dynamics.com/v2.0/YOUR-TENANT-ID/production/api/v2.0/companies(YOUR-COMPANY-ID)/vendors',
     'token_url': 'https://login.microsoftonline.com/YOUR-TENANT-ID/oauth2/v2.0/token', 'scope': 'https://api.businesscentral.dynamics.com/.default',
     'items_path': 'value', 'ext_path': 'number', 'mapping': {'name': 'displayName', 'contact_email': 'email', 'contact_phone': 'phoneNumber'}, 'note': ''},
    {'key': 'other_people', 'system': 'Other HR system', 'label': 'Any HR system: people', 'kind': 'people', 'auth': 'bearer', 'url': '', 'items_path': '', 'ext_path': '', 'mapping': {}, 'note': 'Works with any address that answers with JSON or CSV.'},
    {'key': 'other_training', 'system': 'Other HR system', 'label': 'Any HR or training system: training records', 'kind': 'training', 'auth': 'bearer', 'url': '', 'items_path': '', 'ext_path': '', 'mapping': {}, 'note': 'People must be in SafeTrack first. Records go into the competence matrix.'},
    {'key': 'other_equipment', 'system': 'Maintenance system (CMMS)', 'label': 'Any maintenance system: equipment list', 'kind': 'equipment', 'auth': 'bearer', 'url': '', 'items_path': '', 'ext_path': '', 'mapping': {}, 'note': 'Assets become equipment with QR tags.'},
    {'key': 'other_contractors', 'system': 'Other ERP', 'label': 'Any ERP: suppliers as contractors', 'kind': 'contractors', 'auth': 'bearer', 'url': '', 'items_path': '', 'ext_path': '', 'mapping': {}, 'note': ''},
    {'key': 'other_sites', 'system': 'Other ERP', 'label': 'Any ERP: sites and plants', 'kind': 'sites', 'auth': 'bearer', 'url': '', 'items_path': '', 'ext_path': '', 'mapping': {}, 'note': ''},
]
GUESS = {
    'name': ('name', 'displayname', 'fullname', 'defaultfullname', 'description', 'assetname', 'suppliername'), 'email': ('email', 'workemail', 'emailaddress', 'mail', 'primaryemail'),
    'position': ('jobtitle', 'position', 'title'), 'department': ('department', 'departmentname', 'dept'), 'employee_id': ('employeeid', 'employeenumber', 'personnumber', 'userid', 'staffid', 'number'),
    'phone': ('mobilephone', 'phone', 'phonenumber', 'cellphone', 'mobile'), 'site': ('site', 'location', 'worksite'), 'category': ('category', 'type', 'assettype', 'class'),
    'make': ('make', 'manufacturer'), 'model': ('model', 'modelnumber'), 'serial_no': ('serialno', 'serialnumber', 'serial'), 'location': ('location', 'site'),
    'supplier': ('supplier', 'vendor'), 'cert_due': ('certdue', 'certificatedue', 'nextinspectiondate'), 'trade': ('trade', 'service'), 'contact_name': ('contactname', 'contact'),
    'contact_email': ('email', 'contactemail'), 'contact_phone': ('phone', 'phonenumber', 'contactphone'), 'code': ('code', 'sitecode', 'number'), 'address': ('address',),
    'lat': ('lat', 'latitude'), 'lon': ('lon', 'lng', 'longitude'), 'kind': ('type', 'kind'), 'course': ('course', 'coursename', 'training', 'trainingname', 'certification'),
    'number': ('certificatenumber', 'certificateno', 'number'), 'provider': ('provider', 'issuer', 'trainer'), 'issued_on': ('issuedon', 'completedon', 'completiondate', 'issuedate'),
    'expires_on': ('expireson', 'expirydate', 'expirationdate', 'validuntil'),
}


def guess_mapping(fields, columns, have=None):
    """Fill the empty places of a mapping from the field names that were really found."""
    out = {k: v for k, v in (have or {}).items() if v}
    plain = {}
    for p in fields:
        tail = [x for x in p.split('.') if not x.isdigit()]
        plain.setdefault(re.sub(r'[^a-z0-9]', '', tail[-1].lower()), p)
    for c in columns:
        if c not in out:
            hit = next((plain[g] for g in GUESS.get(c, (c.replace('_', ''),)) if g in plain), None)
            if hit:
                out[c] = hit
    return out


# ---------------------------------------------------------------- work orders
WO_FIELDS = {'reference': 'SafeTrack number', 'title': 'Title', 'description': 'What is wrong and what to do', 'priority': 'Priority', 'due_date': 'Due date',
             'equipment': 'Equipment name', 'equipment_tag': 'Equipment tag', 'serial_no': 'Serial number', 'location': 'Location', 'assigned_to': 'Person in charge', 'link': 'Link to SafeTrack'}
WO_BODY = {'reference': '{reference}', 'title': '{title}', 'description': '{description}', 'priority': '{priority}', 'dueDate': '{due_date}', 'asset': '{equipment_tag}', 'location': '{location}', 'url': '{link}'}


def fill(template, values):
    """{'a.b': '{title}'} -> {'a': {'b': 'Repair guard'}}. Only the known {names} are replaced, and never twice."""
    out = {}
    for k, t in (template or {}).items():
        v = re.sub(r'\{([a-z_]+)\}', lambda m: str(values.get(m.group(1)) if values.get(m.group(1)) is not None else '') if m.group(1) in WO_FIELDS else m.group(0), str(t))
        cur, parts = out, str(k).split('.')
        for p in parts[:-1]:
            nxt = cur.get(p)
            if not isinstance(nxt, dict):
                nxt = cur[p] = {}
            cur = nxt
        cur[parts[-1]] = v
    return out


# ---------------------------------------------------------------- badge readers
BADGE_GUESS = {'badge': ('badge', 'badge_id', 'badgeId', 'badgeNumber', 'card', 'card_id', 'cardNumber', 'credential'), 'name': ('name', 'person_name', 'personName', 'holder', 'cardholder', 'fullName'),
               'employee_id': ('employee_id', 'employeeId', 'employeeNumber', 'personNumber'), 'company': ('company', 'organisation', 'organization', 'firm'),
               'direction': ('direction', 'event', 'eventType', 'type', 'in_out', 'inOut'), 'time': ('time', 'timestamp', 'occurred_at', 'eventTime', 'dateTime', 'date'), 'id': ('id', 'event_id', 'eventId')}
IN_WORDS = 'in, entry, enter, entered, entrance, 1'
OUT_WORDS = 'out, exit, leave, left, exited, 0'


def when(v, tz=None):
    """Time of an event in UTC without zone, or None. A time without a zone is read in the zone of the reader."""
    if v in (None, ''):
        return None
    s = str(v).strip()
    if re.fullmatch(r'\d{10}(\.\d+)?|\d{13}', s):
        return datetime(1970, 1, 1) + timedelta(seconds=float(s) / (1000 if len(s) == 13 else 1))
    try:
        d = datetime.fromisoformat(s.replace('Z', '+00:00').replace(' ', 'T', 1) if s[10:11] in (' ', 'T') else s)
    except ValueError:
        return None
    if d.tzinfo is None:
        if tz:
            try:
                from zoneinfo import ZoneInfo
                d = d.replace(tzinfo=ZoneInfo(tz))
            except Exception:
                return d
        else:
            return d
    return d.astimezone(timezone.utc).replace(tzinfo=None)


def badge_event(rec, conf):
    """One record of the reader -> {badge, name, employee_id, company, way: in|out|None, at, id}"""
    m = conf.get('mapping') or {}

    def val(k):
        p = m.get(k)
        v = get_path(rec, p) if p else next((rec[g] for g in BADGE_GUESS[k] if rec.get(g) not in (None, '') and not isinstance(rec.get(g), (dict, list))), None)
        return str(v).strip()[:160] if v is not None and not isinstance(v, (dict, list)) else ''
    d = val('direction')
    way = 'in' if same(d, conf.get('in_values') or IN_WORDS) else 'out' if same(d, conf.get('out_values') or OUT_WORDS) else None
    return {'badge': val('badge'), 'name': val('name'), 'employee_id': val('employee_id'), 'company': val('company'), 'way': way, 'raw_way': d,
            'at': when(val('time'), conf.get('tz')), 'id': val('id')}


def events_of(doc, path=''):
    if isinstance(doc, dict) and not path:
        try:
            return rows_of(doc)
        except ConnError:
            return [doc]
    return rows_of(doc, path)


# ---------------------------------------------------------------- time
def backoff(n):
    return timedelta(seconds=(60, 300, 1800, 7200, 21600)[min(max(n, 1), 5) - 1])
