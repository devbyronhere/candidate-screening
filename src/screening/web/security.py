"""Security headers on every response, and a cap on how big a request may be.

The cap runs before the session, the CSRF check and the webhook's signature check, which all read
the body, so nobody can fill the memory without logging in or signing anything.

The Content-Security-Policy allows scripts and styles only from this app and the one pinned CDN
(``assets.CDN_ORIGIN``), no inline code, and no framing. Pico's CSS draws checkboxes and select
arrows with ``data:`` SVGs, so images also allow ``data:``.
"""

from __future__ import annotations

from collections.abc import Callable

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.responses import PlainTextResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from screening.web.assets import CDN_ORIGIN

CONTENT_SECURITY_POLICY = "; ".join(
    (
        "default-src 'self'",
        f"script-src 'self' {CDN_ORIGIN}",
        f"style-src 'self' {CDN_ORIGIN}",
        "img-src 'self' data:",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    )
)

SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
}


def hsts_header(max_age_seconds: int) -> str:
    """Tells browsers to use HTTPS only for this host. Browsers ignore it on plain HTTP, so it
    is harmless on localhost. No includeSubDomains: the host is a subdomain we don't own."""
    return f"max-age={max_age_seconds}"


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, *, hsts_max_age_seconds: int) -> None:
        self.app = app
        self.headers = {
            **SECURITY_HEADERS,
            "Strict-Transport-Security": hsts_header(hsts_max_age_seconds),
        }

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in self.headers.items():
                    headers.setdefault(name, value)
            await send(message)

        await self.app(scope, receive, send_with_headers)


# A page to show instead of a line of plain English, given the status and the request; None for an
# address that has none.
RefusalPage = Callable[[int, Scope], Response | None]


async def refusal_page(
    page: RefusalPage | None, scope: Scope, status_code: int, plain: str
) -> Response:
    shown = await run_in_threadpool(page, status_code, scope) if page is not None else None
    return shown or PlainTextResponse(plain, status_code)


class BodyLimitMiddleware:
    """Answers 413 to a body over ``max_bytes``. It counts the bytes that arrive, so a missing or
    false ``Content-Length`` doesn't get round it, and stops reading at the limit. A body within
    the limit is small enough to read in full first and hand on.

    ``larger`` gives the limit for a path that takes more, or None for the usual one. It's asked
    before anything is read, so it can say no to someone who isn't allowed to send that much."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_bytes: int,
        larger: Callable[[str], int | None] | None = None,
        refusal: RefusalPage | None = None,
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.larger = larger
        self.refusal = refusal

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self.max_bytes
        if self.larger is not None and scope["method"] == "POST":
            limit = await run_in_threadpool(self.larger, scope["path"]) or limit
        body = bytearray()
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > limit:
                response = await refusal_page(self.refusal, scope, 413, "Request too large.")
                await response(scope, receive, send)
                return
        await self.app(scope, replay_body(bytes(body), receive), send)


def replay_body(body: bytes, receive: Receive) -> Receive:
    """Hand an already-read body to the app, then pass through to the real channel."""
    sent = False

    async def replay() -> Message:
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return await receive()

    return replay
