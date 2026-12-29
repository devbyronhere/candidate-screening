"""Everything that talks to Twilio: the webhook signature, the REST calls and the real sender
(docs/decisions/twilio-webhook-ack-then-reply.md, sender-interface-and-simulated-templates.md,
interactive-messages-with-text-fallback.md).

Plain httpx rather than the ``twilio`` package: we need three endpoints, async calls, and a
transport tests can fake without a network, and the signature check is a few lines of
Twilio's documented HMAC-SHA1. The account SID and auth token come only from environment
variables, never from config/ (logging-security-privacy.md).

    TwilioSender.send ─► quick reply (Content API) ──refused──► text with the labels
                     ├─► list picker (Content API) ──refused──► the same text, numbered
                     └─► text (Messages API)
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import logging
import os
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from screening.clock import Stopwatch
from screening.sending import Button, Outbound, SendResult
from screening.settings import Settings

log = logging.getLogger(__name__)

ACCOUNT_SID_ENV = "TWILIO_ACCOUNT_SID"
AUTH_TOKEN_ENV = "TWILIO_AUTH_TOKEN"  # noqa: S105  (the variable's name, not a secret)
SIGNATURE_HEADER = "X-Twilio-Signature"

API_BASE = "https://api.twilio.com"
CONTENT_URL = "https://content.twilio.com/v1/Content"
NOT_FOUND = 404

# WhatsApp's own limits for a quick reply, from Twilio's docs (twilio-sandbox-limits.md):
# three buttons, each title at most 20 characters, a body of at most 1,024.
QUICK_REPLY_MAX_BUTTONS = 3
QUICK_REPLY_MAX_TITLE = 20
QUICK_REPLY_MAX_BODY = 1024
# And for a list picker.
LIST_MAX_ROWS = 10
LIST_MAX_TITLE = 24
LIST_MAX_BUTTON = 20
LIST_MAX_BODY = 1024

_DEFAULT_PORTS = {"https": 443, "http": 80}


@dataclass(frozen=True)
class TwilioCredentials:
    account_sid: str
    auth_token: str = field(repr=False)

    @classmethod
    def from_env(cls) -> TwilioCredentials | None:
        """None when either variable is missing, so the caller decides whether that's fatal."""
        sid, token = os.environ.get(ACCOUNT_SID_ENV), os.environ.get(AUTH_TOKEN_ENV)
        if not sid or not token:
            return None
        return cls(sid, token)


# --- The webhook signature ----------------------------------------------------------------------


def compute_signature(auth_token: str, url: str, params: Mapping[str, str]) -> str:
    """Twilio's signature: HMAC-SHA1 over the full URL followed by every POST parameter,
    sorted by name, as name then value with nothing between, keyed by the auth token."""
    data = url + "".join(name + params[name] for name in sorted(params))
    digest = hmac.new(auth_token.encode(), data.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def signature_valid(
    auth_token: str, url: str, params: Mapping[str, str], signature: str | None
) -> bool:
    """Check ``X-Twilio-Signature`` against the exact URL Twilio called. Twilio may have signed
    it with or without the default port, so both spellings are tried, as its own library does."""
    if not signature:
        return False
    for variant in _url_variants(url):
        expected = compute_signature(auth_token, variant, params)
        if hmac.compare_digest(expected.encode(), signature.encode()):
            return True
    return False


def _url_variants(url: str) -> list[str]:
    parts = urlsplit(url)
    default = _DEFAULT_PORTS.get(parts.scheme)
    host = parts.hostname
    if default is None or host is None or parts.port not in (None, default):
        return [url]
    other_netloc = host if parts.port else f"{host}:{default}"
    return [url, urlunsplit(parts._replace(netloc=other_netloc))]


# --- The REST client ----------------------------------------------------------------------------


@dataclass(frozen=True)
class TwilioMessage:
    """An inbound message as Twilio's Messages API lists it, for the catch-up job."""

    sid: str
    from_: str
    body: str
    num_media: int
    sent_at: datetime | None


class TwilioError(Exception):
    """A Twilio API call came back with an error status. Carries codes only, never content."""

    def __init__(self, http_status: int, code: int | None) -> None:
        super().__init__(f"twilio http {http_status} code {code}")
        self.http_status = http_status
        self.code = code


class TwilioClient:
    """The few Twilio REST calls the app makes. ``http`` is injectable so tests use a fake
    transport and never reach the network."""

    def __init__(
        self,
        credentials: TwilioCredentials,
        settings: Settings,
        http: httpx.AsyncClient | None = None,
    ) -> None:
        self._sid = credentials.account_sid
        self._http = http or httpx.AsyncClient(timeout=settings.twilio_http_timeout_seconds)
        self._auth = httpx.BasicAuth(credentials.account_sid, credentials.auth_token)
        self._page_size = settings.inbound_reconcile_page_size

    @property
    def _account(self) -> str:
        return f"{API_BASE}/2010-04-01/Accounts/{self._sid}"

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        response = await self._http.request(method, url, auth=self._auth, **kwargs)
        if response.is_error:
            raise TwilioError(response.status_code, _error_code(response))
        return response

    async def send_message(self, fields: Mapping[str, str]) -> str:
        """Send one message and return its SID."""
        response = await self._request("POST", f"{self._account}/Messages.json", data=fields)
        return str(response.json()["sid"])

    async def create_quick_reply(
        self, body: str, buttons: tuple[Button, ...], language: str
    ) -> str:
        """Make a quick-reply content item and return its SID (HX...). Session messages need
        no approval, so it can be sent straight away."""
        actions = [{"title": b.label, "id": b.id} for b in buttons]
        payload = {
            "friendly_name": f"quick_reply_{_short_hash(body, buttons)}",
            "language": language,
            "types": {
                "twilio/quick-reply": {"body": body, "actions": actions},
                "twilio/text": {"body": body},
            },
        }
        response = await self._request("POST", CONTENT_URL, json=payload)
        return str(response.json()["sid"])

    async def create_list_picker(
        self, body: str, button: str, rows: tuple[Button, ...], language: str
    ) -> str:
        """The same for a list to pick from. Twilio calls a row's title ``item``."""
        items = [{"item": r.label, "id": r.id} for r in rows]
        payload = {
            "friendly_name": f"list_picker_{_short_hash(body, rows)}",
            "language": language,
            "types": {
                "twilio/list-picker": {"body": body, "button": button, "items": items},
                "twilio/text": {"body": body},
            },
        }
        response = await self._request("POST", CONTENT_URL, json=payload)
        return str(response.json()["sid"])

    async def delete_content(self, content_sid: str) -> None:
        await self._request("DELETE", f"{CONTENT_URL}/{content_sid}")

    async def list_inbound(self, to: str, since: datetime) -> AsyncIterator[TwilioMessage]:
        """Inbound messages to our number sent at or after ``since``, following every page."""
        params: dict[str, str | int] | None = {
            "To": to,
            "DateSent>": since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "PageSize": self._page_size,
        }
        url: str | None = f"{self._account}/Messages.json"
        while url is not None:
            response = await self._request("GET", url, params=params)
            data = response.json()
            for item in data.get("messages", []):
                if item.get("direction") != "inbound":
                    continue
                message = _listed_message(item)
                if message.sent_at is None or message.sent_at >= since:
                    yield message
            next_uri = data.get("next_page_uri")
            url = f"{API_BASE}{next_uri}" if next_uri else None
            params = None  # the next page's URI carries its own query

    async def delete_media(self, message_sid: str) -> int:
        """Delete every photo or voice note attached to an inbound message, unread. Returns
        how many were deleted. One that's already gone (a 404) counts as done, so this can run
        again after a failure."""
        base = f"{self._account}/Messages/{message_sid}/Media"
        try:
            response = await self._request("GET", f"{base}.json")
        except TwilioError as error:
            if error.http_status == NOT_FOUND:
                return 0
            raise
        sids = [str(m["sid"]) for m in response.json().get("media_list", [])]
        deleted = 0
        for media_sid in sids:
            try:
                await self._request("DELETE", f"{base}/{media_sid}.json")
                deleted += 1
            except TwilioError as error:
                if error.http_status != NOT_FOUND:
                    raise
        return deleted


def _error_code(response: httpx.Response) -> int | None:
    try:
        code = response.json().get("code")
    except ValueError:
        return None
    return code if isinstance(code, int) else None


def _short_hash(body: str, buttons: tuple[Button, ...]) -> str:
    key = body + "".join(f"|{b.id}={b.label}" for b in buttons)
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def _listed_message(item: Mapping[str, Any]) -> TwilioMessage:
    raw = item.get("date_sent") or item.get("date_created")
    sent_at = parsedate_to_datetime(raw).astimezone(UTC) if raw else None
    return TwilioMessage(
        sid=str(item["sid"]),
        from_=str(item.get("from") or ""),
        body=str(item.get("body") or ""),
        num_media=int(item.get("num_media") or 0),
        sent_at=sent_at,
    )


# --- The real sender ----------------------------------------------------------------------------


class TwilioSender:
    """Sends free text, and quick replies when the step has buttons, inside the 24 h window.

    Templates never come here: on the sandbox they go to the simulated sender. Sends are spaced
    at least ``send_min_interval_seconds`` apart, the sandbox's limit. If Twilio refuses a quick
    reply once, every later one goes as text with the labels, so a sandbox that won't take our
    buttons costs one failed call, not one per message.

    A quick reply is a content item in the Twilio account, and the final read-back's holds the
    candidate's name and postcode. So each one is deleted ``quick_reply_keep_seconds`` after its
    send. Not at once: Twilio queues messages, and doesn't say when it reads the item.
    """

    name = "twilio"

    def __init__(self, client: TwilioClient, settings: Settings) -> None:
        self._client = client
        self._settings = settings
        self._lock = asyncio.Lock()
        self._since_last: Stopwatch | None = None
        self._deletions: set[asyncio.Task[None]] = set()
        self.quick_replies_refused = False
        self.lists_refused = False

    async def send(self, message: Outbound) -> SendResult:
        if message.template is not None:
            raise ValueError("TwilioSender sends session messages only; templates are simulated")
        async with self._lock:
            await self._wait_for_slot()
            try:
                return await self._send(message)
            finally:
                self._since_last = Stopwatch()

    async def _wait_for_slot(self) -> None:
        if self._since_last is None:
            return
        wait = self._settings.send_min_interval_seconds - self._since_last.elapsed()
        if wait > 0:
            await asyncio.sleep(wait)

    async def _send(self, message: Outbound) -> SendResult:
        if self._use_quick_reply(message):
            try:
                return await self._send_quick_reply(message)
            except TwilioError as error:
                self.quick_replies_refused = True
                log.warning("quick reply refused (http %s, code %s); sending buttons as text",
                            error.http_status, error.code)  # fmt: skip
        elif message.list_button and self._use_list(message, message.list_button):
            try:
                return await self._send_list(message, message.list_button)
            except TwilioError as error:
                self.lists_refused = True
                log.warning("list refused (http %s, code %s); sending numbered text",
                            error.http_status, error.code)  # fmt: skip
        return await self._send_text(message.to, _with_labels(message))

    def _use_quick_reply(self, message: Outbound) -> bool:
        buttons = message.buttons
        return (
            bool(buttons)
            and message.list_button is None
            and self._settings.interactive_messages_enabled
            and not self.quick_replies_refused
            and len(buttons) <= QUICK_REPLY_MAX_BUTTONS
            and all(len(b.label) <= QUICK_REPLY_MAX_TITLE for b in buttons)
            and len(message.text) <= QUICK_REPLY_MAX_BODY
        )

    def _use_list(self, message: Outbound, button: str) -> bool:
        rows = message.buttons
        return (
            bool(rows)
            and self._settings.interactive_messages_enabled
            and not self.lists_refused
            and len(button) <= LIST_MAX_BUTTON
            and len(rows) <= LIST_MAX_ROWS
            and all(len(r.label) <= LIST_MAX_TITLE for r in rows)
            and len(message.text) <= LIST_MAX_BODY
        )

    async def _send_quick_reply(self, message: Outbound) -> SendResult:
        content_sid = await self._client.create_quick_reply(
            message.text, message.buttons, self._settings.default_language
        )
        return await self._send_content(message, content_sid)

    async def _send_list(self, message: Outbound, button: str) -> SendResult:
        content_sid = await self._client.create_list_picker(
            message.text, button, message.buttons, self._settings.default_language
        )
        return await self._send_content(message, content_sid)

    async def _send_content(self, message: Outbound, content_sid: str) -> SendResult:
        deletion = asyncio.create_task(self._delete_content_later(content_sid))
        self._deletions.add(deletion)  # keep a reference, or the task can be collected
        deletion.add_done_callback(self._deletions.discard)
        fields = {
            "From": self._settings.twilio_whatsapp_from,
            "To": message.to,
            "ContentSid": content_sid,
        }
        sid = await self._client.send_message(fields)
        return SendResult(status="sent", sent_via=self.name, provider_id=sid)

    async def _delete_content_later(self, content_sid: str) -> None:
        await asyncio.sleep(self._settings.quick_reply_keep_seconds)
        try:
            await self._client.delete_content(content_sid)
        except Exception as exc:
            log.error("could not delete a quick reply's content: %s", type(exc).__name__)

    async def _send_text(self, to: str, body: str) -> SendResult:
        fields = {"From": self._settings.twilio_whatsapp_from, "To": to, "Body": body}
        try:
            sid = await self._client.send_message(fields)
        except TwilioError as error:
            code = error.code if error.code is not None else error.http_status
            log.warning("twilio send failed: twilio_%s", code)
            return SendResult(status="failed", sent_via=self.name, error=f"twilio_{code}")
        return SendResult(status="sent", sent_via=self.name, provider_id=sid)


def _with_labels(message: Outbound) -> str:
    """The text fallback for buttons: the labels on their own line, so a candidate can type
    one back. Typed answers are always read, so this works on any step."""
    if not message.buttons or message.list_button:  # a list's text already numbers its rows
        return message.text
    return message.text + "\n\n" + " / ".join(b.label for b in message.buttons)
