"""The FastAPI app: the recruiter portal, the Twilio webhook and their security layers.

Requests pass through, outside in::

    security headers ─► body size cap ─► signed session cookie ─► login required ─► CSRF check
    ─► route

The webhook path skips the login and the CSRF check; its route checks Twilio's signature. The
candidates' upload page (web/uploads.py) skips the login only: the token in its address stands in
for one. A photo sent to a working link is the one body allowed over the usual size cap.

Run it with ``uv run screening-serve`` (screening/run.py), which applies migrations first.

``main`` reads the session signing key from ``SESSION_SECRET`` and the phone hashing key from
``PHONE_HASH_KEY``, and refuses to start without them. The Twilio account comes from
``TWILIO_ACCOUNT_SID`` and ``TWILIO_AUTH_TOKEN``. With neither set, the portal, the scheduler and
the demo web chat (web/chat.py) run and WhatsApp is off: the webhook answers 503, replies to
WhatsApp candidates are only recorded, and a warning says so at start-up. With just one set it
refuses to start, since that's a mistake.
Secrets come from the environment, settings from config/ (settings-yaml-pydantic.md).
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from datetime import timedelta
from functools import partial

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from sqlalchemy.engine import Engine
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware
from starlette.responses import PlainTextResponse, Response

from screening.clock import Clock, SystemClock
from screening.clock_control import EngineClockPanel
from screening.db import make_engine
from screening.inbound import InboundProcessor, catch_up_lifespan
from screening.llm.gateway import ClaudeGateway
from screening.scheduler import make_senders, scheduler_lifespan
from screening.sending import Senders
from screening.settings import Settings, load_settings, with_public_base_url
from screening.store.candidates import phone_hash_key
from screening.store.clock_offset import database_clock
from screening.twilio_api import ACCOUNT_SID_ENV, AUTH_TOKEN_ENV, TwilioClient, TwilioCredentials
from screening.web import chat, clock_routes, pages, review, uploads, webhook
from screening.web.auth import Authenticator, LoginRequiredMiddleware, LoginThrottle, Sessions
from screening.web.clock_panel import ClockPanel
from screening.web.context import STATIC_DIR, Portal, make_templates, render
from screening.web.csrf import CSRFMiddleware
from screening.web.security import BodyLimitMiddleware, SecurityHeadersMiddleware
from screening.web.webhook import WEBHOOK_PATH, Webhook

log = logging.getLogger(__name__)

SESSION_SECRET_ENV = "SESSION_SECRET"  # noqa: S105  (the variable's name, not a secret)
PUBLIC_BASE_URL_ENV = "PUBLIC_BASE_URL"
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
    whatsapp: Webhook | None = None,
    web_chat: InboundProcessor | None = None,
    senders: Senders | None = None,
) -> FastAPI:
    """Build the portal. ``clock_panel`` drives the admin Test clock panel (None hides it);
    ``lifespan_hooks`` run alongside the app, such as the scheduler. ``session_clock`` times
    login sessions and lockouts (default ``clock``); the app passes real time, so a test clock
    jump doesn't log everyone out or end a lockout. ``whatsapp`` turns the Twilio webhook on
    (None answers it with 503), and ``web_chat`` the demo chat page. ``senders`` take what a
    recruiter sends from the portal (None only records it), and let the upload page write to a
    candidate as soon as their photos are in (None leaves it to the scheduler)."""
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
        password_checks=asyncio.Semaphore(settings.login_max_parallel_checks),
        throttle=LoginThrottle(
            session_clock or clock,
            max_failures=settings.login_max_failures,
            lockout=timedelta(minutes=settings.login_lockout_minutes),
        ),
        sessions=sessions,
        templates=make_templates(),
        clock_panel=clock_panel,
        senders=senders or make_senders(settings, allow_recording=True),
    )
    app.state.webhook = whatsapp
    app.state.web_chat = web_chat
    app.include_router(pages.router)
    app.include_router(chat.router)
    app.include_router(review.router)
    app.include_router(clock_routes.router)
    app.include_router(webhook.router)
    app.state.uploads = uploads.UploadDesk(
        photo_slots=asyncio.Semaphore(settings.upload_max_parallel), senders=senders
    )
    app.include_router(uploads.router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
        if "text/html" not in request.headers.get("accept", ""):
            return PlainTextResponse(str(exc.detail), exc.status_code)
        context = {"status": exc.status_code, "detail": exc.detail}
        portal: Portal = request.app.state.portal
        return render(request, portal, "error.html", context, status_code=exc.status_code)

    # add_middleware wraps what is already there, so the last one added runs first.
    refusal = partial(uploads.refusal, app.state.portal)
    app.add_middleware(CSRFMiddleware, exempt_prefixes=(WEBHOOK_PATH,), refusal=refusal)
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
        BodyLimitMiddleware,
        max_bytes=settings.max_request_body_bytes,
        larger=partial(uploads.body_limit, app.state.portal),
        refusal=refusal,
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
    raise RuntimeError(
        f"Set {SESSION_SECRET_ENV} to a long random value (for example `openssl rand -hex 32`)."
    )


def twilio_credentials_from_env() -> TwilioCredentials | None:
    """The Twilio account, or None for a run without WhatsApp."""
    credentials = TwilioCredentials.from_env()
    if credentials is not None:
        return credentials
    if os.environ.get(ACCOUNT_SID_ENV) or os.environ.get(AUTH_TOKEN_ENV):
        raise RuntimeError(f"Set both {ACCOUNT_SID_ENV} and {AUTH_TOKEN_ENV}, or neither.")
    log.warning("no Twilio account set: the WhatsApp webhook is off, the web chat still works")
    return None


def main() -> FastAPI:
    """The uvicorn factory: ``uvicorn screening.web.app:main --factory``."""
    phone_hash_key()  # fails here, at start-up, rather than on the first message
    settings = with_public_base_url(load_settings(), os.environ.get(PUBLIC_BASE_URL_ENV))
    if settings.public_base_url is None:
        log.warning("no %s set: candidates get no upload link", PUBLIC_BASE_URL_ENV)
    engine = make_engine(settings)
    clock = database_clock(engine) if settings.test_clock_enabled else SystemClock()
    session_secret = session_secret_from_env()
    credentials = twilio_credentials_from_env()
    client = TwilioClient(credentials, settings) if credentials else None
    # Shared, so turns, the tick and the panel send the same way.
    senders = make_senders(settings, client, allow_recording=client is None)
    gateway = ClaudeGateway(settings)
    # One for both channels: the web chat works without a WhatsApp account.
    processor = InboundProcessor(engine, settings, clock, gateway, senders, client)
    hooks: list[LifespanHook] = [
        # First in, so last out: the scheduler and the catch-up have stopped when it waits.
        processor.lifespan,
        scheduler_lifespan(engine, settings, clock, senders, gateway),
    ]
    whatsapp: Webhook | None = None
    if credentials is not None and client is not None:
        whatsapp = Webhook(credentials.auth_token, processor, settings.public_base_url)
        if settings.inbound_reconcile_enabled:
            hooks.append(catch_up_lifespan(processor, client))
    return create_app(
        settings,
        engine,
        clock,
        session_secret=session_secret,
        clock_panel=EngineClockPanel(engine, settings, senders),
        lifespan_hooks=hooks,
        session_clock=SystemClock(),
        whatsapp=whatsapp,
        web_chat=processor,
        senders=senders,
    )
