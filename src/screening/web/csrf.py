"""One CSRF layer for the whole app (docs/decisions/portal-login-password-session.md).

Each session holds a random token. Every POST, PUT, PATCH or DELETE must send it back, either as
the ``csrf_token`` form field or the ``X-CSRF-Token`` header (HTMX sends the header from
``hx-headers`` on ``<body>``). Anything else gets a 403. It runs as middleware rather than a route
dependency so an app mounted later, such as the admin, is covered the same way.

Paths in ``exempt_prefixes`` skip the check. That is only for server-to-server calls checked by
other means, such as Twilio webhooks, which carry Twilio's signature instead.
"""

from __future__ import annotations

import secrets
from collections.abc import Sequence

from starlette.requests import HTTPConnection, Request
from starlette.types import ASGIApp, Receive, Scope, Send

from screening.web.security import RefusalPage, refusal_page, replay_body

SESSION_KEY = "csrf_token"
FORM_FIELD = "csrf_token"
HEADER = "x-csrf-token"
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_FORM_TYPES = ("application/x-www-form-urlencoded", "multipart/form-data")


def csrf_token(conn: HTTPConnection) -> str:
    """The session's token, made on first use."""
    token = conn.session.get(SESSION_KEY)
    if not isinstance(token, str):
        token = secrets.token_urlsafe(32)
        conn.session[SESSION_KEY] = token
    return token


def new_csrf_token(conn: HTTPConnection) -> str:
    """A fresh token, for a fresh session after login."""
    conn.session.pop(SESSION_KEY, None)
    return csrf_token(conn)


class CSRFMiddleware:
    """Must sit inside the session middleware, so ``scope["session"]`` is set."""

    def __init__(
        self,
        app: ASGIApp,
        exempt_prefixes: Sequence[str] = (),
        refusal: RefusalPage | None = None,
    ) -> None:
        self.app = app
        self.exempt_prefixes = tuple(exempt_prefixes)
        self.refusal = refusal

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] not in UNSAFE_METHODS
            or scope["path"].startswith(self.exempt_prefixes)
        ):
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        expected = request.session.get(SESSION_KEY)
        sent = request.headers.get(HEADER)
        body: bytes | None = None
        if sent is None and request.headers.get("content-type", "").startswith(_FORM_TYPES):
            body = await request.body()
            form = await request.form()  # parsed from the body read above
            field = form.get(FORM_FIELD)
            sent = field if isinstance(field, str) else None
            await form.close()

        if not (
            isinstance(expected, str)
            and sent is not None
            and secrets.compare_digest(sent.encode(), expected.encode())
        ):
            plain = "CSRF check failed. Reload the page and try again."
            response = await refusal_page(self.refusal, scope, 403, plain)
            await response(scope, receive, send)
            return

        await self.app(scope, receive if body is None else replay_body(body, receive), send)
