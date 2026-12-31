"""Phone alerts through the push service of the browser: message encryption (RFC 8291, aes128gcm) and sender proof (VAPID, RFC 8292).

The text is encrypted for the one device, so the push service of the browser maker carries it but cannot read it.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import time
from urllib.parse import urlsplit

import jwt
import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551      # of the curve P-256
# Only the push services of the browser makers: an address typed by a user must never make this server call something else.
_HOSTS = re.compile(r'^(fcm\.googleapis\.com|([a-z0-9-]+\.)*push\.services\.mozilla\.com|([a-z0-9-]+\.)*push\.apple\.com|([a-z0-9-]+\.)*notify\.windows\.com)$')
MAX_TEXT = 3000


class PushError(ValueError):
    pass


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def unb64(s):
    try:
        return base64.urlsafe_b64decode(str(s) + '=' * (-len(str(s)) % 4))
    except ValueError:
        raise PushError('This device sent an unusable key.')


def _raw(pub):
    return pub.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def key_from_secret(secret):
    """The sender key, always the same for the same server secret, so no extra key has to be stored."""
    n = int.from_bytes(hmac.new(secret.encode(), b'safetrack web push sender key v1', hashlib.sha512).digest(), 'big')
    return ec.derive_private_key(n % (_ORDER - 1) + 1, ec.SECP256R1())


def public_text(key):
    return b64(_raw(key.public_key()))


def clean_subscription(d):
    """(endpoint, p256dh, auth) of a browser subscription, checked."""
    d = d if isinstance(d, dict) else {}
    k = d.get('keys') if isinstance(d.get('keys'), dict) else {}
    url, p, a = str(d.get('endpoint') or ''), str(k.get('p256dh') or ''), str(k.get('auth') or '')
    try:
        u = urlsplit(url)
        ok = u.scheme == 'https' and u.port in (None, 443) and not u.username and bool(_HOSTS.match(u.hostname or ''))
    except ValueError:
        ok = False
    if not ok or len(url) > 1000 or re.search(r'[\s\\]', url):
        raise PushError('This browser uses a push service that is not supported.')
    if len(unb64(a)) != 16 or len(unb64(p)) != 65:
        raise PushError('This device sent an unusable key.')
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64(p))
    except ValueError:
        raise PushError('This device sent an unusable key.')
    return url, p, a


def _hkdf(salt, ikm, info, n):
    return HKDF(algorithm=hashes.SHA256(), length=n, salt=salt, info=info).derive(ikm)


def encrypt(data, p256dh, auth, _key=None, _salt=None):
    """The encrypted body for one device. _key and _salt are only for the test with the example of the standard."""
    ua, me, salt = unb64(p256dh), _key or ec.generate_private_key(ec.SECP256R1()), _salt or os.urandom(16)
    mine = _raw(me.public_key())
    shared = me.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua))
    ikm = _hkdf(unb64(auth), shared, b'WebPush: info\0' + ua + mine, 32)
    text = AESGCM(_hkdf(salt, ikm, b'Content-Encoding: aes128gcm\0', 16)).encrypt(_hkdf(salt, ikm, b'Content-Encoding: nonce\0', 12), data + b'\x02', None)
    return salt + (4096).to_bytes(4, 'big') + bytes([len(mine)]) + mine + text


def send(key, contact, endpoint, p256dh, auth, message, urgent=False, ttl=21600, post=None):
    """'ok', 'gone' (the device is no longer registered) or 'fail'."""
    u = urlsplit(endpoint)
    proof = jwt.encode({'aud': f'https://{u.netloc}', 'exp': int(time.time()) + 12 * 3600, 'sub': contact}, key, algorithm='ES256')
    body = encrypt(json.dumps(message, ensure_ascii=False).encode()[:MAX_TEXT + 800], p256dh, auth)
    try:
        r = (post or requests.post)(endpoint, data=body, timeout=10, allow_redirects=False, headers={
            'TTL': str(ttl), 'Urgency': 'high' if urgent else 'normal', 'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream', 'Authorization': f'vapid t={proof}, k={public_text(key)}'})
    except requests.RequestException:
        return 'fail'
    return 'ok' if r.status_code in (200, 201, 202, 204) else 'gone' if r.status_code in (404, 410) else 'fail'
