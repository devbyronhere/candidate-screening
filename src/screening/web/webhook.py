"""The Twilio WhatsApp webhook (docs/decisions/twilio-webhook-ack-then-reply.md).

    POST /twilio/whatsapp ─► signature check ──bad──► 403, nothing stored, no body logged
                                  │ good
                                  ▼
                           store by MessageSid ──seen before──► 200, nothing else
                                  │ new
                                  ▼
                           200 with empty TwiML at once; the turn runs in the background
                           and replies through the REST API

Twilio gives up after 15 seconds, and a turn can take up to ``turn_budget_seconds``, so the
reply never rides on this response. The route is outside the portal login and the CSRF check:
Twilio's signature is what proves the call is real (logging-security-privacy.md).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from fastapi import APIRouter, Request
from starlette.responses import PlainTextResponse, Response

from screening.inbound import InboundProcessor, parse_webhook
from screening.twilio_api import SIGNATURE_HEADER, signature_valid

log = logging.getLogger(__name__)

WEBHOOK_PATH = "/twilio/whatsapp"
EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'

router = APIRouter()


@dataclass(frozen=True)
class Webhook:
    """What the route needs: the auth token for the signature, and the processor."""

    auth_token: str = field(repr=False)
    processor: InboundProcessor
    public_base_url: str | None = None


def public_url(request: Request, base: str | None) -> str:
    """The URL Twilio called, which is what it signed. Behind a proxy, uvicorn's proxy headers
    give the public scheme and host; ``public_base_url`` overrides them if a proxy rewrites the
    host."""
    if base is None:
        return str(request.url)
    query = f"?{request.url.query}" if request.url.query else ""
    return f"{base}{request.url.path}{query}"


def _twiml() -> Response:
    return Response(EMPTY_TWIML, media_type="application/xml")


@router.post(WEBHOOK_PATH, include_in_schema=False)
async def whatsapp_inbound(request: Request) -> Response:
    webhook: Webhook | None = getattr(request.app.state, "webhook", None)
    if webhook is None:
        return PlainTextResponse("The WhatsApp webhook is not configured on this server.", 503)

    form = await request.form()
    params = {name: value for name, value in form.items() if isinstance(value, str)}
    url = public_url(request, webhook.public_base_url)
    if not signature_valid(webhook.auth_token, url, params, request.headers.get(SIGNATURE_HEADER)):
        log.warning("twilio webhook refused: signature check failed for path %s", url_path(url))
        return PlainTextResponse("Invalid signature.", 403)

    parsed = parse_webhook(params)
    if parsed is None:
        return _twiml()
    ours = webhook.processor.settings.twilio_whatsapp_from
    if params.get("To") not in (None, ours):
        # Our own number, not the candidate's, so it's safe to log. Replies go from ``ours``.
        log.warning("inbound To %s is not twilio_whatsapp_from %s: replies will fail until "
                    "config/twilio.yaml matches", params.get("To"), ours)  # fmt: skip
    message_id = webhook.processor.store(parsed)
    if message_id is None:
        log.info("twilio webhook: message already stored, nothing to do")
        return _twiml()
    webhook.processor.start(message_id, parsed)
    return _twiml()


def url_path(url: str) -> str:
    """Only the path goes in logs, never the query, which a misconfigured URL could fill."""
    return url.split("?", 1)[0]
