"""The last check before anything is sent: no message with an unfilled placeholder goes out
(docs/decisions/reply-checks-and-allowed-facts.md, "The last line")."""

from __future__ import annotations

import ast
import logging
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from sqlmodel import Session

import screening.conversation as conversation
from fakes import FakeGateway
from screening.agent.machine import Inbound
from screening.agent.state import CandidateState
from screening.agent.wording import safe_text
from screening.clock import FixedClock
from screening.conversation import handle_inbound
from screening.sending import (
    Button,
    Outbound,
    RecordingSender,
    Senders,
    SimulatedTemplateSender,
    send_safely,
)
from screening.settings import REPO_ROOT
from screening.store import candidates as store

SAFE = "Gracias. Un recruiter te escribirá."


@pytest.mark.parametrize("text", ["Sube todo aquí: {upload_link}", "{name}, hola", "a {x} b"])
async def test_an_unfilled_placeholder_is_never_sent(text, caplog):
    sender = RecordingSender()
    message = Outbound(to="whatsapp:+34600000031", text=text, buttons=(Button("yes", "Sí"),))
    with caplog.at_level(logging.ERROR):
        delivery = await send_safely(sender, message, is_sample=False, safe_text=SAFE)
    assert delivery.blocked
    assert (delivery.text, sender.sent[0].text) == (SAFE, SAFE)
    assert sender.sent[0].buttons == ()
    assert "unfilled placeholder" in caplog.text
    assert text not in caplog.text


async def test_an_ordinary_message_goes_out_as_it_is():
    sender = RecordingSender()
    message = Outbound(to="whatsapp:+34600000031", text="¿Todo bien? {} {2} :{")
    delivery = await send_safely(sender, message, is_sample=False, safe_text=SAFE)
    assert (delivery.text, delivery.blocked) == (message.text, False)
    assert sender.sent == [message]


@pytest.mark.parametrize(("language", "country"), [("es", "ES"), ("es", "MX"), ("en", "ES")])
def test_the_safe_wording_is_safe(language, country):
    state = CandidateState(phone="+34600000031", country=country, language=language)
    assert "{" not in safe_text(state)
    assert ("reclutador" if language == "es" else "recruiter") in safe_text(state)


async def test_a_blocked_reply_is_stored_as_sent_and_flagged(engine, settings, monkeypatch):
    real = conversation.run_turn

    async def leaky(*args, **kwargs):
        return replace(await real(*args, **kwargs), text="Tu enlace: {upload_link}")

    monkeypatch.setattr(conversation, "run_turn", leaky)
    sender = RecordingSender()
    senders = Senders(text=sender, template=SimulatedTemplateSender(settings))
    result = await handle_inbound(
        engine, phone="whatsapp:+34600000031", inbound=Inbound(text="hola"), twilio_sid="SM1",
        gateway=FakeGateway(), senders=senders, settings=settings,
        clock=FixedClock(datetime(2027, 1, 13, 10, 0, tzinfo=UTC)),
    )  # fmt: skip
    assert result is not None
    assert "{" not in result.reply
    assert sender.sent[0].text == result.reply
    with Session(engine) as session:
        assert [m.body for m in store.transcript(session, result.candidate_id)] == [
            "hola", result.reply,
        ]  # fmt: skip
        # The wording promises a recruiter, so they get told.
        assert store.BLOCKED_FLAG in store.load_state(session, result.candidate_id).flags


def test_every_send_goes_through_the_check():
    """Nothing else in the app calls a sender's ``send`` itself."""
    for path in (REPO_ROOT / "src" / "screening").rglob("*.py"):
        if path.parent.name == "evals":  # its scripted player has a ``send`` of its own
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        direct = [
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "send"
        ]
        assert len(direct) == (1 if path.name == "sending.py" else 0), f"{path.name}: {direct}"
