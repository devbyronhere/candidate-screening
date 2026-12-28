"""Recruiter login (docs/decisions/portal-login-password-session.md).

Recruiters come from the ``recruiters`` setting with argon2id hashes. A login stores only the
username in Starlette's signed session cookie, which the app sets Secure, HttpOnly and
SameSite=Lax. Each request looks the username up in the settings again, so a recruiter removed
from config loses access on their next click.

Every path needs a logged-in recruiter except the few in ``PUBLIC_PATHS``.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterable
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from starlette.requests import HTTPConnection
from starlette.responses import PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from screening.clock import Clock
from screening.settings import RecruiterConfig
from screening.web.csrf import new_csrf_token

SESSION_USER = "user"
LOGIN_PATH = "/login"
PUBLIC_PATHS = frozenset({LOGIN_PATH, "/healthz"})
PUBLIC_PREFIXES = ("/static/",)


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
    """

    def __init__(self, clock: Clock, max_failures: int, lockout: timedelta) -> None:
        self._clock = clock
        self._max_failures = max_failures
        self._lockout = lockout
        self._failures: dict[str, list[datetime]] = {}

    def _recent(self, username: str) -> list[datetime]:
        cutoff = self._clock.now() - self._lockout
        recent = [t for t in self._failures.get(username, []) if t > cutoff]
        if recent:
            self._failures[username] = recent
        else:
            self._failures.pop(username, None)
        return recent

    def locked(self, username: str) -> bool:
        return len(self._recent(username)) >= self._max_failures

    def failed(self, username: str) -> None:
        self._failures[username] = [*self._recent(username), self._clock.now()]

    def succeeded(self, username: str) -> None:
        self._failures.pop(username, None)


def log_in(conn: HTTPConnection, recruiter: RecruiterConfig) -> None:
    """Start a fresh session: nothing carries over from before the login."""
    conn.session.clear()
    conn.session[SESSION_USER] = recruiter.username
    new_csrf_token(conn)


def log_out(conn: HTTPConnection) -> None:
    conn.session.clear()


def current_recruiter(conn: HTTPConnection) -> RecruiterConfig | None:
    """The recruiter the login middleware found for this request."""
    recruiter = conn.scope.get("state", {}).get("recruiter")
    return recruiter if isinstance(recruiter, RecruiterConfig) else None


class LoginRequiredMiddleware:
    """Sends anyone without a valid session to the login page. Sits inside the session
    middleware. A page load is redirected; an HTMX request gets ``HX-Redirect`` so the whole
    page moves rather than a fragment; anything else gets a 401."""

    def __init__(self, app: ASGIApp, authenticator: Authenticator) -> None:
        self.app = app
        self.authenticator = authenticator

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        conn = HTTPConnection(scope)
        username = conn.session.get(SESSION_USER)
        recruiter = self.authenticator.recruiter(username) if isinstance(username, str) else None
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
