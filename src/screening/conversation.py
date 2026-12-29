"""One incoming WhatsApp message, from storing it to sending the reply. No HTTP here: the webhook
stores the message with ``store_inbound``, acknowledges Twilio, then runs ``run_stored_turn`` on
the stored message id in the background (docs/decisions/twilio-webhook-ack-then-reply.md).
``handle_inbound`` does both in one call, for evals and tests.

Three short transactions, so SQLite is never locked while the model thinks:

    (a) store ──► get or create the candidate, store the message once per Twilio SID  commit
    (b) turn  ──► read the state and the history before this message, then run_turn
                  with no transaction open; a slow turn sends the holding message and
                  stores it in its own transaction
    (c) save  ──► send the reply, then store the state, the reply, the trace, the
                  spend check and a fresh nudge plan                                  commit

Turns for one phone run one at a time (``phone_lock``), so two quick messages can't both
read the same state and overwrite each other. The scheduler takes the same lock before it
nudges, so a nudge never lands in the middle of a turn. A message whose turn already ran (it
has a trace) is skipped, so running the same stored id twice sends nothing twice.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import cast
from weakref import WeakValueDictionary

from sqlalchemy.engine import Engine

from screening import stall_retry
from screening.after_outcome import follow_up
from screening.agent.common_answers import asks_to_stop
from screening.agent.gateway import ModelGateway
from screening.agent.machine import Inbound, record_opt_out
from screening.agent.nudges import plan_nudges, returning_after_silence
from screening.agent.state import CandidateState, Gate
from screening.agent.steps import CONFIRM_STEPS, Step
from screening.agent.turn import HistoryMessage, TurnResult, run_turn
from screening.agent.wording import safe_text
from screening.call_desk import DatabaseCallDesk
from screening.clock import Clock
from screening.db import Session, session_scope
from screening.llm.prompts import PROMPT_VERSION
from screening.models import Candidate
from screening.sending import Button, Delivery, Outbound, Senders, SendResult, send_safely
from screening.settings import Settings
from screening.store import candidates as store
from screening.store import due, uploads
from screening.store.outcome_changes import held_gates, log_changed_outcome
from screening.vocab import MediaKind

log = logging.getLogger(__name__)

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
    # Quick-reply labels for the step, in the order of its options. The sender gets them with
    # their ids as buttons.
    buttons: list[str] = field(default_factory=list)
    step_id: str | None = None
    step_kind: str | None = None
    reask_reason: str | None = None
    stalled: bool = False
    holding_sent: bool = False


@dataclass(frozen=True)
class _Loaded:
    candidate_id: int
    phone: str
    channel: str
    is_sample: bool
    inbound: Inbound
    state: CandidateState
    history: list[HistoryMessage]
    previous_inbound_at: datetime | None
    held: frozenset[Gate]
    missed: dict[int, str]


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
    """Store a message and run its turn. None means this Twilio message was already handled."""
    message_id = store_inbound(
        engine, phone=phone, inbound=inbound, twilio_sid=twilio_sid, settings=settings,
        clock=clock,
    )  # fmt: skip
    if message_id is None:
        return None
    return await run_stored_turn(
        engine, message_id, gateway=gateway, senders=senders, settings=settings, clock=clock
    )


def store_inbound(
    engine: Engine,
    *,
    phone: str,
    inbound: Inbound,
    twilio_sid: str | None,
    settings: Settings,
    clock: Clock,
    sent_at: datetime | None = None,
) -> int | None:
    """Store a message once per Twilio SID and return its id; None if it was already stored.
    ``sent_at`` is when a message the catch-up job found was really sent.
    Synchronous with no awaits, so two webhook calls in one event loop can't interleave here."""
    with session_scope(engine) as session:
        row, _ = store.get_or_create(session, phone, settings, clock)
        message = store.record_inbound(
            session, row, inbound.text, clock, twilio_sid=twilio_sid,
            button_id=inbound.button_id, pin=inbound.pin, media_count=inbound.media_count,
            attachment=inbound.attachment, sent_at=sent_at,
        )  # fmt: skip
        if message is None:
            return None
        if asks_to_stop(message.body):
            _save_opt_out(session, row, settings, clock)
        session.flush()
        assert message.id is not None
        return message.id


def _save_opt_out(session: Session, row: Candidate, settings: Settings, clock: Clock) -> None:
    """A clear STOP is saved with the message itself, before any turn runs. So it holds if the turn
    fails, the app restarts, or it's found too late to answer."""
    state = CandidateState.model_validate(row.state)
    if state.progress.opted_out:
        return
    before = state.model_copy(deep=True)
    record_opt_out(state)
    store.save_state(session, row, state, settings, clock)
    store.log_event(session, clock, "candidate", store.OPTED_OUT, row.id)
    log_changed_outcome(session, row, before, state, clock)
    assert row.id is not None
    # Closed rather than deleted: one can be going out right now, and its send still gets recorded.
    for item in due.pending_for(session, row.id):
        if item.kind in (due.NUDGE, due.STALL_RETRY):
            due.mark_done(session, item, clock.now(), "opted_out")


async def run_stored_turn(
    engine: Engine,
    message_id: int,
    *,
    gateway: ModelGateway,
    senders: Senders,
    settings: Settings,
    clock: Clock,
    retry_item_id: int | None = None,
) -> InboundResult | None:
    """Run the turn for a stored message: a plain function on an id, so it can become a queue
    task later. None means its turn already ran.

    ``retry_item_id`` is a stall_retry row (see ``screening.stall_retry``): no holding message,
    the reply opens with "perdona la espera", and a retry that stalls again sends nothing, except
    one "a recruiter will message you" line when it was the last.

    A turn that raises is retried like a stalled one, then the error carries on to the caller."""
    try:
        return await _run_locked(
            engine, message_id, gateway=gateway, senders=senders, settings=settings, clock=clock,
            retry_item_id=retry_item_id,
        )  # fmt: skip
    except Exception:
        await _retry_later(engine, message_id, senders, settings, clock, retry_item_id)
        raise


async def _retry_later(
    engine: Engine,
    message_id: int,
    senders: Senders,
    settings: Settings,
    clock: Clock,
    retry_item_id: int | None,
) -> None:
    try:
        with session_scope(engine) as session:
            message = store.get_message(session, message_id)
            tell = stall_retry.after_crash(session, message_id, retry_item_id, settings, clock)
            row = store.get_candidate(session, message.candidate_id)
            assert row.id is not None
            candidate_id, phone = row.id, row.phone
            state = CandidateState.model_validate(row.state)
            text = stall_retry.gave_up_text(session, candidate_id, state) if tell else None
        if text is not None:
            await _send_and_record(engine, candidate_id, phone, state, text, senders, clock)
    except Exception as exc:
        # The database itself may be what's broken. The caller raises the first error.
        log.error("could not queue a retry for message %s: %s", message_id, type(exc).__name__)


async def _run_locked(
    engine: Engine,
    message_id: int,
    *,
    gateway: ModelGateway,
    senders: Senders,
    settings: Settings,
    clock: Clock,
    retry_item_id: int | None,
) -> InboundResult | None:
    with session_scope(engine) as session:
        message = store.get_message(session, message_id)
        phone = store.get_candidate(session, message.candidate_id).phone
    async with phone_lock(phone):
        loaded = _load(engine, message_id, settings, retry_item_id, clock)
        if loaded is None:
            return None
        holding_sent = False

        async def on_slow(text: str) -> None:
            nonlocal holding_sent
            holding_sent = True
            await _send_and_record(engine, loaded.candidate_id, phone, loaded.state, text, senders,
                                   clock)  # fmt: skip

        with session_scope(engine) as session:
            link = uploads.link_for(session, loaded.candidate_id, settings, clock)
            uploaded = uploads.uploaded_kinds(session, loaded.candidate_id, loaded.state.country)
        link_url = uploads.link_url(link, settings) if link else None
        result = await run_turn(
            loaded.state,
            loaded.inbound,
            loaded.history,
            gateway,
            settings,
            clock,
            upload_link=link_url,
            uploaded=uploaded,
            desk=DatabaseCallDesk(engine, loaded.candidate_id, settings, clock),
            returning=returning_after_silence(loaded.previous_inbound_at, clock.now(), settings),
            held=loaded.held,
            missed=loaded.missed,
            on_slow=None if retry_item_id is not None else on_slow,
        )
        follow_up(engine, loaded.candidate_id, loaded.state, loaded.inbound, result, settings,
                  retried=retry_item_id is not None)  # fmt: skip

        text = result.text
        if retry_item_id is not None and not result.stalled:
            text = stall_retry.resume_text(result, text)
        if link and link_url and link_url in text:
            # Before the send, so the link works the moment they read it.
            with session_scope(engine) as session:
                uploads.keep_link(session, link, settings, clock)
        sent: Delivery | None = None
        # STOP can arrive while this turn runs. Its own turn is next and says goodbye, so this
        # reply is dropped.
        stopped = not loaded.state.progress.opted_out and _opted_out(engine, loaded.candidate_id)
        if not (result.silent or stopped) and (retry_item_id is None or not result.stalled):
            # The window is open: they just wrote, or the retry checked it.
            outbound = Outbound(to=phone, text=text,
                                buttons=step_buttons(result.step, result.buttons))  # fmt: skip
            sender = senders.pick(outbound, window_open=True, channel=loaded.channel)
            assert sender is not None, "a free-text reply inside the window always has a sender"
            sent = await send_safely(sender, outbound, is_sample=loaded.is_sample,
                                     safe_text=safe_text(result.state))  # fmt: skip

        with session_scope(engine) as session:
            row = store.get_candidate(session, loaded.candidate_id)
            message = store.get_message(session, message_id)
            before = loaded.state
            if CandidateState.model_validate(row.state).progress.opted_out:
                record_opt_out(result.state)  # kept, even if it was stored after this turn began
                # Logged when it was stored, so it isn't news now.
                before = before.model_copy(deep=True)
                before.progress.opted_out = True
            tell_we_gave_up = stall_retry.before_save(
                session, row, result, message_id=message_id, retry_item_id=retry_item_id,
                send_status=sent.result.status if sent else None, settings=settings, clock=clock,
            )  # fmt: skip
            if not result.stalled:
                if not _same_question(loaded.state, result):
                    # Anything stored by now was written before they could read this question.
                    newest = store.newest_message_id(session, loaded.candidate_id)
                    result.state.progress.asked_after_message = newest
                if stopped:
                    result.state.progress.goodbye_sent = False  # dropped, so STOP's turn says it
                result.state.progress.read_up_to = message_id
                store.save_state(session, row, result.state, settings, clock)
                if result.state.progress.opted_out and not before.progress.opted_out:
                    # In their own words, so Claude read it. A clear STOP is logged when stored.
                    store.log_event(session, clock, "candidate", store.OPTED_OUT, row.id)
                if len(result.state.progress.never_read) > len(before.progress.never_read):
                    store.log_event(session, clock, "agent", "missed_message_given_up", row.id,
                                    {"tries": settings.missed_message_max_tries})  # fmt: skip
                log_changed_outcome(session, row, before, result.state, clock)
                uploads.close_if_complete(session, loaded.candidate_id, result.state, settings,
                                          clock)  # fmt: skip
                store.forget_pins(session, message)
            if sent is not None:
                store.record_delivery(session, row, sent, clock)
            store.save_trace(session, row, result, step_before=loaded.state.last_step,
                             prompt_version=PROMPT_VERSION, message_id=message_id,
                             clock=clock)  # fmt: skip
            # Over the spend limit: flag it for a recruiter once, and carry on talking.
            store.check_cost_limit(session, row, settings, clock)
            # Every message opens a new window, so the plan starts again. A stalled turn gets
            # none: the candidate is waiting on us, and its retries answer them.
            assert row.last_inbound_at is not None
            plan = [] if result.stalled else plan_nudges(result.state, row.last_inbound_at,
                                                         settings, clock.now())  # fmt: skip
            due.replace_nudges(session, loaded.candidate_id, plan, row.last_inbound_at)

        if tell_we_gave_up:  # after the commit, so it can be lost in a crash but never doubled
            with session_scope(engine) as session:
                gave_up = stall_retry.gave_up_text(session, loaded.candidate_id, loaded.state)
            await _send_and_record(engine, loaded.candidate_id, phone, loaded.state, gave_up,
                                   senders, clock)  # fmt: skip
        if sent is None:
            return None
        return InboundResult(
            candidate_id=loaded.candidate_id,
            reply=sent.text,
            send=sent.result,
            buttons=[] if sent.blocked else result.buttons,
            step_id=result.step.id if result.step else None,
            step_kind=result.step.kind if result.step else None,
            reask_reason=result.step.reask_reason if result.step else None,
            stalled=result.stalled,
            holding_sent=holding_sent,
        )


def _load(
    engine: Engine, message_id: int, settings: Settings, retry_item_id: int | None, clock: Clock
) -> _Loaded | None:
    """Read what the turn needs, fresh, once the lock is held."""
    with session_scope(engine) as session:
        message = store.get_message(session, message_id)
        if retry_item_id is not None and not stall_retry.retry_wanted(
            session, retry_item_id, message, settings, clock
        ):
            return None
        if store.turn_ran(session, message_id):
            return None
        row = store.get_candidate(session, message.candidate_id)
        assert row.id is not None
        pin = (
            (message.latitude, message.longitude)
            if message.latitude is not None and message.longitude is not None
            else None
        )
        media_kind = message.attachment if message.media_count else None
        state = CandidateState.model_validate(row.state)
        early = store.sent_before_question(
            session, message, state.progress.asked_after_message or 0
        )
        inbound = Inbound(text=message.body, button_id=message.button_id, pin=pin,
                          media_count=message.media_count,
                          media_kind=cast("MediaKind | None", media_kind),
                          before_question=early)  # fmt: skip
        return _Loaded(
            candidate_id=row.id,
            phone=row.phone,
            channel=row.channel,
            is_sample=row.is_sample,
            inbound=inbound,
            state=state,
            history=store.history_before(session, message, settings.chat_history_max_messages),
            previous_inbound_at=store.inbound_before(session, message),
            held=held_gates(session, row),
            missed=store.missed_before(session, message, state.progress),
        )


def _same_question(before: CandidateState, result: TurnResult) -> bool:
    """Whether we only repeated the question they already had ("¿cuánto pagan?" got an answer and
    the question again), so a "sí" already on its way still answers it. Not when the message
    changed anything, since the same step can then mean something else (the right to work in
    another country, a read-back with a new value)."""
    step, applied = result.step, result.applied
    return (
        step is not None
        and applied is not None
        and step.id == before.last_step
        and step.id not in CONFIRM_STEPS
        and step.id != "booking"  # the list can hold other times now
        and step.kind != "clarify"
        and step.reask_reason is None
        and not applied.learned
        and not applied.country_changed
    )


def step_buttons(step: Step | None, labels: Sequence[str]) -> tuple[Button, ...]:
    """Pair each label with its step and option id ("confirm:yes"), which comes back as the tap's
    ButtonPayload. The step is there because old buttons stay on screen: a late tap on one mustn't
    answer whatever we asked since."""
    if step is None or len(step.options) != len(labels):
        return ()
    pairs = zip(step.options, labels, strict=True)
    return tuple(Button(id=f"{step.id}:{option}", label=label) for option, label in pairs)


def _opted_out(engine: Engine, candidate_id: int) -> bool:
    with session_scope(engine) as session:
        row = store.get_candidate(session, candidate_id)
        return CandidateState.model_validate(row.state).progress.opted_out


async def _send_and_record(
    engine: Engine,
    candidate_id: int,
    phone: str,
    state: CandidateState,
    text: str,
    senders: Senders,
    clock: Clock,
) -> None:
    """Send a line that isn't a turn's reply ("one moment", "a recruiter will message you").
    Never to someone who opted out, even a second ago."""
    if _opted_out(engine, candidate_id):
        return
    outbound = Outbound(to=phone, text=text)
    with session_scope(engine) as session:
        row = store.get_candidate(session, candidate_id)
        channel, is_sample = row.channel, row.is_sample
    sender = senders.pick(outbound, window_open=True, channel=channel)
    assert sender is not None, "they've just written, so the window is open"
    sent = await send_safely(sender, outbound, is_sample=is_sample,
                             safe_text=safe_text(state))  # fmt: skip
    with session_scope(engine) as session:
        row = store.get_candidate(session, candidate_id)
        store.record_delivery(session, row, sent, clock)
