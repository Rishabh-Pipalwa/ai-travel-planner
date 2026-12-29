"""Authentication. dev: trusted X-User-Email header. jwt: Bearer token verified against JWKS.

The JWT mode works with any OIDC-style issuer (Clerk, Auth0, Supabase, Cognito): configure
JWT_JWKS_URL, JWT_ISSUER and JWT_AUDIENCE. The token must carry an `email` claim.
"""
from __future__ import annotations

import time

import httpx
from fastapi import Depends, Header, HTTPException, status
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import User

_jwks_cache: dict[str, object] = {"keys": None, "fetched": 0.0}


def _jwks() -> dict:
    if _jwks_cache["keys"] is None or time.time() - float(_jwks_cache["fetched"]) > 3600:
        r = httpx.get(settings.jwt_jwks_url, timeout=5)
        r.raise_for_status()
        _jwks_cache["keys"], _jwks_cache["fetched"] = r.json(), time.time()
    return _jwks_cache["keys"]  # type: ignore[return-value]


def _email_from_jwt(token: str) -> str:
    try:
        claims = jwt.decode(token, _jwks(), algorithms=["RS256", "ES256"],
                            issuer=settings.jwt_issuer or None,
                            audience=settings.jwt_audience or None,
                            options={"verify_aud": bool(settings.jwt_audience)})
    except (JWTError, httpx.HTTPError) as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"invalid token: {e}") from e
    email = claims.get("email")
    if not email:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "token has no email claim")
    return str(email).lower()


def get_or_create_user(db: Session, email: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email)
        db.add(user)
        db.commit()
    return user


def current_user(db: Session = Depends(get_db),
                 authorization: str | None = Header(default=None),
                 x_user_email: str | None = Header(default=None)) -> User:
    if settings.auth_mode == "jwt":
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
        email = _email_from_jwt(authorization.split(" ", 1)[1].strip())
    else:
        if not x_user_email or "@" not in x_user_email:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                                "dev auth: send X-User-Email header")
        email = x_user_email.strip().lower()
    return get_or_create_user(db, email)
