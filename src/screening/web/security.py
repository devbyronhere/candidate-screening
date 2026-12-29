"""Security headers on every response.

The Content-Security-Policy allows scripts and styles only from this app and the one pinned CDN
(``assets.CDN_ORIGIN``), no inline code, and no framing. Pico's CSS draws checkboxes and select
arrows with ``data:`` SVGs, so images also allow ``data:``.
"""

from __future__ import annotations

from starlette.datastructures import MutableHeaders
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
