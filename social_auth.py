"""Sign in with Google, Microsoft and LinkedIn (OpenID Connect, authorization-code flow).

The browser never sees provider tokens. Flow:
  /api/auth/oauth/<p>/start     -> signed state cookie (state, nonce, PKCE verifier) -> provider
  /api/auth/oauth/<p>/callback  -> code exchanged server-side, id_token signature/issuer/audience/nonce checked
                                 -> one-time ticket -> frontend /login#social=<ticket>
  /api/auth/oauth/exchange      -> ticket consumed once -> normal login response (same gates as password login)

Env (a provider is offered only when both of its values are set):
  GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET
  MICROSOFT_CLIENT_ID / MICROSOFT_CLIENT_SECRET
  LINKEDIN_CLIENT_ID / LINKEDIN_CLIENT_SECRET
  OAUTH_PUBLIC_BASE   public backend origin used in callback URLs
  OAUTH_ALLOWED_ORIGINS  extra frontend origins, comma separated

DB: sql/2026-12-02_social_login.sql
"""
import base64
import hashlib
import os
import secrets
from datetime import datetime, timedelta
from urllib.parse import urlencode

import jwt as pyjwt
import requests
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

from extensions import db

DEFAULT_PUBLIC_BASE = 'https://safetrackproglobal-backend-production.up.railway.app'
DEFAULT_ORIGINS = ('https://www.safetrackproglobal.com', 'https://safetrackproglobal.com')
DEV_ORIGINS = ('http://localhost:3000', 'http://127.0.0.1:3000')
MS_CONSUMER_TENANT = '9188040d-6c67-4c5b-b112-36a304b66dad'
STATE_COOKIE = 'st_oauth'
STATE_MAX_AGE = 600          # seconds the user has to finish at the provider
TICKET_TTL = 180             # seconds the frontend has to swap the ticket
SIGNUP_MAX_AGE = 1800        # seconds to fill in the "finish sign-up" form

PROVIDERS = {
    'google': {
        'label': 'Google',
        'env': 'GOOGLE',
        'authorize': 'https://accounts.google.com/o/oauth2/v2/auth',
        'token': 'https://oauth2.googleapis.com/token',
        'jwks': 'https://www.googleapis.com/oauth2/v3/certs',
        'issuers': ('https://accounts.google.com', 'accounts.google.com'),
        'scope': 'openid email profile',
        'pkce': True,
        'extra': {'prompt': 'select_account'},
    },
    'microsoft': {
        'label': 'Microsoft',
        'env': 'MICROSOFT',
        'authorize': 'https://login.microsoftonline.com/common/oauth2/v2.0/authorize',
        'token': 'https://login.microsoftonline.com/common/oauth2/v2.0/token',
        'jwks': 'https://login.microsoftonline.com/common/discovery/v2.0/keys',
        'issuers': None,     # tenant-specific: https://login.microsoftonline.com/{tid}/v2.0
        'scope': 'openid email profile',
        'pkce': True,
        'extra': {'prompt': 'select_account'},
    },
    'linkedin': {
        'label': 'LinkedIn',
        'env': 'LINKEDIN',
        'authorize': 'https://www.linkedin.com/oauth/v2/authorization',
        'token': 'https://www.linkedin.com/oauth/v2/accessToken',
        'jwks': 'https://www.linkedin.com/oauth/openid/jwks',
        'issuers': ('https://www.linkedin.com/oauth',),
        'scope': 'openid profile email',
        'pkce': False,       # LinkedIn web apps use the client secret only
        'extra': {},
    },
}


class SocialAuthError(Exception):
    """code is a short, safe word sent to the frontend; detail stays in the server log."""
    def __init__(self, code, detail=''):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail


# ── models ──────────────────────────────────────────────────────────────────
class UserIdentity(db.Model):
    __tablename__ = 'user_identities'
    __table_args__ = (db.UniqueConstraint('provider', 'subject', name='uq_user_identities_provider_subject'),
                      {'extend_existing': True})
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    provider = db.Column(db.String(20), nullable=False)
    subject = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_used_at = db.Column(db.DateTime)


class OAuthTicket(db.Model):
    __tablename__ = 'oauth_tickets'
    __table_args__ = {'extend_existing': True}
    id = db.Column(db.Integer, primary_key=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'))
    provider = db.Column(db.String(20), nullable=False)
    subject = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(255))
    name = db.Column(db.String(255))
    account_type = db.Column(db.String(10))
    expires_at = db.Column(db.DateTime, nullable=False)
    used_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


# ── config ──────────────────────────────────────────────────────────────────
def provider_credentials(name):
    p = PROVIDERS.get(name)
    if not p:
        return None, None
    cid = (os.getenv(p['env'] + '_CLIENT_ID') or '').strip()
    sec = (os.getenv(p['env'] + '_CLIENT_SECRET') or '').strip()
    return (cid, sec) if cid and sec else (None, None)


def enabled_providers():
    return [n for n in PROVIDERS if provider_credentials(n)[0]]


def public_base():
    return (os.getenv('OAUTH_PUBLIC_BASE') or DEFAULT_PUBLIC_BASE).rstrip('/')


def callback_url(name):
    return f'{public_base()}/api/auth/oauth/{name}/callback'


def allowed_origins(dev=False):
    extra = [o.strip().rstrip('/') for o in (os.getenv('OAUTH_ALLOWED_ORIGINS') or '').split(',') if o.strip()]
    return set(DEFAULT_ORIGINS) | set(extra) | (set(DEV_ORIGINS) if dev else set())


def safe_origin(origin, dev=False):
    origin = (origin or '').strip().rstrip('/')
    return origin if origin in allowed_origins(dev) else DEFAULT_ORIGINS[0]


# ── signed values (state cookie, signup token) ──────────────────────────────
def _serializer(secret_key, salt):
    return URLSafeTimedSerializer(secret_key, salt=salt)


def pack(secret_key, salt, data):
    return _serializer(secret_key, salt).dumps(data)


def unpack(secret_key, salt, value, max_age):
    try:
        return _serializer(secret_key, salt).loads(value or '', max_age=max_age)
    except SignatureExpired:
        raise SocialAuthError('expired', f'{salt} expired')
    except BadSignature:
        raise SocialAuthError('invalid_state', f'{salt} bad signature')


# ── provider calls ──────────────────────────────────────────────────────────
def new_state():
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    return {'state': secrets.token_urlsafe(24), 'nonce': secrets.token_urlsafe(24),
            'verifier': verifier, 'challenge': challenge}


def authorize_url(name, st, login_hint=None):
    p = PROVIDERS[name]
    cid, _ = provider_credentials(name)
    q = {'response_type': 'code', 'client_id': cid, 'redirect_uri': callback_url(name),
         'scope': p['scope'], 'state': st['state'], 'nonce': st['nonce'], **p['extra']}
    if p['pkce']:
        q.update(code_challenge=st['challenge'], code_challenge_method='S256')
    if login_hint:
        q['login_hint'] = login_hint
    return p['authorize'] + '?' + urlencode(q)


def exchange_code(name, code, verifier, http=requests):
    p = PROVIDERS[name]
    cid, sec = provider_credentials(name)
    data = {'grant_type': 'authorization_code', 'code': code, 'redirect_uri': callback_url(name),
            'client_id': cid, 'client_secret': sec}
    if p['pkce']:
        data['code_verifier'] = verifier
    try:
        r = http.post(p['token'], data=data, headers={'Accept': 'application/json'}, timeout=15)
    except requests.RequestException as e:
        raise SocialAuthError('provider_unreachable', str(e))
    body = {}
    try:
        body = r.json()
    except ValueError:
        pass
    if r.status_code != 200 or not body.get('id_token'):
        raise SocialAuthError('token_failed', f'{name} token {r.status_code}: {body.get("error")} {body.get("error_description", "")}'[:300])
    return body


_JWKS = {}


def _signing_key(name, token):
    client = _JWKS.get(name)
    if client is None:
        client = _JWKS[name] = pyjwt.PyJWKClient(PROVIDERS[name]['jwks'], cache_keys=True, lifespan=3600)
    try:
        return client.get_signing_key_from_jwt(token).key
    except Exception as e:
        raise SocialAuthError('bad_token', f'jwks: {e}')


def verify_id_token(name, token, nonce, key=None):
    """Checks signature, audience, expiry, issuer and nonce. Returns the claims."""
    cid, _ = provider_credentials(name)
    key = key or _signing_key(name, token)
    try:
        claims = pyjwt.decode(token, key, algorithms=['RS256'], audience=cid, leeway=120,
                              options={'require': ['exp', 'iat', 'sub', 'aud', 'iss'], 'verify_iss': False})
    except pyjwt.PyJWTError as e:
        raise SocialAuthError('bad_token', f'decode: {e}')
    iss = claims.get('iss')
    if name == 'microsoft':
        tid = claims.get('tid') or ''
        if not tid or iss != f'https://login.microsoftonline.com/{tid}/v2.0':
            raise SocialAuthError('bad_token', f'issuer {iss}')
    elif iss not in PROVIDERS[name]['issuers']:
        raise SocialAuthError('bad_token', f'issuer {iss}')
    if not nonce or not secrets.compare_digest(str(claims.get('nonce') or ''), str(nonce)):
        raise SocialAuthError('bad_token', 'nonce mismatch')
    return claims


def _truthy(v):
    return v is True or str(v).lower() in ('true', '1')


def profile_from_claims(name, claims):
    """Who the provider says this is. email_verified is the provider's word that they own the mailbox."""
    email = (claims.get('email') or '').strip().lower()
    if name == 'microsoft':
        verified = claims.get('tid') == MS_CONSUMER_TENANT or _truthy(claims.get('xms_edov'))
    else:
        verified = _truthy(claims.get('email_verified'))
    full = (claims.get('name') or ' '.join(x for x in (claims.get('given_name'), claims.get('family_name')) if x)).strip()
    return {'provider': name, 'subject': str(claims['sub']), 'email': email,
            'email_verified': bool(email) and verified, 'name': full[:120]}


# ── one-time tickets ────────────────────────────────────────────────────────
def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue_ticket(profile, user_id=None, account_type=None):
    token = secrets.token_urlsafe(32)
    db.session.add(OAuthTicket(token_hash=_hash(token), user_id=user_id, provider=profile['provider'],
                               subject=profile['subject'], email=profile['email'], name=profile.get('name'),
                               account_type=account_type, expires_at=datetime.utcnow() + timedelta(seconds=TICKET_TTL)))
    # clear old ones while we are here
    OAuthTicket.query.filter(OAuthTicket.expires_at < datetime.utcnow() - timedelta(days=1)).delete(synchronize_session=False)
    db.session.commit()
    return token


def consume_ticket(token):
    """Returns the ticket row once; a second use, an unknown or an expired ticket returns None."""
    if not token or len(token) > 200:
        return None
    now = datetime.utcnow()
    n = (OAuthTicket.query
         .filter(OAuthTicket.token_hash == _hash(token), OAuthTicket.used_at.is_(None), OAuthTicket.expires_at > now)
         .update({'used_at': now}, synchronize_session=False))
    db.session.commit()
    if n != 1:
        return None
    return OAuthTicket.query.filter_by(token_hash=_hash(token)).first()


def strong_random_password():
    """For accounts created through a provider. Nobody knows it; 'Forgot password' sets a real one."""
    return secrets.token_urlsafe(24) + 'Aa1!'
