"""The FastAPI app: the recruiter portal and its security layers.

Requests pass through, outside in::

    security headers ─► signed session cookie ─► login required ─► CSRF check ─► route

Run it locally with::

    SESSION_SECRET=$(openssl rand -hex 32) uv run uvicorn screening.web.app:main --factory

``main`` reads the session signing key from ``SESSION_SECRET`` and refuses to start without it,
so a deploy can't come up with a guessable key. For a quick local run only, set
``PORTAL_LOCAL_DEV=1`` instead: a random key is made for that process, so logins end when it
stops. Secrets come from the environment, settings from config/ (settings-yaml-pydantic.md).
"""

from __future__ import annotations

import os
import secrets
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from sqlalchemy.engine import Engine
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware
from starlette.responses import PlainTextResponse, Response

from screening.clock import Clock, SystemClock
from screening.clock_control import EngineClockPanel
from screening.db import make_engine
from screening.scheduler import make_senders, scheduler_lifespan
from screening.settings import Settings, load_settings
from screening.store.clock_offset import database_clock
from screening.web import clock_routes, pages
from screening.web.auth import Authenticator, LoginRequiredMiddleware, LoginThrottle, Sessions
from screening.web.clock_panel import ClockPanel
from screening.web.context import STATIC_DIR, Portal, make_templates, render
from screening.web.csrf import CSRFMiddleware
from screening.web.security import SecurityHeadersMiddleware

SESSION_SECRET_ENV = "SESSION_SECRET"  # noqa: S105  (the variable's name, not a secret)
LOCAL_DEV_ENV = "PORTAL_LOCAL_DEV"
SESSION_COOKIE = "portal_session"
# A signing key shorter than this is too easy to guess; 32 characters is what
# ``openssl rand -hex 16`` gives, and the README suggests twice that.
MIN_SECRET_LENGTH = 32

# Something to run for the app's lifetime, such as the background scheduler: entered on
# start-up and exited on shutdown.
LifespanHook = Callable[[], AbstractAsyncContextManager[None]]


def create_app(
    settings: Settings,
    engine: Engine,
    clock: Clock,
    *,
    session_secret: str,
    clock_panel: ClockPanel | None = None,
    lifespan_hooks: Sequence[LifespanHook] = (),
    session_clock: Clock | None = None,
) -> FastAPI:
    """Build the portal. ``clock_panel`` drives the admin Test clock panel (None hides it);
    ``lifespan_hooks`` run alongside the app, such as the scheduler. ``session_clock`` times
    login sessions (default ``clock``); the app passes real time, so a test clock jump doesn't
    log everyone out."""
    if len(session_secret) < MIN_SECRET_LENGTH:
        raise ValueError(f"the session secret needs at least {MIN_SECRET_LENGTH} characters")

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            for hook in lifespan_hooks:
                await stack.enter_async_context(hook())
            yield

    app = FastAPI(
        title="Grupo Sazón recruiter portal",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    authenticator = Authenticator(settings.recruiters)
    sessions = Sessions(
        engine, session_clock or clock, timedelta(days=settings.session_cookie_days)
    )
    app.state.portal = Portal(
        settings=settings,
        engine=engine,
        clock=clock,
        authenticator=authenticator,
        throttle=LoginThrottle(
            clock,
            max_failures=settings.login_max_failures,
            lockout=timedelta(minutes=settings.login_lockout_minutes),
        ),
        sessions=sessions,
        templates=make_templates(),
        clock_panel=clock_panel,
    )
    app.include_router(pages.router)
    app.include_router(clock_routes.router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
        if "text/html" not in request.headers.get("accept", ""):
            return PlainTextResponse(str(exc.detail), exc.status_code)
        context = {"status": exc.status_code, "detail": exc.detail}
        portal: Portal = request.app.state.portal
        return render(request, portal, "error.html", context, status_code=exc.status_code)

    # add_middleware wraps what is already there, so the last one added runs first.
    app.add_middleware(CSRFMiddleware)
    app.add_middleware(LoginRequiredMiddleware, authenticator=authenticator, sessions=sessions)
    app.add_middleware(
        SessionMiddleware,
        secret_key=session_secret,
        session_cookie=SESSION_COOKIE,
        max_age=int(timedelta(days=settings.session_cookie_days).total_seconds()),
        same_site="lax",
        https_only=True,
    )
    app.add_middleware(
        SecurityHeadersMiddleware,
        hsts_max_age_seconds=int(timedelta(days=settings.hsts_max_age_days).total_seconds()),
    )
    return app


def session_secret_from_env() -> str:
    secret = os.environ.get(SESSION_SECRET_ENV)
    if secret:
        return secret
    if os.environ.get(LOCAL_DEV_ENV) == "1":
        return secrets.token_urlsafe(MIN_SECRET_LENGTH)
    raise RuntimeError(
        f"Set {SESSION_SECRET_ENV} to a long random value (for example `openssl rand -hex 32`),"
        f" or {LOCAL_DEV_ENV}=1 for a local run with a throwaway key."
    )


def main() -> FastAPI:
    """The uvicorn factory: ``uvicorn screening.web.app:main --factory``."""
    settings = load_settings()
    engine = make_engine(settings)
    clock = database_clock(engine) if settings.test_clock_enabled else SystemClock()
    senders = make_senders(settings)  # shared, so the tick and the panel send the same way
    return create_app(
        settings,
        engine,
        clock,
        session_secret=session_secret_from_env(),
        clock_panel=EngineClockPanel(engine, settings, senders),
        lifespan_hooks=[scheduler_lifespan(engine, settings, clock, senders)],
        session_clock=SystemClock(),
    )
