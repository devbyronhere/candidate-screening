"""The scheduler tick: send whatever is due (docs/decisions/scheduler-in-app-due-items.md).

    APScheduler, every scheduler_tick_seconds ─┐
    a test clock jump ─────────────────────────┴─► run_tick ─► each due row, own transaction

State lives in the due_item rows, never in APScheduler, so a restart loses nothing and the next
tick sends anything overdue. Each row is marked done in the same transaction that records its
send, so a rerun sends nothing twice.

A nudge is checked again when it falls due, and skipped (still marked done, with the reason)
when it no longer applies:

    stale          the candidate wrote since it was planned; their message made a new plan
    not_wanted     they reached an outcome or opted out
    window_closed  a free nudge whose window has closed; free text can't go any more
    overtaken      a later free nudge is due too (the app was down), so only that one goes

An uploads_done row carries the chat on after the last photo (``screening.after_upload``). It's the
one row that is tried again after an error, a few times. A call_reminder row is the one reminder
before a booked call.

A stall_retry row runs its stored message's turn again (``screening.stall_retry``). It needs the
model, so a tick without a gateway (the test clock panel, a portal-only run) leaves it for the
next tick that has one.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, replace
from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy.engine import Engine

from screening import stall_retry
from screening.after_upload import carry_on
from screening.agent import booking
from screening.agent.gateway import ModelGateway
from screening.agent.machine import CHANGE_FLAG, mark_asked, pending_step
from screening.agent.nudges import Phase, may_have_said_stop, still_wanted, window_open
from screening.agent.state import CandidateState
from screening.agent.wording import button_labels, format_slot, nudge_text, safe_text
from screening.call_desk import DatabaseCallDesk
from screening.clock import Clock, SystemClock, local_date
from screening.conversation import phone_lock, run_stored_turn, step_buttons
from screening.db import Session, session_scope
from screening.sending import (
    Outbound,
    RecordingSender,
    Senders,
    SendResult,
    SimulatedTemplateSender,
    send_safely,
)
from screening.settings import Settings
from screening.store import bookings, due, uploads
from screening.store import candidates as store
from screening.twilio_api import TwilioClient, TwilioSender
from screening.vocab import UTILITY, WEB_CHAT, Status

log = logging.getLogger(__name__)

# One tick at a time in this process: the interval job and a test clock jump can otherwise
# overlap and pick up the same row.
_tick_lock = asyncio.Lock()


@dataclass(frozen=True)
class TickOutcome:
    """What happened to one due row, for the portal's test clock panel and for tests."""

    item_id: int
    kind: str
    candidate_id: int | None
    outcome: str  # sent, failed, stale, not_wanted, window_closed, no_candidate, ...
    rule_id: str | None = None
    phase: str | None = None
    sent_via: str | None = None
    cost_usd: float | None = None


async def run_tick(
    engine: Engine,
    settings: Settings,
    clock: Clock,
    senders: Senders,
    gateway: ModelGateway | None = None,
) -> list[TickOutcome]:
    """Send everything due now. Each row is handled in its own transaction."""
    async with _tick_lock:
        now = clock.now()
        with session_scope(engine) as session:
            ids = [item.id for item in due.due_now(session, now) if item.id is not None]
        outcomes: list[TickOutcome] = []
        for item_id in ids:
            outcome = await _run_item(engine, item_id, settings, clock, senders, now, gateway)
            if outcome is not None:
                outcomes.append(outcome)
        return outcomes


async def _run_item(
    engine: Engine,
    item_id: int,
    settings: Settings,
    clock: Clock,
    senders: Senders,
    now: datetime,
    gateway: ModelGateway | None,
) -> TickOutcome | None:
    kind, candidate_id = "", None
    try:
        with session_scope(engine) as session:
            item = due.get_open(session, item_id)
            if item is None:
                return None
            kind, candidate_id = item.kind, item.candidate_id
            phone = _phone(session, candidate_id)
        if kind not in (due.NUDGE, due.STALL_RETRY, due.UPLOADS_DONE, due.CALL_REMINDER):
            return _finish(engine, item_id, clock, now, "unknown_kind")
        if phone is None:
            return _finish(engine, item_id, clock, now, "no_candidate")
        if kind == due.UPLOADS_DONE:
            done = await carry_on(engine, item_id, settings, clock, senders)
            return TickOutcome(item_id, kind, candidate_id, done) if done else None
        if kind == due.STALL_RETRY:
            if gateway is None:
                return None  # left for a tick that can call the model
            return await _retry_turn(engine, item_id, settings, clock, senders, gateway)
        send = _send_call_reminder if kind == due.CALL_REMINDER else _send_nudge
        async with phone_lock(phone):
            return await send(engine, item_id, settings, clock, senders, now)
    except Exception as exc:
        # The type and the row id only: an error's text can quote the message it was sending.
        log.error("due item %s failed: %s", item_id, type(exc).__name__)
        if kind == due.UPLOADS_DONE:
            # Left due: losing it would strand someone who did everything we asked. It counts its
            # own tries and closes itself (screening.after_upload).
            return TickOutcome(item_id, kind, candidate_id, "retry")
        try:  # Closed, so a broken row can't fail every minute.
            return _finish(engine, item_id, clock, now, "error")
        except Exception as again:  # a locked database, say, which mustn't stop the other rows
            log.error("due item %s could not be closed: %s", item_id, type(again).__name__)
            return None


async def _send_nudge(
    engine: Engine,
    item_id: int,
    settings: Settings,
    clock: Clock,
    senders: Senders,
    now: datetime,
) -> TickOutcome | None:
    with session_scope(engine) as session:
        item = due.get_open(session, item_id)
        if item is None:
            return None  # done by a turn or another tick while we waited for the lock
        assert item.candidate_id is not None
        row = store.get_candidate(session, item.candidate_id)
        state = CandidateState.model_validate(row.state)
        payload = item.payload
        rule_id: str = payload["rule_id"]
        phase: Phase = payload["phase"]

        def skip(outcome: str) -> TickOutcome:
            due.mark_done(session, item, now, outcome)
            detail = {"rule_id": rule_id, "phase": phase, "outcome": outcome}
            store.log_event(session, clock, "scheduler", "nudge_skipped", row.id, detail)
            return TickOutcome(item_id, item.kind, row.id, outcome, rule_id, phase)

        last_inbound = row.last_inbound_at.isoformat() if row.last_inbound_at else None
        if payload.get("based_on") != last_inbound:
            return skip("stale")
        if not still_wanted(state, phase, settings):
            return skip("not_wanted")
        still_open = window_open(row.last_inbound_at, now, settings)
        if (
            phase == "in_window"
            and still_open
            and any(
                other.kind == due.NUDGE
                and other.payload["phase"] == "in_window"
                and other.payload.get("based_on") == last_inbound
                and item.due_at < other.due_at <= now
                for other in due.pending_for(session, item.candidate_id)
            )
        ):
            return skip("overtaken")

        today = local_date(clock, settings.country_timezones[state.country])
        pending = pending_step(state, settings, today)
        if pending is not None and pending.id == booking.BOOKING and phase == "in_window":
            # The times may have gone since, so a typed number has to mean the ones sent now.
            desk = DatabaseCallDesk(engine, item.candidate_id, settings, clock)
            pending = booking.offer(pending, state, desk, settings)
            if not pending.options:
                store.save_state(session, row, state, settings, clock)  # with the recruiter's flag
                return skip("no_free_times")
        key = f"nudge.{rule_id}" if phase == "in_window" else f"template.{payload['template']}"
        text = nudge_text(key, state, pending)
        link = None
        if "{upload_link}" in text:
            link = uploads.link_for(session, item.candidate_id, settings, clock)
            if link is None:
                return skip("no_upload_link")
            text = text.replace("{upload_link}", uploads.link_url(link, settings))
        outbound = Outbound(to=row.phone, text=text)
        if row.channel == WEB_CHAT and pending is not None:
            # On WhatsApp the question's buttons stay on screen under it. The web chat only shows
            # the newest message's.
            labels = button_labels(pending, state, settings)
            outbound = replace(outbound, buttons=step_buttons(pending, labels))
        if phase == "outside_window":
            outbound = replace(outbound, template=payload["template"],
                               category=payload["category"])  # fmt: skip
        sender = senders.pick(outbound, still_open, row.channel)
        if sender is None:
            return skip("window_closed")
        if link is not None:
            uploads.keep_link(session, link, settings, clock)

        delivery = await send_safely(sender, outbound, is_sample=row.is_sample,
                                     safe_text=safe_text(state))  # fmt: skip
        if pending is not None and pending.id == booking.BOOKING and pending.options:
            # Read again: a STOP is saved the moment it arrives, which can be during the send.
            session.refresh(row)
            state = CandidateState.model_validate(row.state)
            newest = store.newest_message_id(session, item.candidate_id)
            state.progress.asked_after_message = newest
            mark_asked(state, pending)
            store.save_state(session, row, state, settings, clock)
        store.record_delivery(session, row, delivery, clock, outbound.template)
        sent = delivery.result
        detail = {"rule_id": rule_id, "phase": phase, "status": sent.status}
        store.log_event(session, clock, "scheduler", "nudge_sent", row.id, detail)
        outcome = "failed" if sent.status == "failed" else "sent"
        due.mark_done(session, item, now, outcome)
        return TickOutcome(item_id, item.kind, row.id, outcome, rule_id, phase,
                           sent_via=sent.sent_via, cost_usd=sent.cost_usd)  # fmt: skip


async def _send_call_reminder(
    engine: Engine,
    item_id: int,
    settings: Settings,
    clock: Clock,
    senders: Senders,
    now: datetime,
) -> TickOutcome | None:
    """The one reminder before a booked call: a message inside the window, a template after it.
    It asks nothing, so the question they're on stays the same."""
    with session_scope(engine) as session:
        item = due.get_open(session, item_id)
        if item is None:
            return None
        assert item.candidate_id is not None
        row = store.get_candidate(session, item.candidate_id)
        state = CandidateState.model_validate(row.state)
        booked = bookings.booking_for(session, item.candidate_id)

        def finish(outcome: str, sent: SendResult | None = None) -> TickOutcome:
            due.mark_done(session, item, now, outcome)
            store.log_event(session, clock, "scheduler", "call_reminder", row.id,
                            {"outcome": outcome})  # fmt: skip
            return TickOutcome(item_id, item.kind, row.id, outcome,
                               sent_via=sent.sent_via if sent else None,
                               cost_usd=sent.cost_usd if sent else None)  # fmt: skip

        if booked is None or booked.starts_at.isoformat() != item.payload["starts_at"]:
            return finish("stale")
        if state.progress.opted_out:
            return finish("not_wanted")
        if state.status not in (Status.QUALIFIED, Status.VERIFIED):  # a recruiter moved them on
            return finish("not_wanted")
        if booked.starts_at <= now:  # the app was down, and "remember your call" is no use now
            return finish("too_late")
        if CHANGE_FLAG in state.flags:  # they can't make it, so a recruiter is finding a new time
            return finish("change_wanted")
        # Whatever we couldn't read may have asked us to stop, or said they can't make it.
        if due.pending_stall_retries(session, item.candidate_id):
            return None  # it's about to be read, so look again on the next tick
        if may_have_said_stop(state) or stall_retry.STALL_FLAG in state.flags:
            return finish("unread_message")
        call = booking.booked_call(booked.starts_at, booked.country, settings)
        call_time = format_slot(call.slot, state.language, call.country)
        still_open = window_open(row.last_inbound_at, now, settings)
        key = "nudge.call_reminder" if still_open else "template.call_reminder"
        outbound = Outbound(to=row.phone, text=nudge_text(key, state, call_time=call_time))
        if not still_open:
            outbound = replace(outbound, template="call_reminder", category=UTILITY)
        sender = senders.pick(outbound, still_open, row.channel)
        assert sender is not None, "a template always has a sender"
        delivery = await send_safely(sender, outbound, is_sample=row.is_sample,
                                     safe_text=safe_text(state))  # fmt: skip
        store.record_delivery(session, row, delivery, clock, outbound.template)
        sent = delivery.result
        return finish("failed" if sent.status == "failed" else "sent", sent)


async def _retry_turn(
    engine: Engine,
    item_id: int,
    settings: Settings,
    clock: Clock,
    senders: Senders,
    gateway: ModelGateway,
) -> TickOutcome | None:
    """Run a stall_retry row's message again. The turn takes the phone lock and closes the row
    in its own save transaction."""
    with session_scope(engine) as session:
        message_id = int(due.get(session, item_id).payload["message_id"])
    sent = await run_stored_turn(engine, message_id, gateway=gateway, senders=senders,
                                 settings=settings, clock=clock,
                                 retry_item_id=item_id)  # fmt: skip
    # Every path through the turn closes the row; this guards a tick that would otherwise find it
    # due again straight away.
    if (left_open := _finish(engine, item_id, clock, clock.now(), "not_run")) is not None:
        return left_open
    with session_scope(engine) as session:
        item = due.get(session, item_id)
        outcome = str(item.payload.get("outcome"))
    return TickOutcome(item_id, item.kind, item.candidate_id, outcome,
                       sent_via=sent.send.sent_via if sent else None)  # fmt: skip


def _phone(session: Session, candidate_id: int | None) -> str | None:
    if candidate_id is None:
        return None
    try:
        return store.get_candidate(session, candidate_id).phone
    except LookupError:
        return None


def _finish(
    engine: Engine, item_id: int, clock: Clock, now: datetime, outcome: str
) -> TickOutcome | None:
    """Mark a row done without sending anything, and log why."""
    with session_scope(engine) as session:
        item = due.get_open(session, item_id)
        if item is None:
            return None
        due.mark_done(session, item, now, outcome)
        detail = {"item_id": item_id, "kind": item.kind, "outcome": outcome}
        store.log_event(session, clock, "scheduler", "due_item_skipped", item.candidate_id,
                        detail)  # fmt: skip
        return TickOutcome(item_id, item.kind, item.candidate_id, outcome)


def make_senders(
    settings: Settings, client: TwilioClient | None = None, *, allow_recording: bool = False
) -> Senders:
    """The senders the app runs with, picked by ``text_sender``. Free text goes through Twilio,
    or is only recorded (tests, evals, and a local run with ``allow_recording`` and no Twilio
    account). Templates are simulated, since no real template sender is built."""
    if not settings.simulated_templates:
        raise RuntimeError(
            "simulated_templates is off but no real template sender exists yet; turn it on "
            "(docs/decisions/sender-interface-and-simulated-templates.md)"
        )
    template = SimulatedTemplateSender(settings)
    if settings.text_sender == "recorded" or (client is None and allow_recording):
        return Senders(text=RecordingSender(), template=template)
    if client is None:
        raise RuntimeError("text_sender is twilio but no Twilio account is set")
    return Senders(text=TwilioSender(client, settings), template=template, log=client)


def start_scheduler(
    engine: Engine,
    settings: Settings,
    clock: Clock,
    senders: Senders,
    gateway: ModelGateway | None = None,
) -> AsyncIOScheduler:
    """Start the interval tick. Call from inside the running event loop (the app's start-up).

    Messages whose turn a restart cut off get a retry row first. The first tick runs at once,
    so those, and anything that fell due while the app was down, go out straight away.
    APScheduler's own timing is real time, not the test clock: a jump runs its own tick, so
    the interval never needs to know about the offset.
    """
    stall_retry.queue_interrupted(engine, settings, clock)
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        run_tick,
        "interval",
        seconds=settings.scheduler_tick_seconds,
        args=[engine, settings, clock, senders, gateway],
        id="due_items_tick",
        max_instances=1,
        coalesce=True,
        next_run_time=SystemClock().now(),
    )
    scheduler.start()
    return scheduler


def scheduler_lifespan(
    engine: Engine,
    settings: Settings,
    clock: Clock,
    senders: Senders,
    gateway: ModelGateway | None = None,
) -> Callable[[], AbstractAsyncContextManager[None]]:
    """A start-up and shutdown hook for the web app: the tick runs while the app does. Shutdown
    gives a running tick ``shutdown_drain_seconds``, so a retry or nudge that went out is saved
    too and isn't sent again at the next start. New turns finish during the same wait."""

    @asynccontextmanager
    async def lifespan() -> AsyncIterator[None]:
        scheduler = start_scheduler(engine, settings, clock, senders, gateway)
        try:
            yield
        finally:
            scheduler.pause()  # no new tick, but the running one carries on
            try:
                async with asyncio.timeout(settings.shutdown_drain_seconds), _tick_lock:
                    pass
            except TimeoutError:
                log.warning("shut down with a tick still running; its rows run again next start")
            scheduler.shutdown(wait=False)

    return lifespan
