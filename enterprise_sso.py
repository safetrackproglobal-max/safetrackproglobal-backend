"""Company single sign-on (SAML 2.0 and OpenID Connect) and SCIM 2.0 helpers (2026-12-25).

No Flask or database here: app.py stores the settings and calls these functions. Network calls take an `http`
argument so tests can pass a fake.

SAML: SP-initiated HTTP-Redirect AuthnRequest; the Response comes back with HTTP-POST to the ACS. The XML signature
is checked with signxml against the certificate the company admin saved (never a certificate inside the message),
and every value is read ONLY from the element the signature covers (protection against signature wrapping).
Encrypted assertions are not supported (the admin turns encryption off at the IdP). Checks: status, destination,
issuer, audience, time window (3 min skew), bearer subject confirmation (recipient, expiry, InResponseTo).

OIDC: authorization-code flow with PKCE against the issuer's discovery document; id_token checked against the
issuer's JWKS (signature, issuer, audience, expiry, nonce). Discovery, JWKS and token URLs must be public https
hosts (SSRF guard).
"""
import base64
import hashlib
import ipaddress
import re
import secrets
import socket
import zlib
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlparse

import requests
from lxml import etree

NS = {'samlp': 'urn:oasis:names:tc:SAML:2.0:protocol', 'saml': 'urn:oasis:names:tc:SAML:2.0:assertion',
      'md': 'urn:oasis:names:tc:SAML:2.0:metadata', 'ds': 'http://www.w3.org/2000/09/xmldsig#'}
SKEW = timedelta(minutes=3)
EMAIL_ATTRS = ('http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress', 'email', 'mail', 'Email',
               'urn:oid:0.9.2342.19200300.100.1.3', 'http://schemas.xmlsoap.org/ws/2005/05/identity/claims/upn')
NAME_ATTRS = ('http://schemas.microsoft.com/identity/claims/displayname', 'displayName', 'name', 'cn',
              'http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name', 'urn:oid:2.16.840.1.113730.3.1.241')
GIVEN_ATTRS = ('http://schemas.xmlsoap.org/ws/2005/05/identity/claims/givenname', 'givenName', 'firstName', 'urn:oid:2.5.4.42')
SUR_ATTRS = ('http://schemas.xmlsoap.org/ws/2005/05/identity/claims/surname', 'sn', 'surname', 'lastName', 'urn:oid:2.5.4.4')
DEPT_ATTRS = ('department', 'http://schemas.xmlsoap.org/ws/2005/05/identity/claims/department', 'urn:oid:2.5.4.11')
EMAIL_RE = re.compile(r'^[^@\s]{1,64}@([A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,63}$')


class SSOError(Exception):
    def __init__(self, code, detail=''):
        super().__init__(f'{code}: {detail}')
        self.code = code
        self.detail = detail


# ── shared ─────────────────────────────────────────────────────────────────────────────────────────────────────

def _parser():
    return etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False, remove_comments=True, load_dtd=False)


def parse_xml(raw):
    if isinstance(raw, str):
        raw = raw.encode('utf-8')
    if len(raw) > 2_000_000:
        raise SSOError('too_large', 'XML over 2 MB')
    if b'<!DOCTYPE' in raw[:4096] or b'<!ENTITY' in raw:
        raise SSOError('bad_xml', 'DTD / entities are not allowed')
    try:
        return etree.fromstring(raw, parser=_parser())
    except etree.XMLSyntaxError as e:
        raise SSOError('bad_xml', str(e)[:200])


def normalize_domain(d):
    d = str(d or '').strip().lower().lstrip('@').rstrip('.')
    if d.startswith('http'):
        d = urlparse(d).hostname or ''
    if not re.fullmatch(r'([a-z0-9-]{1,63}\.)+[a-z]{2,63}', d):
        return None
    return d


PUBLIC_MAIL = {'gmail.com', 'googlemail.com', 'outlook.com', 'hotmail.com', 'live.com', 'yahoo.com', 'icloud.com',
               'me.com', 'aol.com', 'proton.me', 'protonmail.com', 'gmx.com', 'mail.com', 'yandex.com', 'zoho.com'}


def email_domain(email):
    email = str(email or '').strip().lower()
    if not EMAIL_RE.match(email):
        return None
    return email.rsplit('@', 1)[1]


def verify_token_value(company_id, salt):
    return 'safetrack-verify=' + hashlib.sha256(f'{salt}:{company_id}'.encode()).hexdigest()[:32]


def dns_txt(name, http=requests):
    """TXT records over DNS-over-HTTPS (Google, then Cloudflare)."""
    out = []
    for url, hdr in (('https://dns.google/resolve', {}), ('https://cloudflare-dns.com/dns-query', {'accept': 'application/dns-json'})):
        try:
            r = http.get(url, params={'name': name, 'type': 'TXT'}, headers=hdr, timeout=8)
            if r.status_code != 200:
                continue
            for a in (r.json().get('Answer') or []):
                if a.get('type') == 16:
                    out.append(str(a.get('data') or '').replace('" "', '').strip('"'))
            return out
        except Exception:
            continue
    raise SSOError('dns_unavailable', 'DNS lookup failed')


def domain_verified(domain, expected, http=requests):
    recs = dns_txt(f'_safetrack-verify.{domain}', http) + dns_txt(domain, http)
    return any(expected == r.strip() for r in recs)


def public_https_url(url, resolve=socket.getaddrinfo):
    """Only https URLs on public hosts (no localhost, private, link-local or metadata addresses)."""
    p = urlparse(str(url or ''))
    if p.scheme != 'https' or not p.hostname or p.username or p.password:
        raise SSOError('bad_url', 'Use an https:// address.')
    try:
        infos = resolve(p.hostname, p.port or 443, proto=socket.IPPROTO_TCP)
    except Exception:
        raise SSOError('bad_url', 'The host name could not be found.')
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise SSOError('bad_url', 'The address is not a public internet host.')
    return url


def _get_json(url, http, resolve):
    public_https_url(url, resolve)
    r = http.get(url, timeout=10, allow_redirects=False)
    if r.status_code != 200:
        raise SSOError('idp_unreachable', f'{url} returned {r.status_code}')
    if len(r.content) > 500_000:
        raise SSOError('too_large', url)
    return r.json()


# ── SAML ───────────────────────────────────────────────────────────────────────────────────────────────────────

def clean_cert(pem_or_b64):
    s = re.sub(r'-----(BEGIN|END) CERTIFICATE-----', '', str(pem_or_b64 or ''))
    s = re.sub(r'\s+', '', s)
    if not s:
        return None
    try:
        from cryptography import x509
        der = base64.b64decode(s, validate=True)
        x509.load_der_x509_certificate(der)
    except Exception:
        raise SSOError('bad_cert', 'The signing certificate could not be read.')
    return '-----BEGIN CERTIFICATE-----\n' + '\n'.join(s[i:i + 64] for i in range(0, len(s), 64)) + '\n-----END CERTIFICATE-----\n'


def cert_info(pem):
    from cryptography import x509
    c = x509.load_pem_x509_certificate(pem.encode())
    try:
        exp = c.not_valid_after_utc
    except AttributeError:
        exp = c.not_valid_after.replace(tzinfo=timezone.utc)
    return {'subject': c.subject.rfc4514_string()[:200], 'expires_at': exp.isoformat(),
            'sha256': hashlib.sha256(c.public_bytes(__import__('cryptography.hazmat.primitives.serialization', fromlist=['Encoding']).Encoding.DER)).hexdigest()}


def parse_idp_metadata(raw):
    """IdP metadata XML -> {entity_id, sso_url, certs[]} (HTTP-Redirect binding, signing certificates)."""
    root = parse_xml(raw)
    ed = root if etree.QName(root).localname == 'EntityDescriptor' else root.find('.//md:EntityDescriptor', NS)
    if ed is None:
        raise SSOError('bad_metadata', 'No EntityDescriptor in the metadata.')
    idp = ed.find('md:IDPSSODescriptor', NS)
    if idp is None:
        raise SSOError('bad_metadata', 'This is not identity provider metadata (no IDPSSODescriptor).')
    sso = None
    for s in idp.findall('md:SingleSignOnService', NS):
        if s.get('Binding') == 'urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect':
            sso = s.get('Location')
            break
    if not sso:
        raise SSOError('bad_metadata', 'The IdP has no HTTP-Redirect sign-on address.')
    certs = []
    for kd in idp.findall('md:KeyDescriptor', NS):
        if kd.get('use') in (None, 'signing'):
            for c in kd.findall('.//ds:X509Certificate', NS):
                pem = clean_cert(c.text)
                if pem and pem not in certs:
                    certs.append(pem)
    if not certs:
        raise SSOError('bad_metadata', 'No signing certificate in the metadata.')
    return {'entity_id': ed.get('entityID'), 'sso_url': sso, 'certs': certs[:3]}


def sp_metadata(entity_id, acs_url):
    return ('<?xml version="1.0"?>\n'
            f'<md:EntityDescriptor xmlns:md="urn:oasis:names:tc:SAML:2.0:metadata" entityID="{_x(entity_id)}">'
            '<md:SPSSODescriptor AuthnRequestsSigned="false" WantAssertionsSigned="true" '
            'protocolSupportEnumeration="urn:oasis:names:tc:SAML:2.0:protocol">'
            '<md:NameIDFormat>urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress</md:NameIDFormat>'
            f'<md:AssertionConsumerService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST" Location="{_x(acs_url)}" index="0" isDefault="true"/>'
            '</md:SPSSODescriptor></md:EntityDescriptor>\n')


def _x(s):
    return str(s).replace('&', '&amp;').replace('"', '&quot;').replace('<', '&lt;').replace('>', '&gt;')


def new_request_id():
    return '_' + secrets.token_hex(20)


def authn_request_url(sso_url, sp_entity_id, acs_url, request_id, relay_state, now=None, login_hint=None):
    now = now or datetime.now(timezone.utc)
    xml = ('<samlp:AuthnRequest xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol" '
           'xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion" '
           f'ID="{request_id}" Version="2.0" IssueInstant="{now.strftime("%Y-%m-%dT%H:%M:%SZ")}" '
           f'Destination="{_x(sso_url)}" AssertionConsumerServiceURL="{_x(acs_url)}" '
           'ProtocolBinding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST">'
           f'<saml:Issuer>{_x(sp_entity_id)}</saml:Issuer>'
           '<samlp:NameIDPolicy Format="urn:oasis:names:tc:SAML:1.1:nameid-format:unspecified" AllowCreate="true"/>'
           '</samlp:AuthnRequest>')
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    deflated = c.compress(xml.encode()) + c.flush()
    q = {'SAMLRequest': base64.b64encode(deflated).decode(), 'RelayState': relay_state}
    sep = '&' if '?' in sso_url else '?'
    url = f'{sso_url}{sep}{urlencode(q)}'
    if login_hint:
        url += '&' + urlencode({'login_hint': login_hint})
    return url


def _ts(s):
    if not s:
        return None
    s = s.strip().replace('Z', '+00:00')
    s = re.sub(r'\.(\d{6})\d+', r'.\1', s)
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        raise SSOError('bad_response', f'bad time {s[:40]}')
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _first(attrs, names):
    for n in names:
        v = attrs.get(n)
        if v:
            return v[0]
    return None


def verify_saml_response(saml_response_b64, certs, sp_entity_id, acs_url, idp_entity_id, expected_request_id=None,
                         allow_idp_initiated=False, now=None):
    """-> {subject, email, name, first_name, last_name, department, attributes, assertion_id, session_index}."""
    from signxml import XMLVerifier, InvalidSignature
    try:
        from signxml.verifier import SignatureConfiguration
    except ImportError:          # older signxml
        SignatureConfiguration = None
    now = now or datetime.now(timezone.utc)
    try:
        raw = base64.b64decode(saml_response_b64 or '', validate=False)
    except Exception:
        raise SSOError('bad_response', 'not base64')
    doc = parse_xml(raw)
    if etree.QName(doc).localname != 'Response' or etree.QName(doc).namespace != NS['samlp']:
        raise SSOError('bad_response', 'not a SAML Response')
    if doc.findall('.//saml:EncryptedAssertion', NS):
        raise SSOError('encrypted', 'Encrypted assertions are not supported: turn off assertion encryption at the IdP.')
    assertions = doc.findall('.//saml:Assertion', NS)
    if len(assertions) != 1:
        raise SSOError('bad_response', f'{len(assertions)} assertions')     # wrapping attacks add a second one
    # status (unsigned part, only used to refuse)
    sc = doc.find('samlp:Status/samlp:StatusCode', NS)
    if sc is None or sc.get('Value') != 'urn:oasis:names:tc:SAML:2.0:status:Success':
        raise SSOError('idp_refused', (sc.get('Value') if sc is not None else 'no status')[:120])
    # signature: try each saved certificate; signxml returns only what the signature covers
    signed = None
    last = None
    for pem in certs or []:
        try:
            kw = {'x509_cert': pem}
            if SignatureConfiguration is not None:
                kw['expect_config'] = SignatureConfiguration(require_x509=False, expect_references=1)
            res = XMLVerifier().verify(raw, **kw)
            signed = res.signed_xml
            break
        except (InvalidSignature, Exception) as e:   # wrong cert, bad digest, no signature...
            last = e
            continue
    if signed is None:
        raise SSOError('bad_signature', str(last)[:200] if last else 'no certificate')
    tag = etree.QName(signed)
    if tag.namespace == NS['saml'] and tag.localname == 'Assertion':
        a = signed
        resp_signed = None
    elif tag.namespace == NS['samlp'] and tag.localname == 'Response':
        inner = signed.findall('saml:Assertion', NS)
        if len(inner) != 1 or signed.findall('.//saml:Assertion', NS) != inner:
            raise SSOError('bad_response', 'signed Response must hold exactly one direct Assertion')
        a = inner[0]
        resp_signed = signed
    else:
        raise SSOError('bad_signature', 'signature covers neither the Response nor the Assertion')
    # the signed assertion must be the one in the document (same ID)
    if a.get('ID') != assertions[0].get('ID'):
        raise SSOError('bad_response', 'signed assertion differs from the one in the message')
    # destination (Response element; only trusted when signed, but a mismatch always refuses)
    dest = (resp_signed if resp_signed is not None else doc).get('Destination')
    if dest and dest != acs_url:
        raise SSOError('bad_response', 'Destination is not our sign-in address')
    iss = a.find('saml:Issuer', NS)
    if iss is None or (idp_entity_id and (iss.text or '').strip() != idp_entity_id):
        raise SSOError('bad_issuer', 'assertion issuer does not match the IdP')
    cond = a.find('saml:Conditions', NS)
    if cond is not None:
        nb, na = _ts(cond.get('NotBefore')), _ts(cond.get('NotOnOrAfter'))
        if nb and now + SKEW < nb:
            raise SSOError('expired', 'assertion not valid yet')
        if na and now - SKEW >= na:
            raise SSOError('expired', 'assertion expired')
        auds = [(x.text or '').strip() for x in cond.findall('saml:AudienceRestriction/saml:Audience', NS)]
        if auds and sp_entity_id not in auds:
            raise SSOError('bad_audience', 'assertion is for another service')
        if not auds:
            raise SSOError('bad_audience', 'no audience restriction')
    else:
        raise SSOError('bad_response', 'no Conditions')
    subj = a.find('saml:Subject', NS)
    nid = subj.find('saml:NameID', NS) if subj is not None else None
    if nid is None or not (nid.text or '').strip():
        raise SSOError('bad_response', 'no NameID')
    ok_conf = False
    irt_seen = None
    for scf in subj.findall('saml:SubjectConfirmation', NS):
        if scf.get('Method') != 'urn:oasis:names:tc:SAML:2.0:cm:bearer':
            continue
        d = scf.find('saml:SubjectConfirmationData', NS)
        if d is None:
            continue
        if d.get('Recipient') and d.get('Recipient') != acs_url:
            continue
        na = _ts(d.get('NotOnOrAfter'))
        if not na or now - SKEW >= na:
            continue
        irt_seen = d.get('InResponseTo')
        ok_conf = True
        break
    if not ok_conf:
        raise SSOError('bad_response', 'no valid bearer subject confirmation')
    if expected_request_id:
        if irt_seen != expected_request_id:
            raise SSOError('bad_response', 'reply to another sign-in request')
    elif irt_seen or not allow_idp_initiated:
        raise SSOError('idp_initiated', 'Start the sign-in from SafeTrack (or allow IdP-started sign-in in the settings).')
    attrs = {}
    for at in a.findall('saml:AttributeStatement/saml:Attribute', NS):
        vals = [(v.text or '').strip() for v in at.findall('saml:AttributeValue', NS) if (v.text or '').strip()]
        if vals:
            attrs[at.get('Name')] = vals[:20]
    nameid = nid.text.strip()
    email = _first(attrs, EMAIL_ATTRS) or (nameid if EMAIL_RE.match(nameid) else None)
    first, last = _first(attrs, GIVEN_ATTRS), _first(attrs, SUR_ATTRS)
    name = _first(attrs, NAME_ATTRS) or ' '.join(x for x in (first, last) if x) or None
    an = a.find('saml:AuthnStatement', NS)
    return {'subject': nameid[:255], 'email': (email or '').strip().lower() or None, 'name': (name or '')[:120] or None,
            'first_name': first, 'last_name': last, 'department': _first(attrs, DEPT_ATTRS),
            'attributes': {k: v for k, v in list(attrs.items())[:40]}, 'assertion_id': a.get('ID'),
            'session_index': an.get('SessionIndex') if an is not None else None,
            'expires': (_ts(cond.get('NotOnOrAfter')) or (now + timedelta(minutes=5))).isoformat()}


# ── OIDC ───────────────────────────────────────────────────────────────────────────────────────────────────────

def oidc_discover(issuer, http=requests, resolve=socket.getaddrinfo):
    issuer = str(issuer or '').strip().rstrip('/')
    d = _get_json(issuer + '/.well-known/openid-configuration', http, resolve)
    for k in ('authorization_endpoint', 'token_endpoint', 'jwks_uri', 'issuer'):
        if not d.get(k):
            raise SSOError('bad_discovery', f'{k} missing')
    for k in ('authorization_endpoint', 'token_endpoint', 'jwks_uri'):
        public_https_url(d[k], resolve)
    return {'issuer': d['issuer'], 'authorization_endpoint': d['authorization_endpoint'],
            'token_endpoint': d['token_endpoint'], 'jwks_uri': d['jwks_uri']}


def pkce():
    v = secrets.token_urlsafe(48)
    ch = base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b'=').decode()
    return v, ch


def oidc_authorize_url(disc, client_id, redirect_uri, state, nonce, challenge, login_hint=None):
    q = {'response_type': 'code', 'client_id': client_id, 'redirect_uri': redirect_uri, 'scope': 'openid email profile',
         'state': state, 'nonce': nonce, 'code_challenge': challenge, 'code_challenge_method': 'S256'}
    if login_hint:
        q['login_hint'] = login_hint
    ep = disc['authorization_endpoint']
    return ep + ('&' if '?' in ep else '?') + urlencode(q)


def oidc_exchange(disc, client_id, client_secret, code, redirect_uri, verifier, http=requests, resolve=socket.getaddrinfo):
    public_https_url(disc['token_endpoint'], resolve)
    r = http.post(disc['token_endpoint'], data={'grant_type': 'authorization_code', 'code': code, 'redirect_uri': redirect_uri,
                                                'client_id': client_id, 'client_secret': client_secret, 'code_verifier': verifier},
                  timeout=10, allow_redirects=False, headers={'Accept': 'application/json'})
    if r.status_code != 200:
        raise SSOError('token_failed', f'{r.status_code} {r.text[:200]}')
    j = r.json()
    if not j.get('id_token'):
        raise SSOError('token_failed', 'no id_token')
    return j


def oidc_verify(id_token, disc, client_id, nonce, jwks=None, http=requests, resolve=socket.getaddrinfo, leeway=120):
    import jwt
    if jwks is None:
        jwks = _get_json(disc['jwks_uri'], http, resolve)
    try:
        hdr = jwt.get_unverified_header(id_token)
    except Exception:
        raise SSOError('bad_token', 'unreadable id_token')
    if hdr.get('alg') not in ('RS256', 'RS384', 'RS512', 'ES256', 'ES384', 'PS256'):
        raise SSOError('bad_token', f"algorithm {hdr.get('alg')} not allowed")
    keys = jwks.get('keys') or []
    k = next((x for x in keys if x.get('kid') == hdr.get('kid')), None) if hdr.get('kid') else (keys[0] if len(keys) == 1 else None)
    if not k:
        raise SSOError('bad_token', 'signing key not found')
    try:
        key = jwt.PyJWK(k).key
        claims = jwt.decode(id_token, key=key, algorithms=[hdr['alg']], audience=client_id, issuer=disc['issuer'],
                            leeway=leeway, options={'require': ['exp', 'iat', 'iss', 'aud', 'sub']})
    except jwt.PyJWTError as e:
        raise SSOError('bad_token', str(e)[:200])
    if not nonce or not secrets.compare_digest(str(claims.get('nonce') or ''), str(nonce)):
        raise SSOError('bad_token', 'nonce mismatch')
    email = (claims.get('email') or claims.get('preferred_username') or claims.get('upn') or '').strip().lower()
    return {'subject': str(claims['sub'])[:255], 'email': email if EMAIL_RE.match(email) else None,
            'name': (claims.get('name') or ' '.join(x for x in (claims.get('given_name'), claims.get('family_name')) if x) or '')[:120] or None,
            'first_name': claims.get('given_name'), 'last_name': claims.get('family_name'), 'department': claims.get('department'),
            'attributes': {k: claims[k] for k in ('email_verified', 'tid', 'hd', 'groups') if k in claims}, 'assertion_id': claims.get('jti')}


# ── SCIM 2.0 ───────────────────────────────────────────────────────────────────────────────────────────────────

SCIM_USER = 'urn:ietf:params:scim:schemas:core:2.0:User'
SCIM_ENT = 'urn:ietf:params:scim:schemas:extension:enterprise:2.0:User'
SCIM_LIST = 'urn:ietf:params:scim:api:messages:2.0:ListResponse'
SCIM_ERR = 'urn:ietf:params:scim:api:messages:2.0:Error'
SCIM_PATCH = 'urn:ietf:params:scim:api:messages:2.0:PatchOp'


def scim_error(status, detail, scim_type=None):
    e = {'schemas': [SCIM_ERR], 'status': str(status), 'detail': detail}
    if scim_type:
        e['scimType'] = scim_type
    return e


def scim_filter(f):
    """Supports what Entra ID, Okta and OneLogin send: `userName eq "x"`, `externalId eq "x"`, `emails.value eq "x"`."""
    if not f:
        return None
    m = re.fullmatch(r'\s*(userName|externalId|emails(?:\[type eq "work"\])?\.value|id)\s+eq\s+"((?:[^"\\]|\\.)*)"\s*', str(f))
    if not m:
        raise SSOError('invalidFilter', 'Only "attribute eq value" filters on userName, externalId, emails.value or id.')
    attr = m.group(1)
    return ('emails' if attr.startswith('emails') else attr, m.group(2).replace('\\"', '"'))


def scim_user_in(body):
    """SCIM User resource (create / replace) -> our fields."""
    if not isinstance(body, dict):
        raise SSOError('invalidSyntax', 'JSON object expected')
    user_name = str(body.get('userName') or '').strip()
    emails = body.get('emails') if isinstance(body.get('emails'), list) else []
    prim = next((e.get('value') for e in emails if isinstance(e, dict) and e.get('primary')), None) or \
        next((e.get('value') for e in emails if isinstance(e, dict) and e.get('value')), None)
    email = str(prim or user_name).strip().lower()
    if not EMAIL_RE.match(email):
        raise SSOError('invalidValue', 'userName or a work email must be an email address.')
    nm = body.get('name') if isinstance(body.get('name'), dict) else {}
    name = str(body.get('displayName') or ' '.join(x for x in (nm.get('givenName'), nm.get('familyName')) if x) or email.split('@')[0]).strip()[:120]
    ent = body.get(SCIM_ENT) if isinstance(body.get(SCIM_ENT), dict) else {}
    active = body.get('active', True)
    if isinstance(active, str):
        active = active.strip().lower() != 'false'
    return {'user_name': user_name or email, 'email': email, 'name': name, 'external_id': str(body.get('externalId') or '')[:255] or None,
            'active': bool(active), 'title': str(body.get('title') or '')[:100] or None,
            'department': str(ent.get('department') or '')[:100] or None,
            'employee_number': str(ent.get('employeeNumber') or '')[:50] or None,
            'phone': next((str(p.get('value'))[:20] for p in (body.get('phoneNumbers') or []) if isinstance(p, dict) and p.get('value')), None)}


def scim_patch(ops):
    """PATCH Operations -> dict of changes. Handles Entra ID ('Replace' + path) and Okta ('replace' + value object)."""
    if not isinstance(ops, list):
        raise SSOError('invalidSyntax', 'Operations must be a list')
    out = {}
    for op in ops[:50]:
        if not isinstance(op, dict):
            continue
        kind = str(op.get('op') or '').lower()
        if kind not in ('replace', 'add', 'remove'):
            raise SSOError('invalidSyntax', f'op {kind} not supported')
        path = op.get('path')
        val = op.get('value')
        items = [(path, val)] if path else (list(val.items()) if isinstance(val, dict) else [])
        for p, v in items:
            p = str(p or '')
            if kind == 'remove':
                v = None
            lp = p.lower()
            if lp == 'active':
                out['active'] = (str(v).lower() != 'false') if isinstance(v, str) else bool(v)
            elif lp == 'displayname':
                out['name'] = str(v or '')[:120] or None
            elif lp == 'name.givenname':
                out['given'] = str(v or '')
            elif lp == 'name.familyname':
                out['family'] = str(v or '')
            elif lp == 'name' and isinstance(v, dict):
                out['given'], out['family'] = str(v.get('givenName') or ''), str(v.get('familyName') or '')
            elif lp == 'username':
                out['user_name'] = str(v or '')
            elif lp.startswith('emails'):
                vv = v[0].get('value') if isinstance(v, list) and v and isinstance(v[0], dict) else v
                if vv:
                    out['email'] = str(vv).strip().lower()
            elif lp == 'externalid':
                out['external_id'] = str(v or '')[:255] or None
            elif lp == 'title':
                out['title'] = str(v or '')[:100] or None
            elif lp.endswith(':department') or lp == 'department':
                out['department'] = str(v or '')[:100] or None
            elif lp.endswith(':employeenumber'):
                out['employee_number'] = str(v or '')[:50] or None
            elif lp.startswith('phonenumbers'):
                vv = v[0].get('value') if isinstance(v, list) and v and isinstance(v[0], dict) else v
                out['phone'] = str(vv or '')[:20] or None
            # other attributes are accepted and ignored (SCIM clients send many)
    if 'given' in out or 'family' in out:
        out.setdefault('name', ' '.join(x for x in (out.pop('given', ''), out.pop('family', '')) if x) or None)
        if out['name'] is None:
            out.pop('name')
    return out
