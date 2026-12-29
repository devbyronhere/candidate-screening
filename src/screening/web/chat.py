"""The demo web chat, standing in for WhatsApp
(docs/decisions/sender-interface-and-simulated-templates.md).

    /chat ─► pick Spain or Mexico ─► a new candidate with a random address ─► /chat/{key}

    a message or a tap ─► InboundProcessor, the same path a WhatsApp message takes
    the open page      ─► asks for the stored transcript every web_chat_poll_seconds

Only the way in and out differs from WhatsApp: the turns, checks, nudges and summary are the same
code. Every page is behind the portal login, so strangers can't spend Claude credit. The key in the
address picks one candidate, and everything shown or sent goes through it.
"""

from __future__ import annotations

import logging
import re
from datetime import timedelta
from typing import Annotated, Any, cast, get_args

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from starlette.responses import RedirectResponse, Response

from screening.agent.machine import Inbound
from screening.agent.state import CandidateState
from screening.db import Session, session_scope
from screening.inbound import InboundProcessor, ParsedInbound
from screening.models import Candidate, Message
from screening.sending import WEB_ADDRESS_PREFIX
from screening.store import candidates as store
from screening.store import uploads
from screening.upload_token import HIDDEN_LINK
from screening.vocab import WEB_CHAT, Country
from screening.web.context import Portal, get_portal, render
from screening.web.labels import chat_time

log = logging.getLogger(__name__)

CHAT_PATH = "/chat"
CHATS_COUNTED_OVER = timedelta(days=1)
# Made by the page for each message it sends, and sent again with a retry, so a double click or a
# resend is the same message.
_MESSAGE_KEY_RE = re.compile(r"[0-9a-f]{32}")
_NO_STORE = {"Cache-Control": "no-store, private"}

router = APIRouter(prefix=CHAT_PATH)
PortalDep = Annotated[Portal, Depends(get_portal)]


def chat_url(candidate: Candidate) -> str | None:
    """The candidate's chat page, or None for someone who isn't on the web chat."""
    if candidate.channel != WEB_CHAT:
        return None
    return f"{CHAT_PATH}/{candidate.phone.removeprefix(WEB_ADDRESS_PREFIX)}"


def _processor(request: Request) -> InboundProcessor:
    processor: InboundProcessor | None = request.app.state.web_chat
    if processor is None:
        raise HTTPException(status_code=503, detail="The web chat is off on this server")
    return processor


ProcessorDep = Annotated[InboundProcessor, Depends(_processor)]


def _find(session: Session, key: str) -> Candidate:
    candidate = store.find_web_chat(session, key)
    if candidate is None:
        raise HTTPException(status_code=404, detail="No such chat")
    return candidate


@router.get("")
def start_page(request: Request, portal: PortalDep, processor: ProcessorDep) -> Response:
    return render(request, portal, "chat_start.html", {"problem": None})


@router.post("")
async def start_chat(
    request: Request,
    portal: PortalDep,
    processor: ProcessorDep,
    country: Annotated[str, Form()] = "",
) -> Response:
    """No await in here, so two starts at once can't both take the last place of the day."""
    settings = portal.settings
    if country not in get_args(Country):
        context = {"problem": "Pick Spain or Mexico first."}
        return render(request, portal, "chat_start.html", context, status_code=422)
    with session_scope(portal.engine) as session:
        since = portal.clock.now() - CHATS_COUNTED_OVER
        if store.web_chats_since(session, since) >= settings.web_chats_per_day:
            context = {
                "problem": f"That's {settings.web_chats_per_day} new chats in 24 hours, the most "
                "this demo allows. Chats already started still work."
            }
            return render(request, portal, "chat_start.html", context, status_code=429)
        chosen = cast("Country", country)  # it's one of them, checked above
        candidate = store.start_web_chat(session, chosen, settings, portal.clock)
        url = chat_url(candidate)
    assert url is not None
    return RedirectResponse(url, status_code=303)


@router.get("/{key}")
def chat_page(request: Request, portal: PortalDep, processor: ProcessorDep, key: str) -> Response:
    context = _thread(portal, processor, key) | {
        "poll_ms": round(portal.settings.web_chat_poll_seconds * 1000),
        "max_chars": portal.settings.web_chat_message_max_chars,
    }
    return render(request, portal, "chat.html", context, headers=_NO_STORE)


@router.get("/{key}/messages")
def messages(request: Request, portal: PortalDep, processor: ProcessorDep, key: str) -> Response:
    """Just the messages, for the open page to swap in."""
    return render(
        request, portal, "_chat_thread.html", _thread(portal, processor, key), headers=_NO_STORE
    )


@router.post("/{key}/messages")
async def send(
    request: Request,
    portal: PortalDep,
    processor: ProcessorDep,
    key: str,
    message_key: Annotated[str, Form()],
    text: Annotated[str, Form()] = "",
    button: Annotated[str, Form()] = "",
) -> Response:
    """What the candidate typed or tapped. It's stored and answered in the background, so this
    comes back at once. No await in here, as in the WhatsApp webhook."""
    if _MESSAGE_KEY_RE.fullmatch(message_key) is None:
        raise HTTPException(status_code=422, detail="Reload the page and try again")
    if len(text) > portal.settings.web_chat_message_max_chars:
        raise HTTPException(status_code=413, detail="That message is too long")
    with session_scope(portal.engine) as session:
        candidate = _find(session, key)
        address, candidate_id = candidate.phone, candidate.id
        assert candidate_id is not None
        if button:
            text = _label(store.transcript(session, candidate_id), button)
    if not text.strip():
        raise HTTPException(status_code=422, detail="Write a message first")
    parsed = ParsedInbound(
        sid=f"{WEB_ADDRESS_PREFIX}{candidate_id}:{message_key}",  # never another chat's message
        phone=address,
        inbound=Inbound(text=text, button_id=button or None),
    )
    message_id = processor.store(parsed)
    if message_id is not None:  # None for a message we already have
        processor.start(message_id, parsed)
    return render(
        request, portal, "_chat_thread.html", _thread(portal, processor, key), headers=_NO_STORE
    )


def _label(transcript: list[Message], button: str) -> str:
    """The words on a button we sent in this chat. WhatsApp sends a tap back with its label too."""
    for message in reversed(transcript):
        for sent in message.buttons or []:
            if sent["id"] == button:
                return sent["label"]
    raise HTTPException(status_code=422, detail="That button isn't in this chat")


def _thread(portal: Portal, processor: InboundProcessor, key: str) -> dict[str, Any]:
    with session_scope(portal.engine) as session:
        candidate = _find(session, key)
        assert candidate.id is not None
        link_url = uploads.last_link_url(session, candidate.id, portal.settings)
        rows = store.transcript(session, candidate.id)
        shown = [
            {
                "mine": m.direction == "in",
                "body": store.shown(m),
                "time": chat_time(m.created_at, candidate.country, portal.settings),
                "simulated": m.status == "simulated",
                "failed": m.status == "failed",
            }
            for m in rows
        ]
        state = CandidateState.model_validate(candidate.state)
        candidate_id, country, language = candidate.id, candidate.country, candidate.language
    return {
        "key": key,
        "candidate_id": candidate_id,
        "country": country,
        "language": language,
        "messages": shown,
        "buttons": _open_buttons(rows),
        "hidden_link": HIDDEN_LINK,
        "link_url": link_url,
        "typing": processor.is_answering(m.id for m in rows),
        "stopped": state.progress.opted_out,
    }


def _open_buttons(rows: list[Message]) -> list[dict[str, str]]:
    """The quick replies to show: those of our last message that had any, until they write."""
    for message in reversed(rows):
        if message.direction == "in":
            return []
        if message.buttons:
            return message.buttons
    return []
