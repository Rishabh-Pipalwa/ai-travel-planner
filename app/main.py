"""FastAPI application entrypoint."""
from __future__ import annotations

import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.config import settings
from app.db import IS_SQLITE, engine
from app.logging import configure_logging, get_logger
from app.models import Base
from app.telemetry import configure_telemetry, shutdown_telemetry

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    problems = settings.validate_for_prod()
    if problems:
        raise RuntimeError("refusing to start in prod: " + "; ".join(problems))
    configure_telemetry()
    if IS_SQLITE and settings.app_env in ("dev", "test"):
        Base.metadata.create_all(engine)  # prod uses alembic migrations
    log.info("app.start", env=settings.app_env, run_mode=settings.run_mode)
    yield
    log.info("app.stop")
    shutdown_telemetry()


app = FastAPI(title="Travel Planner API", version="0.1.0", lifespan=lifespan,
              docs_url="/docs" if not settings.is_prod else None,
              redoc_url=None)

# Only the origins in ALLOWED_ORIGINS may call the API from a browser. Credentials are never
# allowed cross-origin: auth travels in headers that the Next.js proxy attaches server-side.
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins_list,
                   allow_credentials=False, allow_methods=["GET", "POST", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type", "X-User-Email",
                                  "X-Request-Id"],
                   expose_headers=["X-Request-Id"], max_age=600)

HSTS = "max-age=31536000; includeSubDomains"


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    h = response.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.url.path.startswith("/v1/"):
        h.setdefault("Cache-Control", "no-store")  # personal data, never cache at the edge
    if settings.is_prod:
        # Behind TLS termination in prod; never send HSTS over plain http in dev.
        h.setdefault("Strict-Transport-Security", HSTS)
    return response


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id, path=request.url.path)
    response = await call_next(request)
    response.headers["x-request-id"] = request_id
    return response


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("request.unhandled", error=str(exc))
    return JSONResponse(status_code=500, content={"detail": "internal error"})


app.include_router(router)
