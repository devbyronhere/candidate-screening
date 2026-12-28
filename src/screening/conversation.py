"""One incoming WhatsApp message, from storing it to sending the reply. No HTTP here: the webhook
acknowledges Twilio and then calls ``handle_inbound``
(docs/decisions/twilio-webhook-ack-then-reply.md).

Three short transactions, so SQLite is never locked while the model thinks:

    (a) store ──► get or create the candidate, store the message once per Twilio SID,
                  read the history                                              commit
    (b) turn  ──► run_turn, no transaction open; a slow turn sends the holding
                  message and stores it in its own transaction
    (c) save  ──► send the reply, then store the state, the reply, the trace, the
                  spend check and a fresh nudge plan                            commit

Turns for one phone run one at a time (``phone_lock``), so two quick messages can't both
read the same state and overwrite each other. The scheduler takes the same lock before it
nudges, so a nudge never lands in the middle of a turn.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from weakref import WeakValueDictionary

from sqlalchemy.engine import Engine

from screening.agent.gateway import ModelGateway
from screening.agent.machine import Inbound
from screening.agent.nudges import plan_nudges, returning_after_silence
from screening.agent.state import CandidateState
from screening.agent.turn import HistoryMessage, run_turn
from screening.clock import Clock
from screening.db import session_scope
from screening.llm.prompts import PROMPT_VERSION
from screening.sending import Outbound, Senders, SendResult, send_safely
from screening.settings import Settings
from screening.store import candidates as store
from screening.store import due

# One lock per phone, dropped once nobody holds or waits on it. In-process only: the app runs
# as a single instance (docs/decisions/scheduler-in-app-due-items.md), and the webhook
# decision covers what replaces this when there is more than one.
_phone_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


def phone_lock(phone: str) -> asyncio.Lock:
    lock = _phone_locks.get(phone)
    if lock is None:
        lock = asyncio.Lock()
        _phone_locks[phone] = lock
    return lock


@dataclass(frozen=True)
class InboundResult:
    candidate_id: int
    reply: str
    send: SendResult
    # Quick-reply labels for the step. The sender sends text only for now, so they are
    # returned for the caller and not added to the text.
    buttons: list[str] = field(default_factory=list)
    step_id: str | None = None
    stalled: bool = False
    holding_sent: bool = False


@dataclass(frozen=True)
class _Stored:
    candidate_id: int
    message_id: int
    state: CandidateState
    history: list[HistoryMessage]
    previous_inbound_at: datetime | None


async def handle_inbound(
    engine: Engine,
    *,
    phone: str,
    inbound: Inbound,
    twilio_sid: str | None,
    gateway: ModelGateway,
    senders: Senders,
    settings: Settings,
    clock: Clock,
) -> InboundResult | None:
    """Run one turn for a message. None means this Twilio message was already handled."""
    async with phone_lock(phone):
        stored = _store_inbound(engine, phone, inbound, twilio_sid, settings, clock)
        if stored is None:
            return None
        holding_sent = False

        async def on_slow(text: str) -> None:
            nonlocal holding_sent
            holding_sent = True
            await _send_and_record(engine, stored.candidate_id, phone, text, senders, clock)

        result = await run_turn(
            stored.state,
            inbound,
            stored.history,
            gateway,
            settings,
            clock,
            returning=returning_after_silence(stored.previous_inbound_at, clock.now(), settings),
            on_slow=on_slow,
        )

        # They just wrote, so the window is open and free text can go.
        outbound = Outbound(to=phone, text=result.text)
        sender = senders.pick(outbound, window_open=True)
        assert sender is not None, "a free-text reply inside the window always has a sender"
        sent = await send_safely(sender, outbound)

        with session_scope(engine) as session:
            row = store.get_candidate(session, stored.candidate_id)
            if not result.stalled:
                store.save_state(session, row, result.state, clock)
            store.record_outbound(session, row, result.text, clock,
                                  sent_via=sent.sent_via, status=sent.status)  # fmt: skip
            store.save_trace(session, row, result, step_before=stored.state.last_step,
                             prompt_version=PROMPT_VERSION, message_id=stored.message_id,
                             clock=clock)  # fmt: skip
            # Over the spend limit: flag it for a recruiter once, and carry on talking.
            store.check_cost_limit(session, row, settings, clock)
            # Every message opens a new window, stalled or not, so the plan starts again.
            assert row.last_inbound_at is not None
            plan = plan_nudges(result.state, row.last_inbound_at, settings)
            due.replace_nudges(session, stored.candidate_id, plan, row.last_inbound_at)

        return InboundResult(
            candidate_id=stored.candidate_id,
            reply=result.text,
            send=sent,
            buttons=result.buttons,
            step_id=result.step.id if result.step else None,
            stalled=result.stalled,
            holding_sent=holding_sent,
        )


def _store_inbound(
    engine: Engine,
    phone: str,
    inbound: Inbound,
    twilio_sid: str | None,
    settings: Settings,
    clock: Clock,
) -> _Stored | None:
    with session_scope(engine) as session:
        row, state = store.get_or_create(session, phone, settings, clock)
        assert row.id is not None
        previous = row.last_inbound_at
        # Read before storing the new message: run_turn adds the new message itself.
        history = store.history(session, row.id, settings.chat_history_max_messages)
        message = store.record_inbound(
            session, row, inbound.text, clock, twilio_sid=twilio_sid, button_id=inbound.button_id
        )
        if message is None:
            return None
        session.flush()
        assert message.id is not None
        return _Stored(row.id, message.id, state, history, previous)


async def _send_and_record(
    engine: Engine, candidate_id: int, phone: str, text: str, senders: Senders, clock: Clock
) -> None:
    sent = await send_safely(senders.text, Outbound(to=phone, text=text))
    with session_scope(engine) as session:
        row = store.get_candidate(session, candidate_id)
        store.record_outbound(session, row, text, clock, sent_via=sent.sent_via,
                              status=sent.status)  # fmt: skip
