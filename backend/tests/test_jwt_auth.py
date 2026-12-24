"""Security tests for Supabase ES256 (JWKS) and legacy HS256 JWT verification."""
from __future__ import annotations

import time
from dataclasses import replace

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

from app.core import security
from app.core.config import settings


def _make_es256_pair():
    priv = ec.generate_private_key(ec.SECP256R1())
    pub = priv.public_key()
    return priv, pub


class _FakeJWKClient:
    def __init__(self, pub_key):
        self._key = type("SigningKey", (), {"key": pub_key})()

    def get_signing_key_from_jwt(self, token: str):
        return self._key


def test_es256_valid_token_accepted(client, monkeypatch):
    priv, pub = _make_es256_pair()
    sb_url = "https://example.supabase.co"
    monkeypatch.setattr(security, "settings", replace(settings, supabase_url=sb_url, supabase_jwt_secret="legacy-secret", demo_mode_allowed=False))
    monkeypatch.setattr(security, "_jwk_client", lambda url: _FakeJWKClient(pub))

    now = int(time.time())
    token = jwt.encode(
        {"sub": "11111111-2222-3333-4444-555555555555", "email": "test@example.com", "aud": "authenticated", "iss": f"{sb_url}/auth/v1", "exp": now + 300},
        priv,
        algorithm="ES256",
        headers={"kid": "test-kid"},
    )
    r = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["id"] == "11111111-2222-3333-4444-555555555555"
    assert r.json()["demo"] is False


def test_hs256_legacy_token_still_accepted(client, monkeypatch):
    secret = "test-legacy-hs256-secret-with-32-chars"
    monkeypatch.setattr(security, "settings", replace(settings, supabase_url="https://example.supabase.co", supabase_jwt_secret=secret, demo_mode_allowed=False))

    token = jwt.encode(
        {"sub": "user-hs256", "email": "hs@example.com", "aud": "authenticated", "exp": int(time.time()) + 300},
        secret,
        algorithm="HS256",
    )
    r = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["id"] == "user-hs256"


def test_es256_expired_token_rejected(client, monkeypatch):
    priv, pub = _make_es256_pair()
    sb_url = "https://example.supabase.co"
    monkeypatch.setattr(security, "settings", replace(settings, supabase_url=sb_url, supabase_jwt_secret="legacy", demo_mode_allowed=False))
    monkeypatch.setattr(security, "_jwk_client", lambda url: _FakeJWKClient(pub))

    token = jwt.encode(
        {"sub": "u1", "aud": "authenticated", "iss": f"{sb_url}/auth/v1", "exp": int(time.time()) - 30},
        priv,
        algorithm="ES256",
    )
    assert client.get("/api/cases", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_es256_wrong_audience_rejected(client, monkeypatch):
    priv, pub = _make_es256_pair()
    sb_url = "https://example.supabase.co"
    monkeypatch.setattr(security, "settings", replace(settings, supabase_url=sb_url, supabase_jwt_secret="legacy", demo_mode_allowed=False))
    monkeypatch.setattr(security, "_jwk_client", lambda url: _FakeJWKClient(pub))

    token = jwt.encode(
        {"sub": "u1", "aud": "anon", "iss": f"{sb_url}/auth/v1", "exp": int(time.time()) + 300},
        priv,
        algorithm="ES256",
    )
    assert client.get("/api/cases", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_es256_wrong_issuer_rejected(client, monkeypatch):
    priv, pub = _make_es256_pair()
    sb_url = "https://example.supabase.co"
    monkeypatch.setattr(security, "settings", replace(settings, supabase_url=sb_url, supabase_jwt_secret="legacy", demo_mode_allowed=False))
    monkeypatch.setattr(security, "_jwk_client", lambda url: _FakeJWKClient(pub))

    token = jwt.encode(
        {"sub": "u1", "aud": "authenticated", "iss": "https://evil.supabase.co/auth/v1", "exp": int(time.time()) + 300},
        priv,
        algorithm="ES256",
    )
    assert client.get("/api/cases", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_es256_untrusted_signing_key_rejected(client, monkeypatch):
    priv_untrusted, _ = _make_es256_pair()
    _, pub_trusted = _make_es256_pair()
    sb_url = "https://example.supabase.co"
    monkeypatch.setattr(security, "settings", replace(settings, supabase_url=sb_url, supabase_jwt_secret="legacy", demo_mode_allowed=False))
    monkeypatch.setattr(security, "_jwk_client", lambda url: _FakeJWKClient(pub_trusted))

    token = jwt.encode(
        {"sub": "u1", "aud": "authenticated", "iss": f"{sb_url}/auth/v1", "exp": int(time.time()) + 300},
        priv_untrusted,
        algorithm="ES256",
    )
    assert client.get("/api/cases", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_missing_or_unsigned_token_rejected_and_demo_disabled(client, monkeypatch):
    monkeypatch.setattr(security, "settings", replace(settings, supabase_url="https://example.supabase.co", supabase_jwt_secret="", demo_mode_allowed=False))

    # Missing token -> 401 (never falls back to demo mode)
    assert client.get("/api/cases").status_code == 401
    # Unsigned alg=none token -> 401
    none_tok = jwt.encode({"sub": "u1", "aud": "authenticated"}, None, algorithm="none")
    assert client.get("/api/cases", headers={"Authorization": f"Bearer {none_tok}"}).status_code == 401
