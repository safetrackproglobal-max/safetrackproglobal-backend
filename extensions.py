# extensions.py
"""
Centralized Flask extensions - breaks circular imports
All extensions are created here without binding to app
"""
from flask_sqlalchemy import SQLAlchemy
from flask_socketio import SocketIO
from flask_cors import CORS
from flask_mail import Mail
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_jwt_extended import JWTManager
from flask import request


import ipaddress

# Railway's public edge now runs on Fastly: the right-most X-Forwarded-For hop is often a rotating Fastly
# edge address, not the visitor. Never treat these (or private hops) as the client.
_EDGE_NETS = [ipaddress.ip_network(n) for n in (
    '23.235.32.0/20', '43.249.72.0/22', '103.244.50.0/24', '103.245.222.0/23', '103.245.224.0/24', '104.156.80.0/20',
    '140.248.64.0/18', '140.248.128.0/17', '146.75.0.0/17', '151.101.0.0/16', '157.52.64.0/18', '167.82.0.0/17',
    '167.82.128.0/20', '167.82.160.0/20', '167.82.224.0/20', '172.111.64.0/18', '185.31.16.0/22', '199.27.72.0/21',
    '199.232.0.0/16', '2a04:4e40::/32', '2a04:4e42::/32')]


def _client_candidate(v):
    """The address if it is a public, non-edge IP, else None."""
    try:
        a = ipaddress.ip_address((v or '').strip().split('%')[0])
    except ValueError:
        return None
    if a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast or a.is_unspecified:
        return None
    if any(a in n for n in _EDGE_NETS if n.version == a.version):
        return None
    return str(a)


def client_ip_from_environ(environ):
    """Real visitor IP from a WSGI environ behind Railway's edge, or None.
    1. X-Real-IP: set by Railway's edge to the client address (client copies are replaced).
    2. Otherwise X-Forwarded-For walked from the right (the hops proxies added), skipping private and edge hops."""
    ip = _client_candidate(environ.get('HTTP_X_REAL_IP'))
    if ip:
        return ip
    for hop in reversed([p for p in (environ.get('HTTP_X_FORWARDED_FOR') or '').split(',') if p.strip()]):
        ip = _client_candidate(hop)
        if ip:
            return ip
    return None


class RealIPMiddleware:
    """Sets REMOTE_ADDR to the visitor's IP so every request.remote_addr use (logins, sessions, audit rows)
    records the visitor, not Railway's internal 100.64.x.x proxy. The original is kept in safetrack.proxy_addr."""
    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        try:
            ip = client_ip_from_environ(environ)
            if ip:
                environ['safetrack.proxy_addr'] = environ.get('REMOTE_ADDR')
                environ['REMOTE_ADDR'] = ip
        except Exception:
            pass
        return self.wsgi_app(environ, start_response)


def client_ip():
    """Real visitor IP for the current request (see client_ip_from_environ), else the socket address."""
    try:
        return (client_ip_from_environ(request.environ) or request.remote_addr or 'unknown')[:64]
    except Exception:
        return getattr(request, 'remote_addr', None) or 'unknown'

# Create extensions without binding to app
db = SQLAlchemy()
socketio = SocketIO()
cors = CORS()
mail = Mail()
jwt = JWTManager()
limiter = Limiter(key_func=client_ip)

