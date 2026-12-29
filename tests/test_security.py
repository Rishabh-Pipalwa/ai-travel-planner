"""Phase 3 security pass: headers, CORS allow-list, JWT claim checks, prod boot refusal."""
import time

import pytest
from fastapi.testclient import TestClient
from jose import jwk, jwt

from app import auth as auth_mod
from app.config import Settings, settings

H = {"X-User-Email": "alice@example.com"}


# ---------------------------------------------------------------- headers


def test_security_headers_present_in_dev(client):
    r = client.get("/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "Strict-Transport-Security" not in r.headers  # plain http in dev


def test_v1_responses_are_not_cacheable(client):
    r = client.get("/v1/trips", headers=H)
    assert r.status_code == 200 and r.headers["Cache-Control"] == "no-store"


def test_hsts_only_in_prod(client, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "prod")
    r = client.get("/health")
    assert r.headers["Strict-Transport-Security"].startswith("max-age=31536000")


# ---------------------------------------------------------------- CORS


def test_cors_allows_only_configured_origin(client):
    ok = client.options("/v1/trips", headers={"Origin": "http://localhost:3000",
                                              "Access-Control-Request-Method": "POST"})
    assert ok.status_code == 200
    assert ok.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-credentials" not in ok.headers

    bad = client.options("/v1/trips", headers={"Origin": "https://evil.example",
                                               "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers


def test_allowed_origins_parsing():
    s = Settings(_env_file=None, allowed_origins=" https://app.example.com/, http://localhost:3000")
    assert s.allowed_origins_list == ["https://app.example.com", "http://localhost:3000"]


# ---------------------------------------------------------------- JWT


def _prod_ok(**overrides) -> Settings:
    base = {"_env_file": None, "app_env": "prod", "auth_mode": "jwt", "secret_key": "x" * 40,
            "database_url": "postgresql+psycopg://u:p@db/travel", "redis_url": "redis://r",
            "run_mode": "worker", "llm_primary_api_key": "k", "open_meteo_api_key": "k",
            "google_places_api_key": "k", "allowed_origins": "https://app.example.com"}
    return Settings(**{**base, **overrides})


@pytest.fixture
def rsa_jwt(monkeypatch):
    """Switch auth to JWT mode with a locally generated RSA key served as the JWKS."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private.private_bytes(serialization.Encoding.PEM,
                                        serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption()).decode()
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    public_jwk = {**jwk.construct(public_pem, "RS256").to_dict(), "kid": "test-key",
                  "use": "sig"}
    monkeypatch.setitem(auth_mod._jwks_cache, "keys", {"keys": [public_jwk]})
    monkeypatch.setitem(auth_mod._jwks_cache, "fetched", time.time())
    monkeypatch.setattr(settings, "auth_mode", "jwt")
    monkeypatch.setattr(settings, "jwt_issuer", "https://issuer.test")
    monkeypatch.setattr(settings, "jwt_audience", "")

    def sign(claims: dict) -> str:
        base = {"iss": "https://issuer.test", "sub": "user_123", "iat": int(time.time()),
                "exp": int(time.time()) + 300}
        return jwt.encode({**base, **claims}, private_pem, algorithm="RS256",
                          headers={"kid": "test-key"})
    return sign


def test_jwt_without_email_claim_is_rejected(client, rsa_jwt):
    token = rsa_jwt({})
    r = client.get("/v1/trips", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
    assert "no email claim" in r.json()["detail"]


def test_jwt_with_email_claim_is_accepted(client, rsa_jwt):
    token = rsa_jwt({"email": "Carol@Example.com"})
    r = client.get("/v1/trips", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and r.json() == []
    # the dev header is ignored in jwt mode
    assert client.get("/v1/trips", headers=H).status_code == 401


def test_jwt_bad_signature_is_rejected(client, rsa_jwt):
    token = rsa_jwt({"email": "carol@example.com"})
    tampered = token[:-6] + ("AAAAAA" if not token.endswith("AAAAAA") else "BBBBBB")
    r = client.get("/v1/trips", headers={"Authorization": f"Bearer {tampered}"})
    assert r.status_code == 401 and "invalid token" in r.json()["detail"]


# ---------------------------------------------------------------- prod boot


def test_prod_settings_pass_when_complete():
    assert _prod_ok().validate_for_prod() == []


def test_dev_auth_refused_in_prod():
    problems = _prod_ok(auth_mode="dev").validate_for_prod()
    assert any("AUTH_MODE" in p for p in problems)


def test_wildcard_or_http_origins_refused_in_prod():
    assert any("ALLOWED_ORIGINS" in p for p in _prod_ok(allowed_origins="*").validate_for_prod())
    assert any("https" in p for p in
               _prod_ok(allowed_origins="http://app.example.com").validate_for_prod())


def test_app_refuses_to_boot_with_dev_auth_in_prod(monkeypatch):
    from app.main import app

    monkeypatch.setattr(settings, "app_env", "prod")
    monkeypatch.setattr(settings, "auth_mode", "dev")
    with pytest.raises(RuntimeError, match="AUTH_MODE must be 'jwt' in prod"), TestClient(app):
        pass
