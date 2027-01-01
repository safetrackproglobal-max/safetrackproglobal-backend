"""Document control <-> the systems where companies keep files: SharePoint, OneDrive, Google Drive, Dropbox, Outlook, Gmail, DocuSign, Adobe Acrobat Sign, Salesforce, HubSpot.

No database here. Every company signs in with its own app or key, made in its own tenant, so SafeTrack never holds a key that opens more than that company.
A provider talks only to the hosts of that provider. Secrets never appear in an error text. Nothing is ever deleted in the other system.

make(provider, conf, secret, http, check) -> an object with some of:
  test()                           -> one sentence: what was reached
  files()                          -> [{'id', 'name', 'rev', 'size'}] of the chosen folder and the folders inside it
  read(file)                       -> bytes
  put(name, raw, mime)             -> id of the new file
  mails(since)                     -> [{'id', 'name', 'rev', 'size', 'from', 'subject', 'raw' or 'get'}] attachments
  attach(record, name, raw, mime)  -> id (Salesforce, HubSpot)
  send(title, name, raw, signers, message) -> id;  state(id) -> word;  signed(id) -> PDF bytes;  cancel(id)
"""
import base64
import json
import re
import time
from datetime import datetime, timedelta
from urllib.parse import quote, urlencode, urljoin, urlparse

MAX_FILE = 25 * 1024 * 1024
MAX_LIST = 3000
UA = 'SafeTrack-Connections/1.0'
TYPES = {'.pdf': 'application/pdf', '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
         '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation', '.csv': 'text/csv', '.txt': 'text/plain', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}


class LinkError(ValueError):
    def __init__(self, text, retry=True):
        super().__init__(text)
        self.retry = retry


# field: (key, label, secret, help, required)
PROVIDERS = {
    'sharepoint': {'label': 'SharePoint', 'kind': 'files', 'ways': ('in', 'out', 'both'), 'hosts': ('graph.microsoft.com', 'login.microsoftonline.com', '.sharepoint.com'),
                   'fields': (('tenant', 'Directory (tenant) ID', False, '', True), ('client', 'Application (client) ID', False, '', True), ('site', 'Address of the SharePoint site', False, 'https://yourcompany.sharepoint.com/sites/HSE', True),
                              ('library', 'Library', False, 'Empty: the main library (Documents)', False), ('folder', 'Folder', False, 'For example HSE/Procedures. Empty: the whole library', False), ('secret', 'Client secret', True, '', True)),
                   'steps': ('In Microsoft Entra, open App registrations and choose New registration. Any name will do.', 'Under API permissions add Microsoft Graph, Application permissions, Sites.Selected, and give consent as administrator.',
                             'Give this app read or write access to the one site (your SharePoint administrator can do this). Sites.ReadWrite.All also works, but it opens all sites.', 'Under Certificates & secrets make a client secret and copy its Value.')},
    'onedrive': {'label': 'OneDrive', 'kind': 'files', 'ways': ('in', 'out', 'both'), 'hosts': ('graph.microsoft.com', 'login.microsoftonline.com', '.sharepoint.com'),
                 'fields': (('tenant', 'Directory (tenant) ID', False, '', True), ('client', 'Application (client) ID', False, '', True), ('user', 'Work e-mail of the owner of the OneDrive', False, 'hse@yourcompany.com', True),
                            ('folder', 'Folder', False, 'Empty: the whole drive', False), ('secret', 'Client secret', True, '', True)),
                 'steps': ('In Microsoft Entra, open App registrations and choose New registration.', 'Under API permissions add Microsoft Graph, Application permissions, Files.ReadWrite.All (Files.Read.All to only read), and give consent as administrator.',
                           'Under Certificates & secrets make a client secret and copy its Value.', 'This works with OneDrive for work or school, not with a private OneDrive.')},
    'google_drive': {'label': 'Google Drive', 'kind': 'files', 'ways': ('in', 'out', 'both'), 'hosts': ('www.googleapis.com', 'oauth2.googleapis.com'),
                     'fields': (('folder', 'Address of the folder', False, 'https://drive.google.com/drive/folders/...', True), ('secret', 'Key file of the service account (JSON)', True, 'Open the file and paste all of its text', True)),
                     'steps': ('In the Google Cloud console make a project and switch on the Google Drive API.', 'Under IAM, Service accounts, make a service account and add a key of the type JSON.', 'Share the Drive folder with the e-mail address of the service account.',
                               'To send documents to Google Drive the folder must be in a shared drive, because a service account has no storage of its own.')},
    'dropbox': {'label': 'Dropbox', 'kind': 'files', 'ways': ('in', 'out', 'both'), 'hosts': ('api.dropboxapi.com', 'content.dropboxapi.com'),
                'fields': (('client', 'App key', False, '', True), ('app_secret', 'App secret', True, '', True), ('code', 'Access code', True, 'Press "Get the code", allow the access, and paste the code. It works once, for a few minutes.', True), ('folder', 'Folder', False, '/HSE. Empty: the whole app folder', False)),
                'steps': ('In the Dropbox App Console choose Create app, Scoped access.', 'Under Permissions tick files.metadata.read, files.content.read and files.content.write, then Submit.', 'Copy the App key and App secret from the Settings tab.', 'Press "Get the code" here and allow the access.')},
    'outlook': {'label': 'Outlook', 'kind': 'mail', 'ways': ('in',), 'hosts': ('graph.microsoft.com', 'login.microsoftonline.com'),
                'fields': (('tenant', 'Directory (tenant) ID', False, '', True), ('client', 'Application (client) ID', False, '', True), ('user', 'Mailbox', False, 'hse-documents@yourcompany.com', True), ('folder', 'Mail folder', False, 'For example SafeTrack', True), ('secret', 'Client secret', True, '', True)),
                'steps': ('In Outlook make a folder for the e-mails whose attachments belong in document control, and move or route e-mails there.', 'In Microsoft Entra, open App registrations and choose New registration.', 'Under API permissions add Microsoft Graph, Application permissions, Mail.Read, and give consent as administrator.',
                          'Limit the app to this one mailbox with an application access policy in Exchange.', 'Under Certificates & secrets make a client secret and copy its Value.')},
    'gmail': {'label': 'Gmail', 'kind': 'mail', 'ways': ('in',), 'hosts': ('imap.gmail.com',),
              'fields': (('user', 'Gmail address', False, 'hse-documents@yourcompany.com', True), ('folder', 'Label', False, 'For example SafeTrack', True), ('secret', 'App password', True, '16 letters', True)),
              'steps': ('In Gmail make a label for the e-mails whose attachments belong in document control. A filter can add it for you.', 'Switch on two-step verification for this Google account.', 'Make an app password at myaccount.google.com/apppasswords and paste it here.', 'Use a mailbox made for documents, not a personal one: an app password opens the whole mailbox. SafeTrack opens only this label, and only to read.')},
    'docusign': {'label': 'DocuSign', 'kind': 'sign', 'ways': (), 'hosts': ('account.docusign.com', 'account-d.docusign.com', '.docusign.net'),
                 'fields': (('client', 'Integration key', False, '', True), ('user', 'User ID', False, 'The API user name, a long code', True), ('demo', 'Test account (developer sandbox)', False, 'yes or no', False), ('secret', 'RSA private key', True, 'The whole text, with the BEGIN and END lines', True)),
                 'steps': ('In DocuSign open Settings, Apps and Keys, and choose Add app and integration key.', 'Under Service integration generate an RSA key pair and copy the private key.', 'Add the redirect address https://www.safetrackproglobal.com/ to the app.', 'After saving, press "Give permission" once and sign in to DocuSign as the user of the User ID.')},
    'adobe_sign': {'label': 'Adobe Acrobat Sign', 'kind': 'sign', 'ways': (), 'hosts': ('api.adobesign.com', '.adobesign.com', '.echosign.com'),
                   'fields': (('secret', 'Integration key', True, '', True),),
                   'steps': ('In Acrobat Sign open Account, Acrobat Sign API, API information.', 'Choose Integration key and tick agreement_read, agreement_write, agreement_send and library_read.', 'Copy the key and paste it here.')},
    'salesforce': {'label': 'Salesforce', 'kind': 'crm', 'ways': ('pick', 'out'), 'hosts': ('.my.salesforce.com',),
                   'fields': (('site', 'My Domain address', False, 'https://yourcompany.my.salesforce.com', True), ('client', 'Consumer key', False, '', True), ('secret', 'Consumer secret', True, '', True)),
                   'steps': ('In Salesforce Setup make an external client app or connected app with OAuth and the scope api.', 'Switch on Client Credentials Flow and choose the user it runs as.', 'Copy the consumer key and consumer secret.')},
    'hubspot': {'label': 'HubSpot', 'kind': 'crm', 'ways': ('pick', 'out'), 'hosts': ('api.hubapi.com',),
                'fields': (('secret', 'Access token of the private app', True, 'Starts with pat-', True),),
                'steps': ('In HubSpot open Settings, Integrations, Private apps, and create one.', 'Give it the scopes files, crm.objects.contacts.write, crm.objects.companies.write and crm.objects.deals.write.', 'Copy the access token.')},
}


def host_ok(provider, url):
    u = urlparse(str(url or ''))
    h = (u.hostname or '').lower()
    return u.scheme == 'https' and u.port in (None, 443) and not u.username and any(h == x or (x.startswith('.') and h.endswith(x)) for x in PROVIDERS[provider]['hosts'])


def clean(provider, b, old=None):
    """Fields of the form -> (conf, secrets that were typed). Raises LinkError with a text for the person."""
    spec, conf, sec = PROVIDERS[provider], {}, {}
    for key, label, secret, _help, need in spec['fields']:
        v = b.get(key)
        v = str(v if v is not None else '' if secret else (old or {}).get(key) or '').strip()
        if secret:
            if v:
                sec[key] = v[:12000]
            continue
        v = v[:500]
        if need and not v:
            raise LinkError(f'Fill in: {label}.', False)
        if v:
            conf[key] = v
    for k in ('tenant', 'client'):
        if k in conf and not re.fullmatch(r'[A-Za-z0-9._-]{3,200}', conf[k]):
            raise LinkError('An ID has letters, digits, dots and lines only. Copy it again.', False)
    if 'site' in conf:
        conf['site'] = conf['site'].split('?')[0].rstrip('/')
        if not conf['site'].startswith('https://'):
            conf['site'] = 'https://' + conf['site'].split('://')[-1]
        if not host_ok(provider, conf['site']):
            raise LinkError({'sharepoint': 'The address must be on sharepoint.com, for example https://yourcompany.sharepoint.com/sites/HSE.', 'salesforce': 'Use your My Domain address. It ends with .my.salesforce.com.'}[provider], False)
        if provider == 'sharepoint':                          # a copied library or page address: only the site part counts
            m = re.match(r'(https://[^/]+(?:/(?:sites|teams)/[^/]+)?)', conf['site'])
            conf['site'] = m[1]
        else:
            conf['site'] = f'https://{urlparse(conf["site"]).hostname}'
    if 'user' in conf and provider in ('onedrive', 'outlook', 'gmail') and not re.fullmatch(r'[^@\s/\\]+@[^@\s/\\]+\.[^@\s/\\]+', conf['user']):
        raise LinkError('Fill in a whole e-mail address.', False)
    if provider == 'docusign':
        conf['demo'] = 'yes' if str(conf.get('demo') or '').lower() in ('yes', 'true', '1') else 'no'
        if not re.fullmatch(r'[0-9a-fA-F-]{30,40}', conf['user']):
            raise LinkError('The User ID is a long code like 1a2b3c4d-.... It is on the page Apps and Keys.', False)
        if 'secret' in sec:
            sec['secret'] = sec['secret'].replace('\\n', '\n')
            if 'PRIVATE KEY' not in sec['secret']:
                raise LinkError('Paste the whole private key, with the BEGIN and END lines.', False)
    if provider == 'google_drive':
        m = re.search(r'(?:folders/|id=)([A-Za-z0-9_-]{10,100})', conf['folder']) or re.fullmatch(r'([A-Za-z0-9_-]{10,100})', conf['folder'])
        if not m:
            raise LinkError('Paste the address of the Google Drive folder. It has /folders/ in it.', False)
        conf['folder'] = m[1]
        if 'secret' in sec:
            try:
                k = json.loads(sec['secret'])
                ok = k['type'] == 'service_account' and 'PRIVATE KEY' in k['private_key'] and '@' in k['client_email']
            except (ValueError, KeyError, TypeError):
                ok = False
            if not ok:
                raise LinkError('This is not the key file of a service account. Open the JSON file and paste all of its text.', False)
            sec['secret'] = json.dumps({'private_key': k['private_key'], 'client_email': k['client_email'], 'private_key_id': str(k.get('private_key_id') or '')})
            conf['account'] = k['client_email'][:200]
        elif (old or {}).get('account'):
            conf['account'] = old['account']
    elif 'folder' in conf:
        parts = [p.strip() for p in conf['folder'].replace('\\', '/').split('/') if p.strip()]
        if any(p in ('.', '..') for p in parts) or re.search(r'[\x00-\x1f"*:<>?|]', conf['folder']):
            raise LinkError('The name of the folder has a character that cannot be used.', False)
        conf['folder'] = '/'.join(parts)
        if not conf['folder']:
            conf.pop('folder')
    if provider == 'gmail' and 'secret' in sec:
        sec['secret'] = re.sub(r'\s+', '', sec['secret'])
    w = b.get('way', (old or {}).get('way'))
    if spec['ways']:
        conf['way'] = w if w in spec['ways'] else spec['ways'][0]
    every = b.get('every', (old or {}).get('every'))
    conf['every'] = every if every in (1, 6, 24) else 6
    return conf, sec


def missing(provider, sec):
    return [label for key, label, secret, _h, need in PROVIDERS[provider]['fields'] if secret and need and not sec.get(key) and not (key == 'code' and sec.get('refresh'))]


def file_name(title, version, ext):
    base = re.sub(r'[\x00-\x1f"*:<>?|/\\#%]+', ' ', str(title or 'Document'))
    base = re.sub(r'\s+', ' ', base).strip(' .~')[:120] or 'Document'
    return f'{base} (v{version}){ext}'


# ------------------------------------------------------------------ calls
SAY = {400: 'did not accept the request', 401: 'refused the sign-in', 403: 'says this app has no right to do this. Check the permissions in the steps', 404: 'cannot find this folder, site or record', 409: 'says a file with this name exists already',
       423: 'says the file is locked', 429: 'asked us to slow down', 507: 'says the storage is full'}


class Base:
    def __init__(self, provider, conf, sec, http, check):
        self.p, self.conf, self.sec, self.http, self.check = provider, conf, sec, http, check
        self.label, self._tok = PROVIDERS[provider]['label'], None
        self.new_secret = None                                 # Dropbox: the lasting key that replaces the one-time code

    def raw(self, method, url, headers=None, data=None, limit=MAX_FILE + 2_000_000, follow=False, timeout=40, ok=(200, 201, 202, 204)):
        if not host_ok(self.p, url):
            raise LinkError(f'{self.label} gave an address that is not its own.', False)
        self.check(url)
        try:
            r = self.http.request(method, url, headers={'User-Agent': UA, **(headers or {})}, data=data, timeout=timeout, allow_redirects=False, stream=True)
            if follow and r.status_code in (301, 302, 307):
                to = urljoin(url, r.headers.get('Location') or '')
                r.close()
                return self.raw('GET', to, None, None, limit, False, timeout)       # the download address carries its own short key: ours stays home
            body, t0 = b'', time.time()
            for part in r.iter_content(262144):
                body += part
                if len(body) > limit:
                    r.close()
                    raise LinkError('A file is larger than 25 MB.', False)
                if time.time() - t0 > 180:
                    r.close()
                    raise LinkError(f'{self.label} answered too slowly.')
            r.close()
        except LinkError:
            raise
        except Exception as e:
            raise LinkError(f'{self.label} did not answer. We try again later.') from e
        if r.status_code not in ok:
            raise LinkError(self.explain(r.status_code, body), r.status_code == 429 or r.status_code >= 500)
        return body, r

    def explain(self, code, body):
        """What went wrong, in our words. Only the short error code of the other system is added, never its text: it can hold keys."""
        hint = ''
        try:
            d = json.loads(body[:20000])
            e = d.get('error') if isinstance(d, dict) else None
            c = e.get('code') if isinstance(e, dict) else e if isinstance(e, str) else d.get('errorCode') or d.get('code') if isinstance(d, dict) else d[0].get('errorCode') if isinstance(d, list) and d else None
            if isinstance(c, (str, int)) and re.fullmatch(r'[A-Za-z0-9_.-]{2,60}', str(c)):
                hint = f' ({c})'
        except (ValueError, AttributeError, TypeError, IndexError, KeyError):
            pass
        return f'{self.label} {SAY.get(code, "has a problem now" if code >= 500 else "answered with an error")}, HTTP {code}{hint}.'

    def js(self, method, url, body=None, headers=None, form=None, auth=True, **kw):
        h = {'Accept': 'application/json', **({'Authorization': f'Bearer {self.token()}'} if auth else {}), **(headers or {})}
        data = None
        if form is not None:
            data, h['Content-Type'] = urlencode(form).encode(), 'application/x-www-form-urlencoded'
        elif body is not None:
            data, h['Content-Type'] = json.dumps(body).encode(), 'application/json'
        raw, _r = self.raw(method, url, h, data, limit=40_000_000, **kw)
        if not raw.strip():
            return {}
        try:
            return json.loads(raw.decode('utf-8-sig'))
        except ValueError as e:
            raise LinkError(f'{self.label} gave an answer we could not read.') from e

    def bearer(self):
        return {'Authorization': f'Bearer {self.token()}'}

    def token(self):
        if self._tok is None:
            self._tok = self.login()
        return self._tok

    def take(self, url, form):
        try:
            d = self.js('POST', url, form=form, auth=False)
        except LinkError as e:
            raise LinkError(f'Sign-in was refused. {e}', e.retry) from e
        if not isinstance(d, dict) or not d.get('access_token'):
            raise LinkError(f'{self.label} did not give access.', False)
        return d


def multipart(parts):
    """[(name, file name or None, type or None, bytes)] -> (body, content type)"""
    edge = f'safetrack{int(time.time() * 1000)}x7Qm'
    out = b''
    for name, fn, mime, raw in parts:
        fn = re.sub(r'["\r\n]', '', fn) if fn else None
        out += f'--{edge}\r\nContent-Disposition: form-data; name="{name}"{f"; filename=" + chr(34) + fn + chr(34) if fn else ""}\r\n{f"Content-Type: {mime}" + chr(13) + chr(10) if mime else ""}\r\n'.encode() + raw + b'\r\n'
    return out + f'--{edge}--\r\n'.encode(), f'multipart/form-data; boundary={edge}'


def jwt_rs256(claims, key, kid=None):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    b64 = (lambda b: base64.urlsafe_b64encode(b).rstrip(b'='))
    head = b64(json.dumps({'alg': 'RS256', 'typ': 'JWT', **({'kid': kid} if kid else {})}).encode()) + b'.' + b64(json.dumps(claims).encode())
    try:
        k = serialization.load_pem_private_key(key.encode(), None)
        sig = k.sign(head, padding.PKCS1v15(), hashes.SHA256())
    except Exception as e:
        raise LinkError('The private key could not be used. Copy it again, with all lines.', False) from e
    return (head + b'.' + b64(sig)).decode()


# ------------------------------------------------------------------ Microsoft
class Graph(Base):
    G = 'https://graph.microsoft.com/v1.0'

    def login(self):
        return self.take(f'https://login.microsoftonline.com/{quote(self.conf["tenant"], safe="")}/oauth2/v2.0/token',
                         {'grant_type': 'client_credentials', 'client_id': self.conf['client'], 'client_secret': self.sec['secret'], 'scope': 'https://graph.microsoft.com/.default'})['access_token']

    def pages(self, url, most=MAX_LIST):
        out = []
        while url and len(out) < most:
            d = self.js('GET', url)
            out += d.get('value') or []
            url = d.get('@odata.nextLink')
        return out

    _drive = None

    def drive(self):
        if self._drive:
            return self._drive
        if self.p == 'onedrive':
            d = self.js('GET', f'{self.G}/users/{quote(self.conf["user"])}/drive?$select=id,name')
        else:
            u = urlparse(self.conf['site'])
            s = self.js('GET', f'{self.G}/sites/{u.hostname}:{quote(u.path) or "/"}?$select=id,displayName')
            if self.conf.get('library'):
                want = self.conf['library'].strip().lower()
                all_ = self.pages(f'{self.G}/sites/{s["id"]}/drives?$select=id,name')
                d = next((x for x in all_ if str(x.get('name')).lower() == want), None)
                if not d:
                    raise LinkError(f'There is no library with this name. The site has: {", ".join(str(x.get("name")) for x in all_[:8]) or "none"}.', False)
            else:
                d = self.js('GET', f'{self.G}/sites/{s["id"]}/drive?$select=id,name')
        self._drive = f'{self.G}/drives/{quote(d["id"])}'
        self.where = d.get('name') or 'Documents'
        return self._drive

    def at(self, path=''):
        """.../root or .../root:/folder/file:"""
        full = '/'.join(x for x in (self.conf.get('folder'), path) if x)
        return f'{self.drive()}/root:/{quote(full)}:' if full else f'{self.drive()}/root'

    def test(self):
        n = self.js('GET', f'{self.at()}/children?$top=200&$select=id,name,file,folder').get('value') or []
        return f'{self.where}{"/" + self.conf["folder"] if self.conf.get("folder") else ""}: {len(n)}{"+" if len(n) >= 200 else ""} files and folders'

    def files(self):
        out, todo, seen = [], [f'{self.at()}/children'], 0
        while todo and seen < 400 and len(out) < MAX_LIST:
            seen += 1
            for x in self.pages(todo.pop(0) + '?$top=200&$select=id,name,size,file,folder,cTag'):
                if x.get('folder') is not None:
                    todo.append(f'{self.drive()}/items/{quote(x["id"])}/children')
                elif x.get('file') is not None:
                    out.append({'id': x['id'], 'name': x['name'], 'rev': str(x.get('cTag') or x.get('size')), 'size': int(x.get('size') or 0)})
        return out

    def read(self, f):
        return self.raw('GET', f'{self.drive()}/items/{quote(f["id"])}/content', self.bearer(), follow=True)[0]

    def put(self, name, raw, mime):
        b, _r = self.raw('PUT', f'{self.at(name)}/content?@microsoft.graph.conflictBehavior=rename', {**self.bearer(), 'Content-Type': mime}, raw, timeout=120)
        return json.loads(b)['id']


class Outlook(Graph):
    def box(self):
        u = f'{self.G}/users/{quote(self.conf["user"])}/mailFolders'
        for part in self.conf['folder'].split('/'):
            rows = self.pages(f'{u}?$top=100&$select=id,displayName')
            hit = next((x for x in rows if str(x.get('displayName')).lower() == part.lower()), None)
            if not hit and u.endswith('/mailFolders'):        # most people make the folder under the Inbox
                rows = self.pages(f'{u}/inbox/childFolders?$top=100&$select=id,displayName')
                hit = next((x for x in rows if str(x.get('displayName')).lower() == part.lower()), None)
            if not hit:
                raise LinkError(f'There is no mail folder "{part}" in this mailbox.', False)
            u = f'{self.G}/users/{quote(self.conf["user"])}/mailFolders/{quote(hit["id"])}/childFolders'
        return u[:-len('/childFolders')]

    def test(self):
        d = self.js('GET', f'{self.box()}?$select=displayName,totalItemCount')
        return f'{d.get("displayName")}: {d.get("totalItemCount") or 0} e-mails'

    def mails(self, since):
        out = []
        q = f'?$top=50&$select=id,subject,from,receivedDateTime,hasAttachments&$filter=receivedDateTime%20ge%20{since:%Y-%m-%dT%H:%M:%SZ}'
        for m in self.pages(f'{self.box()}/messages{q}', 300):
            if not m.get('hasAttachments'):
                continue
            base = f'{self.G}/users/{quote(self.conf["user"])}/messages/{quote(m["id"])}/attachments'
            for a in self.pages(f'{base}?$select=id,name,size,isInline', 60):
                if not a.get('isInline') and str(a.get('@odata.type') or '').endswith('fileAttachment'):
                    out.append({'id': f'{m["id"]}|{a["name"]}|{a.get("size")}', 'name': a['name'], 'rev': '1', 'size': int(a.get('size') or 0), 'subject': str(m.get('subject') or '')[:200],
                                'from': str(((m.get('from') or {}).get('emailAddress') or {}).get('address') or '')[:200], 'get': f'{base}/{quote(a["id"])}/$value'})
        return out

    def read(self, f):
        return self.raw('GET', f['get'], self.bearer())[0]


class Gmail(Base):
    """IMAP, opened read only: nothing is marked as read, moved or deleted."""
    imap = None                                                # the tests put their own here

    def open(self):
        import imaplib
        self.check('https://imap.gmail.com/')
        try:
            c = (self.imap or imaplib.IMAP4_SSL)('imap.gmail.com', 993, timeout=30)
        except Exception as e:
            raise LinkError('Gmail did not answer. We try again later.') from e
        try:
            c.login(self.conf['user'], self.sec['secret'])
        except Exception as e:
            self.shut(c)
            raise LinkError('Gmail refused the sign-in. Check the address and make a new app password.', False) from e
        label = self.conf['folder'].replace('\\', '').replace('"', '')
        try:
            ok, n = c.select('"' + _utf7(label) + '"', readonly=True)
        except Exception:
            ok, n = 'NO', [b'']
        if ok != 'OK':
            self.shut(c)
            raise LinkError(f'There is no label "{label}" in this mailbox.', False)
        return c, int(n[0] or 0)

    @staticmethod
    def shut(c):
        try:
            c.logout()
        except Exception:
            pass

    def test(self):
        c, n = self.open()
        self.shut(c)
        return f'{self.conf["folder"]}: {n} e-mails'

    def mails(self, since):
        import email
        from email.header import decode_header, make_header
        c, _n = self.open()
        say = (lambda v: str(make_header(decode_header(v or '')))[:200])
        out, held = [], 0
        try:
            _ok, d = c.uid('search', None, f'(SINCE {since.day}-{("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")[since.month - 1]}-{since.year})')
            for uid in (d[0] or b'').split()[-200:]:
                _ok, s = c.uid('fetch', uid, '(RFC822.SIZE)')
                size = int((re.search(rb'RFC822\.SIZE (\d+)', s[0] if isinstance(s[0], bytes) else s[0][0]) or [0, 0])[1]) if s and s[0] else 0
                if not 0 < size < 40 * 1024 * 1024 or held + size > 150 * 1024 * 1024:
                    continue
                _ok, b = c.uid('fetch', uid, '(BODY.PEEK[])')
                raw = next((x[1] for x in b if isinstance(x, tuple)), None)
                if not raw:
                    continue
                m = email.message_from_bytes(raw)
                for a in m.walk():
                    if a.get_content_disposition() != 'attachment' or not a.get_filename():
                        continue
                    try:
                        name = say(a.get_filename())
                        who, what = say(m.get('From')), say(m.get('Subject'))
                    except Exception:
                        name, who, what = str(a.get_filename())[:200], '', ''
                    x = a.get_payload(decode=True) or b''
                    held += len(x)
                    out.append({'id': f'{(m.get("Message-ID") or uid.decode()).strip()}|{name}|{len(x)}', 'name': name, 'rev': '1', 'size': len(x), 'from': who, 'subject': what, 'raw': x})
        except LinkError:
            raise
        except Exception as e:
            raise LinkError('Gmail stopped answering. We try again later.') from e
        finally:
            self.shut(c)
        return out

    def read(self, f):
        return f['raw']


def _utf7(s):
    """IMAP folder names use their own form of UTF-7."""
    out, buf = '', ''

    def flush():
        nonlocal out, buf
        if buf:
            out += '&' + base64.b64encode(buf.encode('utf-16-be')).decode().rstrip('=').replace('/', ',') + '-'
            buf = ''
    for ch in s:
        if 0x20 <= ord(ch) <= 0x7e:
            flush()
            out += '&-' if ch == '&' else ch
        else:
            buf += ch
    flush()
    return out


# ------------------------------------------------------------------ Google
class GDrive(Base):
    D = 'https://www.googleapis.com/drive/v3/files'
    ALL = 'supportsAllDrives=true&includeItemsFromAllDrives=true'
    DOCS = {'application/vnd.google-apps.document': '.docx', 'application/vnd.google-apps.spreadsheet': '.xlsx', 'application/vnd.google-apps.presentation': '.pptx'}

    def login(self):
        k, now = json.loads(self.sec['secret']), int(time.time())
        a = jwt_rs256({'iss': k['client_email'], 'scope': 'https://www.googleapis.com/auth/drive', 'aud': 'https://oauth2.googleapis.com/token', 'iat': now - 30, 'exp': now + 3000}, k['private_key'], k.get('private_key_id'))
        return self.take('https://oauth2.googleapis.com/token', {'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer', 'assertion': a})['access_token']

    def test(self):
        d = self.js('GET', f'{self.D}/{self.conf["folder"]}?supportsAllDrives=true&fields=name,mimeType,driveId')
        if d.get('mimeType') != 'application/vnd.google-apps.folder':
            raise LinkError('This is not the address of a folder.', False)
        if self.conf.get('way') in ('out', 'both') and not d.get('driveId'):
            raise LinkError('This folder is in a personal drive. To send documents there, use a folder in a shared drive. Reading works: choose "From Google Drive to SafeTrack".', False)
        return f'Folder {d.get("name")}'

    def files(self):
        out, todo, seen = [], [self.conf['folder']], set()
        while todo and len(seen) < 400 and len(out) < MAX_LIST:
            at, nxt = todo.pop(0), ''
            if at in seen:
                continue
            seen.add(at)
            while True:
                d = self.js('GET', f'{self.D}?{self.ALL}&pageSize=500&fields=nextPageToken,files(id,name,mimeType,size,md5Checksum,modifiedTime)&q=' + quote(f"'{at}' in parents and trashed=false") + (f'&pageToken={quote(nxt)}' if nxt else ''))
                for x in d.get('files') or []:
                    t = x.get('mimeType')
                    if t == 'application/vnd.google-apps.folder':
                        todo.append(x['id'])
                    elif t in self.DOCS:
                        out.append({'id': x['id'], 'name': x['name'] + self.DOCS[t], 'rev': str(x.get('modifiedTime')), 'size': 0, 'export': TYPES[self.DOCS[t]]})
                    elif not str(t).startswith('application/vnd.google-apps'):
                        out.append({'id': x['id'], 'name': x['name'], 'rev': str(x.get('md5Checksum') or x.get('modifiedTime')), 'size': int(x.get('size') or 0)})
                nxt = d.get('nextPageToken')
                if not nxt or len(out) >= MAX_LIST:
                    break
        return out

    def read(self, f):
        u = f'{self.D}/{quote(f["id"])}' + (f'/export?mimeType={quote(f["export"], safe="")}' if f.get('export') else '?alt=media&supportsAllDrives=true')
        return self.raw('GET', u, self.bearer())[0]

    def put(self, name, raw, mime):
        edge = f'safetrack{int(time.time() * 1000)}'
        body = (f'--{edge}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n' + json.dumps({'name': name, 'parents': [self.conf['folder']]}) + f'\r\n--{edge}\r\nContent-Type: {mime}\r\n\r\n').encode() + raw + f'\r\n--{edge}--\r\n'.encode()
        b, _r = self.raw('POST', 'https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&supportsAllDrives=true&fields=id', {**self.bearer(), 'Content-Type': f'multipart/related; boundary={edge}'}, body, timeout=120)
        return json.loads(b)['id']


# ------------------------------------------------------------------ Dropbox
class Dropbox(Base):
    A, C = 'https://api.dropboxapi.com', 'https://content.dropboxapi.com/2/files'

    def login(self):
        who = {'client_id': self.conf['client'], 'client_secret': self.sec.get('app_secret') or ''}
        if self.sec.get('code'):                               # the one-time code becomes a lasting key
            d = self.take(f'{self.A}/oauth2/token', {'grant_type': 'authorization_code', 'code': self.sec['code'], **who})
            if not d.get('refresh_token'):
                raise LinkError('Dropbox gave no lasting access. Press "Get the code" here and use the new code.', False)
            self.new_secret = {'app_secret': who['client_secret'], 'refresh': d['refresh_token']}
            self.sec = self.new_secret
            return d['access_token']
        if not self.sec.get('refresh'):
            raise LinkError('Press "Get the code" and paste it here.', False)
        return self.take(f'{self.A}/oauth2/token', {'grant_type': 'refresh_token', 'refresh_token': self.sec['refresh'], **who})['access_token']

    def folder(self):
        return '/' + self.conf['folder'] if self.conf.get('folder') else ''

    def test(self):
        d = self.js('POST', f'{self.A}/2/files/list_folder', {'path': self.folder(), 'limit': 200}, ok=(200,))
        return f'Folder {self.folder() or "(top)"}: {len(d.get("entries") or [])}{"+" if d.get("has_more") else ""} files and folders'

    def files(self):
        d, out = self.js('POST', f'{self.A}/2/files/list_folder', {'path': self.folder(), 'recursive': True, 'limit': 1000}), []
        while True:
            out += [{'id': x['id'], 'name': x['name'], 'rev': str(x.get('content_hash') or x.get('rev')), 'size': int(x.get('size') or 0)} for x in d.get('entries') or [] if x.get('.tag') == 'file' and x.get('is_downloadable', True)]
            if not d.get('has_more') or len(out) >= MAX_LIST:
                return out
            d = self.js('POST', f'{self.A}/2/files/list_folder/continue', {'cursor': d['cursor']})

    def read(self, f):
        return self.raw('POST', f'{self.C}/download', {**self.bearer(), 'Dropbox-API-Arg': json.dumps({'path': f['id']})})[0]

    def put(self, name, raw, mime):
        b, _r = self.raw('POST', f'{self.C}/upload', {**self.bearer(), 'Content-Type': 'application/octet-stream', 'Dropbox-API-Arg': json.dumps({'path': f'{self.folder()}/{name}', 'mode': 'add', 'autorename': True, 'mute': True})}, raw, timeout=120)
        return json.loads(b)['id']


# ------------------------------------------------------------------ signatures
class DocuSign(Base):
    def auth_host(self):
        return 'account-d.docusign.com' if self.conf.get('demo') == 'yes' else 'account.docusign.com'

    def consent_url(self):
        return f'https://{self.auth_host()}/oauth/auth?' + urlencode({'response_type': 'code', 'scope': 'signature impersonation', 'client_id': self.conf['client'], 'redirect_uri': 'https://www.safetrackproglobal.com/'})

    def login(self):
        now = int(time.time())
        a = jwt_rs256({'iss': self.conf['client'], 'sub': self.conf['user'], 'aud': self.auth_host(), 'iat': now - 30, 'exp': now + 3000, 'scope': 'signature impersonation'}, self.sec['secret'])
        try:
            return self.take(f'https://{self.auth_host()}/oauth/token', {'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer', 'assertion': a})['access_token']
        except LinkError as e:
            if 'consent_required' in str(e):
                raise LinkError('DocuSign waits for your permission. Press "Give permission", sign in, then test again.', False) from e
            raise

    _root = None

    def root(self):
        if not self._root:
            rows = self.js('GET', f'https://{self.auth_host()}/oauth/userinfo').get('accounts') or []
            a = next((x for x in rows if x.get('is_default') in (True, 'true')), rows[0] if rows else None)
            if not a:
                raise LinkError('This DocuSign user has no account.', False)
            self.name = a.get('account_name') or 'account'
            self._root = f'{a["base_uri"]}/restapi/v2.1/accounts/{quote(a["account_id"])}'
        return self._root

    def test(self):
        self.js('GET', f'{self.root()}/envelopes?count=1&from_date={(datetime.utcnow() - timedelta(days=1)):%Y-%m-%d}')
        return f'Account {self.name}'

    def send(self, title, name, raw, signers, message=''):
        ext = name.rsplit('.', 1)[-1].lower()
        d = self.js('POST', f'{self.root()}/envelopes', {'emailSubject': f'Please sign: {title}'[:100], 'emailBlurb': message[:2000], 'status': 'sent', 'documents': [{'documentBase64': base64.b64encode(raw).decode(), 'name': name, 'fileExtension': ext, 'documentId': '1'}],
                                                         'recipients': {'signers': [{'email': s['email'], 'name': s['name'], 'recipientId': str(i), 'routingOrder': str(i)} for i, s in enumerate(signers, 1)]}}, timeout=90)
        return d['envelopeId']

    def state(self, i):
        s = str(self.js('GET', f'{self.root()}/envelopes/{quote(i)}').get('status') or '').lower()
        return {'completed': 'signed', 'declined': 'declined', 'voided': 'cancelled'}.get(s, 'waiting')

    def signed(self, i):
        return self.raw('GET', f'{self.root()}/envelopes/{quote(i)}/documents/combined?certificate=true', self.bearer())[0]

    def cancel(self, i):
        self.js('PUT', f'{self.root()}/envelopes/{quote(i)}', {'status': 'voided', 'voidedReason': 'Cancelled in SafeTrack'})


class AdobeSign(Base):
    def login(self):
        return self.sec['secret']

    _root = None

    def root(self):
        if not self._root:
            self._root = str(self.js('GET', 'https://api.adobesign.com/api/rest/v6/baseUris').get('apiAccessPoint') or '').rstrip('/') + '/api/rest/v6'
        return self._root

    def test(self):
        self.js('GET', f'{self.root()}/agreements?pageSize=1')
        return 'The key works'

    def send(self, title, name, raw, signers, message=''):
        mime = TYPES.get('.' + name.rsplit('.', 1)[-1].lower(), 'application/octet-stream')
        body, ct = multipart([('File-Name', None, None, name.encode()), ('File', name, mime, raw)])
        b, _r = self.raw('POST', f'{self.root()}/transientDocuments', {**self.bearer(), 'Content-Type': ct}, body, timeout=120)
        d = self.js('POST', f'{self.root()}/agreements', {'fileInfos': [{'transientDocumentId': json.loads(b)['transientDocumentId']}], 'name': title[:200], 'message': message[:2000], 'signatureType': 'ESIGN', 'state': 'IN_PROCESS',
                                                           'participantSetsInfo': [{'memberInfos': [{'email': s['email'], 'name': s['name']}], 'order': i, 'role': 'SIGNER'} for i, s in enumerate(signers, 1)]}, timeout=90)
        return d['id']

    def state(self, i):
        s = str(self.js('GET', f'{self.root()}/agreements/{quote(i)}').get('status') or '').upper()
        return 'signed' if s in ('SIGNED', 'APPROVED', 'COMPLETED') else 'cancelled' if s in ('CANCELLED', 'EXPIRED', 'ABORTED') else 'declined' if s == 'DECLINED' else 'waiting'

    def signed(self, i):
        return self.raw('GET', f'{self.root()}/agreements/{quote(i)}/combinedDocument?attachAuditReport=true', {**self.bearer(), 'Accept': 'application/pdf'})[0]

    def cancel(self, i):
        self.js('PUT', f'{self.root()}/agreements/{quote(i)}/state', {'state': 'CANCELLED', 'agreementCancellationInfo': {'comment': 'Cancelled in SafeTrack', 'notifyOthers': True}})


# ------------------------------------------------------------------ customer systems
class Salesforce(Base):
    V = '/services/data/v60.0'

    def login(self):
        return self.take(f'{self.conf["site"]}/services/oauth2/token', {'grant_type': 'client_credentials', 'client_id': self.conf['client'], 'client_secret': self.sec['secret']})['access_token']

    def test(self):
        self.js('GET', f'{self.conf["site"]}{self.V}/sobjects/ContentVersion')
        return f'{urlparse(self.conf["site"]).hostname} accepts files'

    def put(self, name, raw, mime, record=None):
        if record and not re.fullmatch(r'[A-Za-z0-9]{15}(?:[A-Za-z0-9]{3})?', record):
            raise LinkError('A Salesforce record ID has 15 or 18 letters and digits. It is in the address of the record.', False)
        return self.js('POST', f'{self.conf["site"]}{self.V}/sobjects/ContentVersion', {'Title': name.rsplit('.', 1)[0][:255], 'PathOnClient': name, 'VersionData': base64.b64encode(raw).decode(), **({'FirstPublishLocationId': record} if record else {})}, timeout=120)['id']

    def attach(self, record, name, raw, mime):
        return self.put(name, raw, mime, record)


class HubSpot(Base):
    H, TO = 'https://api.hubapi.com', {'contact': ('contacts', 202), 'company': ('companies', 190), 'deal': ('deals', 214)}

    def login(self):
        return self.sec['secret']

    def test(self):
        self.js('GET', f'{self.H}/files/v3/files/search?limit=1')
        return 'The key works'

    def put(self, name, raw, mime):
        body, ct = multipart([('file', name, mime, raw), ('fileName', None, None, name.encode()), ('folderPath', None, None, b'/SafeTrack'), ('options', None, None, json.dumps({'access': 'PRIVATE', 'overwrite': False}).encode())])
        b, _r = self.raw('POST', f'{self.H}/files/v3/files', {**self.bearer(), 'Content-Type': ct}, body, timeout=120)
        return str(json.loads(b)['id'])

    def attach(self, record, name, raw, mime):
        m = re.fullmatch(r'(contact|company|deal):(\d{1,20})', record or '')
        if not m:
            raise LinkError('Choose contact, company or deal, and type the number of the record. It is in the address of the record.', False)
        fid = self.put(name, raw, mime)
        self.js('POST', f'{self.H}/crm/v3/objects/notes', {'properties': {'hs_timestamp': f'{datetime.utcnow():%Y-%m-%dT%H:%M:%SZ}', 'hs_note_body': f'Document from SafeTrack: {name}', 'hs_attachment_ids': fid},
                                                           'associations': [{'to': {'id': m[2]}, 'types': [{'associationCategory': 'HUBSPOT_DEFINED', 'associationTypeId': self.TO[m[1]][1]}]}]})
        return fid


CLASS = {'sharepoint': Graph, 'onedrive': Graph, 'outlook': Outlook, 'gmail': Gmail, 'google_drive': GDrive, 'dropbox': Dropbox, 'docusign': DocuSign, 'adobe_sign': AdobeSign, 'salesforce': Salesforce, 'hubspot': HubSpot}


def make(provider, conf, sec, http, check):
    return CLASS[provider](provider, conf, sec, http, check)


def dropbox_code_url(client):
    return 'https://www.dropbox.com/oauth2/authorize?' + urlencode({'client_id': client, 'response_type': 'code', 'token_access_type': 'offline'})


# ------------------------------------------------------------------ tables for Power BI, Tableau and Excel (OData 4.0, read only)
EDM = {'n': 'Edm.Int64', 's': 'Edm.String', 'd': 'Edm.Date', 't': 'Edm.DateTimeOffset'}


def odata_metadata(tables):
    sets, types = [], []
    for name, cols in tables.items():
        props = ''.join(f'<Property Name="{c}" Type="{EDM[t]}"{" Nullable=" + chr(34) + "false" + chr(34) if c == "id" else ""}/>' for c, t in cols)
        types.append(f'<EntityType Name="{name}Row"><Key><PropertyRef Name="id"/></Key>{props}</EntityType>')
        sets.append(f'<EntitySet Name="{name}" EntityType="SafeTrack.{name}Row"/>')
    return ('<?xml version="1.0" encoding="utf-8"?><edmx:Edmx Version="4.0" xmlns:edmx="http://docs.oasis-open.org/odata/ns/edmx"><edmx:DataServices><Schema Namespace="SafeTrack" xmlns="http://docs.oasis-open.org/odata/ns/edm">'
            + ''.join(types) + f'<EntityContainer Name="Data">{"".join(sets)}</EntityContainer></Schema></edmx:DataServices></edmx:Edmx>')
