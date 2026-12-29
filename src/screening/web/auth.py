"""Recruiter login (docs/decisions/portal-login-password-session.md).

Recruiters come from the ``recruiters`` setting with argon2id hashes. A login stores a row in
the ``portal_session`` table and puts only its random id (plus the CSRF token) in Starlette's
signed session cookie, which the app sets Secure, HttpOnly and SameSite=Lax. Each request looks
the session up, then the username in the settings, so a logout, "log out everywhere", an
expired session or a recruiter removed from config all lose access on the next click.

Every path needs a logged-in recruiter except the few in ``PUBLIC_PATHS``.
"""

from __future__ import annotations

import secrets
import threading
from collections.abc import Iterable
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy.engine import Engine
from starlette.concurrency import run_in_threadpool
from starlette.requests import HTTPConnection
from starlette.responses import PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from screening.clock import Clock
from screening.db import session_scope
from screening.settings import RecruiterConfig
from screening.store import portal_sessions
from screening.upload_token import UPLOAD_PATH
from screening.web.csrf import new_csrf_token
from screening.web.webhook import WEBHOOK_PATH

SESSION_ID = "session_id"
LOGIN_PATH = "/login"
# The webhook has no login: Twilio's signature, checked in the route, proves the call is real.
PUBLIC_PATHS = frozenset({LOGIN_PATH, "/healthz", WEBHOOK_PATH})
# Candidates have no login: the token in the address of the upload page is what lets them in.
PUBLIC_PREFIXES = ("/static/", UPLOAD_PATH)


class Authenticator:
    """Checks a username and password against the configured recruiters."""

    def __init__(self, recruiters: Iterable[RecruiterConfig]) -> None:
        self._hasher = PasswordHasher()
        self._by_name = {r.username: r for r in recruiters}
        # An unknown username is checked against this, so it takes as long as a known one
        # and the response time doesn't reveal which usernames exist.
        self._dummy_hash = self._hasher.hash(secrets.token_urlsafe())

    def recruiter(self, username: str) -> RecruiterConfig | None:
        return self._by_name.get(username)

    def check(self, username: str, password: str) -> RecruiterConfig | None:
        recruiter = self._by_name.get(username)
        stored = recruiter.password_hash if recruiter else self._dummy_hash
        try:
            self._hasher.verify(stored, password)
        except VerificationError, InvalidHashError:
            return None
        return recruiter


class LoginThrottle:
    """Locks a username after too many wrong passwords in a row, for a while.

    Counted per username, not per IP address: behind Railway's proxy many recruiters can share
    one address, and locking by address could lock out a whole office. Kept in memory, which
    is enough for the single always-on service; a restart clears it. A lockout applies to
    unknown usernames too, so it doesn't reveal which ones exist.

    ``clock`` is real time in the app: a test clock jump must not end a lockout, or start one.
    """

    def __init__(self, clock: Clock, max_failures: int, lockout: timedelta) -> None:
        self._clock = clock
        self._max_failures = max_failures
        self._lockout = lockout
        self._failures: dict[str, list[datetime]] = {}
        self._lock = threading.Lock()  # logins run in a thread pool

    def try_attempt(self, username: str) -> bool:
        """Whether this login may check its password. It counts as a failure straight away, and
        ``succeeded`` clears it, so a burst sent at once can't get in more guesses than the limit
        while the slow password checks run."""
        with self._lock:
            now = self._clock.now()
            recent = [t for t in self._failures.get(username, []) if t > now - self._lockout]
            allowed = len(recent) < self._max_failures
            self._failures[username] = [*recent, now] if allowed else recent
            return allowed

    def succeeded(self, username: str) -> None:
        with self._lock:
            self._failures.pop(username, None)


class Sessions:
    """The server side of recruiter sessions: start, check and revoke them.

    ``clock`` is real time in the app, not the demo's test clock, so jumping the test clock
    forward doesn't log everyone out. Sessions last ``lifetime`` from login."""

    def __init__(self, engine: Engine, clock: Clock, lifetime: timedelta) -> None:
        self._engine = engine
        self._clock = clock
        self._lifetime = lifetime

    def start(self, username: str) -> str:
        with session_scope(self._engine) as session:
            return portal_sessions.start_session(session, self._clock, username)

    def username(self, session_id: str) -> str | None:
        with session_scope(self._engine) as session:
            return portal_sessions.active_username(session, self._clock, session_id, self._lifetime)

    def revoke(self, session_id: str) -> None:
        with session_scope(self._engine) as session:
            portal_sessions.revoke_session(session, self._clock, session_id)

    def revoke_all(self, username: str) -> int:
        with session_scope(self._engine) as session:
            return portal_sessions.revoke_all_sessions(session, self._clock, username)


def log_in(conn: HTTPConnection, sessions: Sessions, recruiter: RecruiterConfig) -> None:
    """Start a fresh session: nothing carries over from before the login, and the session this
    browser had is over, so a copy of its cookie stops working too."""
    log_out(conn, sessions)
    conn.session[SESSION_ID] = sessions.start(recruiter.username)
    new_csrf_token(conn)


def log_out(conn: HTTPConnection, sessions: Sessions) -> None:
    """Revoke this session on the server, so a copy of the cookie stops working too."""
    session_id = conn.session.get(SESSION_ID)
    if isinstance(session_id, str):
        sessions.revoke(session_id)
    conn.session.clear()


def current_recruiter(conn: HTTPConnection) -> RecruiterConfig | None:
    """The recruiter the login middleware found for this request."""
    recruiter = conn.scope.get("state", {}).get("recruiter")
    return recruiter if isinstance(recruiter, RecruiterConfig) else None


class LoginRequiredMiddleware:
    """Sends anyone without a valid session to the login page. Sits inside the session
    middleware. A page load is redirected; an HTMX request gets ``HX-Redirect`` so the whole
    page moves rather than a fragment; anything else gets a 401."""

    def __init__(self, app: ASGIApp, authenticator: Authenticator, sessions: Sessions) -> None:
        self.app = app
        self.authenticator = authenticator
        self.sessions = sessions

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        conn = HTTPConnection(scope)
        session_id = conn.session.get(SESSION_ID)
        username = (
            await run_in_threadpool(self.sessions.username, session_id)
            if isinstance(session_id, str)
            else None
        )
        recruiter = self.authenticator.recruiter(username) if username is not None else None
        scope.setdefault("state", {})["recruiter"] = recruiter
        path = scope["path"]
        if recruiter is None and path not in PUBLIC_PATHS and not path.startswith(PUBLIC_PREFIXES):
            await _login_needed(conn)(scope, receive, send)
            return
        await self.app(scope, receive, send)


def _login_needed(conn: HTTPConnection) -> Response:
    if conn.headers.get("hx-request") == "true":
        return PlainTextResponse("Login needed", 401, headers={"HX-Redirect": LOGIN_PATH})
    if conn.scope["method"] in ("GET", "HEAD"):
        return RedirectResponse(LOGIN_PATH, status_code=303)
    return PlainTextResponse("Login needed", 401)
